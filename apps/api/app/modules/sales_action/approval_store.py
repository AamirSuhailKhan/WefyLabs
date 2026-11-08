"""Durable supervised proposals using the existing approval and work-item models."""
import hashlib
import json
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select

from app.infrastructure.security.tenant_scope import tenant_owned
from app.models.communication_models import ChannelMessage, OutboundQueue
from app.models.follow_up_models import FollowUpPolicy
from app.models.lead import Lead
from app.models.broker import Broker
from app.models.organization import Organization, OrganizationMember
from app.models.property_models import PropertyListing
from app.modules.autonomous_loop.phase2c_durable_models import PilotApprovalItem
from app.modules.follow_up.work_item_service import WorkItemService
from app.modules.sales_action.dto import SalesActionDecisionDTO
from app.modules.sales_action.taxonomies import SalesActionStatus, SalesActionType

POLICY_VERSION = 'v6-supervised-1'
INTERNAL_ACTIONS = {SalesActionType.NO_ACTION, SalesActionType.HUMAN_HANDOFF,
                    SalesActionType.PAUSE_OUTREACH, SalesActionType.MARK_DORMANT}


def serialized(value):
    if isinstance(value, datetime):
        value = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
        return value.astimezone(timezone.utc).isoformat()
    return str(value)


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=serialized,
                                    allow_nan=False, separators=(',', ':')).encode()).hexdigest()


class ApprovalStore:
    def __init__(self, db):
        self.db = db

    @staticmethod
    def permitted_decision(item, decision):
        return decision.model_copy(update={'status':SalesActionStatus.APPROVED, 'automation_allowed':True,
            'source_evidence':dict(decision.source_evidence, approval_id=item.approval_id,
                approval_resource_hash=item.resource_hash, approval_policy_version=POLICY_VERSION)})

    async def parent(self, organization_id, lead_id, actor_id):
        org, lead_pk, actor = map(lambda value:uuid.UUID(str(value)), (organization_id, lead_id, actor_id))
        lead = await self.db.scalar(select(Lead).where(Lead.id == lead_pk, Lead.deleted_at.is_(None),
            tenant_owned(Lead, str(org), actor)).with_for_update().execution_options(populate_existing=True))
        role = await self.db.scalar(select(OrganizationMember.role).join(Organization,
            Organization.id == OrganizationMember.organization_id).join(Broker,
            Broker.id == OrganizationMember.broker_id).where(
            OrganizationMember.organization_id == org, OrganizationMember.broker_id == actor,
            Organization.deleted_at.is_(None), Broker.onboarding_status != 'SUSPENDED')
            .with_for_update(of=OrganizationMember))
        if lead is None:
            raise HTTPException(404, 'Proposal lead is unavailable.')
        if role is None or role.lower() not in {'owner', 'admin', 'manager', 'agent'}:
            raise HTTPException(403, 'Current organization membership is required.')
        if actor != lead.broker_id and role.lower() not in {'owner', 'admin', 'manager'}:
            raise HTTPException(403, 'This contact is assigned to another agent.')
        if lead.organization_id is None and org != lead.broker_id:
            raise HTTPException(409, 'Assign this legacy contact to a workspace before outreach.')
        return lead

    async def binding(self, decision, lead):
        org = decision.organization_id
        policy = await self.db.scalar(select(FollowUpPolicy).where(FollowUpPolicy.organization_id == org))
        latest_inbound = await self.db.scalar(select(ChannelMessage.id).where(
            ChannelMessage.organization_id == org, ChannelMessage.lead_id == str(lead.id),
            ChannelMessage.direction == 'inbound').order_by(ChannelMessage.created_at.desc(),
            ChannelMessage.id.desc()).limit(1))
        listings = []
        for snapshot in sorted(decision.matched_properties_summary or [], key=lambda row:str(row.get('property_id'))):
            try:
                property_id = uuid.UUID(str(snapshot['property_id']))
            except (KeyError, TypeError, ValueError):
                raise HTTPException(409, 'Proposal listing reference is invalid.') from None
            prop = await self.db.scalar(select(PropertyListing).where(PropertyListing.id == property_id,
                tenant_owned(PropertyListing, org, lead.broker_id)).with_for_update()
                .execution_options(populate_existing=True))
            listings.append(None if prop is None else {key:getattr(prop, key) for key in
                ['id', 'price', 'currency_code', 'status', 'deleted_at', 'updated_at', 'listing_start', 'listing_end']})
        payload = decision.model_dump(mode='json')
        # Proposal IDs and evaluation clocks do not create a new human job when
        # the reviewed content and material resource state are unchanged.
        for key in ['action_id', 'evaluated_at', 'next_evaluation_at']:
            payload.pop(key, None)
        return fingerprint({'version':POLICY_VERSION, 'decision':payload,
            'lead':{key:getattr(lead, key) for key in ['id', 'organization_id', 'broker_id', 'phone', 'email',
                'budget_min', 'budget_max', 'budget_currency', 'status', 'pipeline_stage', 'updated_at']},
            'policy':None if policy is None else {key:getattr(policy,key) for key in
                ['autonomy_level', 'allowed_channels', 'quiet_hours_start', 'quiet_hours_end',
                 'max_messages_per_day', 'max_messages_per_week', 'updated_at']},
            'latest_inbound_id':latest_inbound, 'listings':listings})

    async def propose(self, decision, actor_id):
        if decision.action_type in INTERNAL_ACTIONS or decision.status == SalesActionStatus.BLOCKED:
            return decision
        lead = await self.parent(decision.organization_id, decision.lead_id, actor_id)
        existing = await self.db.scalar(select(PilotApprovalItem).where(
            PilotApprovalItem.approval_id == decision.action_id,
            PilotApprovalItem.organization_id == decision.organization_id).with_for_update())
        if existing is not None:
            return SalesActionDecisionDTO.model_validate_json(existing.reasoning)
        decision.status = SalesActionStatus.HUMAN_REVIEW
        decision.automation_allowed = False
        decision.human_approval_required = True
        now = datetime.now(timezone.utc)
        await self.db.flush()
        binding = await self.binding(decision, lead)
        unchanged = await self.db.scalar(select(PilotApprovalItem).where(
            PilotApprovalItem.organization_id == decision.organization_id,
            PilotApprovalItem.lead_id == decision.lead_id, PilotApprovalItem.resource_hash == binding,
            PilotApprovalItem.policy_version == POLICY_VERSION,
            PilotApprovalItem.approval_status.in_(['PENDING', 'APPROVED']), PilotApprovalItem.expires_at > now,
        ).order_by(PilotApprovalItem.submitted_at.desc()).limit(1).with_for_update())
        if unchanged is not None:
            return SalesActionDecisionDTO.model_validate_json(unchanged.reasoning)
        task = await WorkItemService(self.db).create(organization_id=decision.organization_id,
            broker_id=str(lead.broker_id), lead_id=str(lead.id) if lead.organization_id else None,
            assigned_broker_id=str(lead.broker_id), task_type='INTERNAL_REVIEW', source='AI_RECOMMENDATION',
            title=f'Review recovery message for {lead.name or "contact"}'[:255], description=decision.draft_message_body,
            reason=decision.reason, expires_at=now+timedelta(minutes=30),
            idempotency_key='approval:'+decision.action_id, source_action_id=decision.action_id)
        await self.db.flush()
        item = PilotApprovalItem(id=str(uuid.uuid4()), approval_id=decision.action_id,
            organization_id=decision.organization_id, lead_id=decision.lead_id, execution_id=task.id,
            agent_id='deterministic-recovery-rules', agent_domain='SALES_RECOVERY', action_type=decision.action_type.value,
            risk_class='CUSTOMER_CONTACT', action_description=decision.reason,
            proposed_content=decision.draft_message_body, reasoning=decision.model_dump_json(),
            policy_version=POLICY_VERSION, resource_hash=binding,
            approval_status='PENDING', expires_at=now+timedelta(minutes=30), is_approved=False)
        self.db.add(item)
        await self.db.flush()
        return decision

    async def load(self, organization_id, lead_id, action_id, actor_id):
        lead = await self.parent(organization_id, lead_id, actor_id)
        item = await self.db.scalar(select(PilotApprovalItem).where(
            PilotApprovalItem.approval_id == action_id, PilotApprovalItem.organization_id == str(organization_id),
            PilotApprovalItem.lead_id == str(lead_id)).with_for_update().execution_options(populate_existing=True))
        if item is None:
            raise HTTPException(404, 'Review proposal not found. Generate a proposal before approval.')
        expiry = item.expires_at
        expiry = expiry.replace(tzinfo=timezone.utc) if expiry and expiry.tzinfo is None else expiry
        if item.policy_version != POLICY_VERSION or expiry is None or expiry <= datetime.now(timezone.utc):
            raise HTTPException(409, 'Proposal expired or policy changed; generate a new proposal.')
        decision = SalesActionDecisionDTO.model_validate_json(item.reasoning)
        if item.resource_hash != await self.binding(decision, lead):
            raise HTTPException(409, 'Contact, reply, policy or inventory changed; generate a new proposal.')
        return item, decision, lead

    async def approve(self, organization_id, lead_id, action_id, actor_id, custom_message=None):
        item, decision, lead = await self.load(organization_id, lead_id, action_id, actor_id)
        if item.approval_status not in {'PENDING', 'APPROVED'}:
            raise HTTPException(409, 'Proposal is no longer reviewable.')
        if item.approval_status == 'APPROVED':
            if custom_message is not None and custom_message != item.proposed_content:
                raise HTTPException(409, 'An approved proposal is immutable; generate a new proposal.')
            return self.permitted_decision(item, decision)
        from app.modules.communication.contact_policy import validate_contact
        if (lead.pipeline_stage or '').upper() in {'PAUSED', 'HUMAN_HANDOFF'}:
            raise HTTPException(409, 'Automation is paused or under human takeover; resume before a new review.')
        try:
            await validate_contact(self.db, lead_id, organization_id, decision.recommended_channel,
                                   actor_id=actor_id)
        except ValueError as exc:
            raise HTTPException(403, str(exc)) from exc
        if custom_message is not None:
            if not custom_message.strip() or len(custom_message) > 4000:
                raise HTTPException(422, 'A reviewed message of 1 to 4000 characters is required.')
            decision.draft_message_body = custom_message
        # Keep the reviewed payload immutable during execution. Approval status
        # lives in the approval row, not in an untrusted planner-provided enum.
        item.proposed_content = decision.draft_message_body
        item.reasoning = decision.model_dump_json()
        item.resource_hash = await self.binding(decision, lead)
        item.approval_status = 'APPROVED'
        item.is_approved = True
        item.reviewed_by = str(actor_id)
        item.reviewed_at = datetime.now(timezone.utc)
        await self.db.commit()
        return self.permitted_decision(item, decision)

    async def execution(self, organization_id, lead_id, action_id, actor_id, custom_message=None):
        item, decision, lead = await self.load(organization_id, lead_id, action_id, actor_id)
        if not item.is_approved or item.approval_status not in {'APPROVED', 'DISPATCHING'} or not item.reviewed_by:
            raise HTTPException(409, 'A current human approval is required before execution.')
        if custom_message is not None and custom_message != item.proposed_content:
            raise HTTPException(409, 'Message changed after approval; submit it for a new review.')
        return self.permitted_decision(item, decision), lead

    async def cancel(self, organization_id, lead_id, action_id, actor_id):
        """Revoke permission and cancel unsent work in one scoped transaction."""
        await self.parent(organization_id, lead_id, actor_id)
        stmt = select(PilotApprovalItem).where(
            PilotApprovalItem.organization_id == str(organization_id),
            PilotApprovalItem.lead_id == str(lead_id), PilotApprovalItem.policy_version == POLICY_VERSION)
        if action_id != 'all':
            stmt = stmt.where(PilotApprovalItem.approval_id == action_id)
        items = list((await self.db.scalars(stmt.with_for_update())).all())
        if not items and action_id != 'all':
            raise HTTPException(404, 'Review proposal not found.')
        for item in items:
            if item.approval_status == 'CANCELLED':
                continue
            dispatch_key = json.loads(item.reasoning).get('_dispatch_key')
            message = None
            if dispatch_key:
                message = await self.db.scalar(select(ChannelMessage).where(
                    ChannelMessage.organization_id == str(organization_id),
                    ChannelMessage.lead_id == str(lead_id), ChannelMessage.idempotency_key == dispatch_key
                ).with_for_update())
            if message and message.delivery_status not in {'queued', 'failed', 'cancelled'}:
                if action_id == 'all':
                    continue  # Pausing future work cannot undo a provider handoff.
                raise HTTPException(409, 'Dispatch already claimed; cancellation cannot undo a provider handoff.')
            item.approval_status = 'CANCELLED'
            # Preserve the original reviewer and review time as historical evidence.
            task = await WorkItemService(self.db).get(item.execution_id, str(organization_id))
            if task and task.status in {'pending', 'scheduled', 'ready', 'in_progress'}:
                await WorkItemService(self.db).transition(task.id, 'cancelled', str(organization_id),
                    reason='Recovery proposal cancelled by member '+str(actor_id))
            if message:
                message.delivery_status = 'cancelled'
                queue = await self.db.scalar(select(OutboundQueue).where(
                    OutboundQueue.message_id == message.id,
                    OutboundQueue.organization_id == str(organization_id)).with_for_update())
                if queue and queue.status in {'pending', 'retry'}:
                    queue.status = 'cancelled'
                    queue.last_error = 'HUMAN_CANCELLED'
                from app.modules.communication.delivery_engine.engine import DeliveryEngine
                await DeliveryEngine(None)._sync_followup(self.db, message.id, 'CANCELLED', None)
        await self.db.commit()
        return {'action_id':action_id, 'status':'CANCELLED', 'lead_id':str(lead_id)}

    async def verify_dispatch(self, decision, actor_id, message_key, *, consume=False):
        """Verify DB proof at the last dispatch boundary; planner enums never grant permission."""
        approval_id = (decision.source_evidence or {}).get('approval_id')
        if not approval_id or approval_id != decision.action_id:
            raise ValueError('PERSISTED_HUMAN_APPROVAL_REQUIRED')
        try:
            item, reviewed, _ = await self.load(decision.organization_id, decision.lead_id, approval_id, actor_id)
            if not item.is_approved or not item.reviewed_by or item.reviewed_at is None:
                raise ValueError('PERSISTED_HUMAN_APPROVAL_REQUIRED')
            await self.parent(decision.organization_id, decision.lead_id, item.reviewed_by)
            keys = ['action_id', 'lead_id', 'organization_id', 'action_type', 'recommended_channel',
                    'draft_message_body', 'draft_message_subject', 'matched_properties_summary', 'policy_version',
                    'scheduled_for_utc', 'human_approval_required']
            left, right = decision.model_dump(mode='json'), reviewed.model_dump(mode='json')
            if fingerprint({key:left[key] for key in keys}) != fingerprint({key:right[key] for key in keys}):
                raise ValueError('REVIEWED_PAYLOAD_CHANGED')
            payload = json.loads(item.reasoning)
            if item.approval_status == 'DISPATCHING':
                if payload.get('_dispatch_key') != message_key:
                    raise ValueError('APPROVAL_ALREADY_CONSUMED')
            elif item.approval_status != 'APPROVED':
                raise ValueError('PERSISTED_HUMAN_APPROVAL_REQUIRED')
            if consume:
                item.approval_status = 'DISPATCHING'
                payload['_dispatch_key'] = message_key
                item.reasoning = json.dumps(payload, sort_keys=True)
                await self.db.flush()
        except HTTPException as exc:
            raise ValueError('APPROVAL_STALE_OR_UNAVAILABLE: '+str(exc.detail)) from exc


async def verify_queued_approval(db, message, lead, message_key, *, consume=False):
    automated = message.sent_by_ai or message.sender_type in {'AI_AGENT', 'AUTOMATION'}
    if not automated:
        if not message.sent_by_agent_id:
            raise ValueError('AUTHENTICATED_HUMAN_SENDER_REQUIRED')
        return
    payload = (message.content_structured or {}).get('approved_decision')
    if not isinstance(payload, dict):
        raise ValueError('PERSISTED_HUMAN_APPROVAL_REQUIRED')
    decision = SalesActionDecisionDTO.model_validate(payload)
    from app.modules.communication.channels import Channel
    if decision.organization_id != message.organization_id or decision.lead_id != message.lead_id or \
       decision.draft_message_body != message.content or \
       Channel.normalize(decision.recommended_channel) != Channel.normalize(message.channel):
        raise ValueError('REVIEWED_MESSAGE_PARENT_OR_PAYLOAD_CHANGED')
    structured = message.content_structured or {}
    if message.template_id or structured.get('template_id'):
        raise ValueError('REVIEWED_TEMPLATE_REQUIRED')
    if structured.get('contact_action', decision.action_type.value) != decision.action_type.value or \
       structured.get('listing_snapshots', decision.matched_properties_summary or []) != (decision.matched_properties_summary or []):
        raise ValueError('REVIEWED_INVENTORY_PAYLOAD_CHANGED')
    from app.modules.communication.inventory_policy import PROPERTY_ACTIONS, validate_inventory
    await validate_inventory(db, message.organization_id, message.sent_by_agent_id or lead.broker_id,
        decision.matched_properties_summary, required=decision.action_type.value in PROPERTY_ACTIONS)
    await ApprovalStore(db).verify_dispatch(decision, message.sent_by_agent_id or lead.broker_id,
                                           message_key, consume=consume)
