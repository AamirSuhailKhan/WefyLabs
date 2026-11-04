"""
Dry Run Test Mode & Historical What-If Simulation Engine
========================================================
Simulates workflow executions over sample or historical lead datasets
without creating real-world side effects (e.g. sending real messages or bookings).
"""

import logging
from typing import Dict, Any, List
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_, or_
from app.infrastructure.tenancy.scope import require_organization_id
from app.models.organization import OrganizationMember

from app.models.lead import Lead
from app.modules.workflow.expressions.expression_evaluator import ExpressionEvaluator

logger = logging.getLogger(__name__)

# Estimated cost metrics per action type in USD
ACTION_ESTIMATED_COST: Dict[str, float] = {
    "communication.send_whatsapp": 0.05,
    "communication.send_sms": 0.03,
    "scoring.evaluate_lead": 0.01,
    "ai_decision": 0.02,
    "calendar.book_viewing": 0.00,
    "crm.create_task": 0.00,
    "predictive.predict_conversion": 0.01,
}


class WorkflowSimulator:
    """
    Evaluates workflow executions non-destructively.
    """

    def __init__(self, db: AsyncSession):
        self.db = db

    async def simulate_historical_leads(
        self,
        nodes: List[Dict[str, Any]],
        edges: List[Dict[str, Any]],
        sample_size: int = 50,
        *,
        organization_id: str,
    ) -> Dict[str, Any]:
        """
        Simulates workflow execution across past historical leads and estimates path choices,
        action counts, and estimated cost.
        """
        org_uuid = require_organization_id(organization_id)
        if not 1 <= sample_size <= 500:
            raise ValueError("Simulation sample size must be between 1 and 500.")
        from app.modules.workflow.dag.dag_validator import DAGValidator

        if not DAGValidator.validate_graph(nodes, edges).is_valid:
            raise ValueError("Cannot simulate an invalid workflow graph.")
        members = select(OrganizationMember.broker_id).where(
            OrganizationMember.organization_id == org_uuid
        )
        stmt = (
            select(Lead)
            .where(
                Lead.deleted_at.is_(None),
                or_(
                    Lead.organization_id == org_uuid,
                    and_(Lead.organization_id.is_(None), Lead.broker_id.in_(members)),
                ),
            )
            .order_by(Lead.created_at.desc(), Lead.id)
            .limit(sample_size)
        )
        res = await self.db.execute(stmt)
        leads = res.scalars().all()

        nodes_map = {n["id"]: n for n in nodes}
        edges_map: Dict[str, List[Dict[str, Any]]] = {}
        for e in edges:
            src = e.get("source")
            if src not in edges_map:
                edges_map[src] = []
            edges_map[src].append(e)

        total_simulated = len(leads)
        triggered_count = total_simulated
        actions_triggered: Dict[str, int] = {}

        for l in leads:
            lead_ctx = {
                "lead_id": str(l.id),
                "lead": {
                    "id": str(l.id),
                    "name": l.name,
                    "score": l.score,
                    "budget_max": float(l.budget_max)
                    if l.budget_max is not None
                    else None,
                    "pipeline_stage": l.pipeline_stage,
                },
                "lead_score": None,
                "has_budget": bool(l.budget_max and l.budget_max > 0),
            }

            # Trace path
            curr_id = [n["id"] for n in nodes if n.get("type", "").upper() == "TRIGGER"]
            curr = curr_id[0] if curr_id else list(nodes_map.keys())[0]

            visited = 0
            while curr and visited < 20:
                visited += 1
                n = nodes_map.get(curr)
                if not n:
                    break

                ntype = (n.get("type") or "").upper()
                if ntype == "ACTION":
                    akey = n.get("action_key", "general_action")
                    actions_triggered[akey] = actions_triggered.get(akey, 0) + 1

                if ntype == "CONDITION":
                    conds = n.get("conditions", [])
                    res_cond = ExpressionEvaluator.evaluate_composite_conditions(
                        conds, n.get("logical_operator", "AND"), lead_ctx
                    )
                    branch_edges = edges_map.get(curr, [])
                    label = "true" if res_cond else "false"
                    matched = [
                        edge
                        for edge in branch_edges
                        if str(edge.get("label") or edge.get("condition") or "").lower()
                        == label
                    ]
                    unlabelled = [
                        edge
                        for edge in branch_edges
                        if not edge.get("label") and not edge.get("condition")
                    ]
                    selected = (
                        matched[0] if matched else unlabelled[0] if unlabelled else None
                    )
                    curr = selected.get("target") if selected else None
                else:
                    out_edges = edges_map.get(curr, [])
                    curr = out_edges[0].get("target") if out_edges else None

        return {
            "total_leads_simulated": total_simulated,
            "triggered_count": triggered_count,
            "actions_triggered": actions_triggered,
            "total_estimated_cost_usd": None,
            "cost_estimate_status": "UNAVAILABLE",
            "evaluation_method": "HISTORICAL_RULE_SIMULATION",
            "simulation_status": "COMPLETED",
        }
