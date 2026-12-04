"""Restricted Recovery preview HTTP policy; live release acceptance stays open."""
from starlette.middleware import Middleware
from starlette.middleware.cors import CORSMiddleware

from app.infrastructure.security.release_surface import (
    ReleaseSurfaceGate, SurfaceConfigurationError, SurfaceOperation,
)

RECOVERY_PREVIEW='recovery_preview'
LEGACY_DEVELOPMENT='legacy_development'
DEPLOYED={'production','prod','staging'}
DEVELOPMENT={'development','dev','local','testing','test'}


def resolve_application_profile(environment,requested=None,*,live_external_actions=False):
    environment=str(environment).strip().lower()
    if environment not in DEPLOYED|DEVELOPMENT:
        raise SurfaceConfigurationError('A classified environment is required')
    profile=requested or (RECOVERY_PREVIEW if environment in DEPLOYED else LEGACY_DEVELOPMENT)
    if profile not in {RECOVERY_PREVIEW,LEGACY_DEVELOPMENT}:
        raise SurfaceConfigurationError('Unknown application profile')
    if environment in DEPLOYED and profile==LEGACY_DEVELOPMENT:
        raise SurfaceConfigurationError('The broad development profile is unavailable in deployed environments')
    if profile==RECOVERY_PREVIEW and live_external_actions:
        raise SurfaceConfigurationError('Recovery preview requires live external actions disabled; callback and worker acceptance is open')
    return profile


def recovery_preview_operations(api_prefix='/api/v1'):
    if api_prefix!='/api/v1':
        raise SurfaceConfigurationError('Recovery preview requires the reviewed canonical API prefix')
    rows=[
        ('GET','/health/liveness','app.presentation.api.health.liveness_check'),
        ('GET','/health/live','app.presentation.api.health.liveness_check'),
        ('GET','/health/readiness','app.presentation.api.health.readiness_check'),
        ('GET','/health/ready','app.presentation.api.health.readiness_check'),
    ]
    relative=[
        ('POST','/auth/login','app.modules.auth.router.login'),
        ('GET','/auth/me','app.modules.auth.router.get_me'),
        ('POST','/auth/logout','app.modules.auth.router.logout'),
        ('GET','/recovery/workspaces','app.modules.follow_up.recovery_router.workspaces'),
        ('POST','/recovery/imports','app.modules.follow_up.recovery_router.permissioned_import'),
        ('GET','/recovery/imports/{batch_id}/reversal-preview','app.modules.follow_up.recovery_router.import_reversal_preview'),
        ('GET','/recovery/queue','app.modules.follow_up.recovery_router.queue'),
        ('GET','/recovery/leads/{lead_id}','app.modules.follow_up.recovery_router.detail'),
        ('GET','/recovery/visits','app.modules.follow_up.recovery_router.visits'),
        ('GET','/recovery/results','app.modules.follow_up.recovery_router.results'),
        ('GET','/recovery/results.csv','app.modules.follow_up.recovery_router.export_results'),
        ('POST','/onboarding/import/preview','app.modules.onboarding.router.preview_csv_import_endpoint'),
        ('POST','/leads/{lead_id}/sales-actions/evaluate','app.modules.sales_action.router.evaluate_sales_action_endpoint'),
        ('POST','/leads/{lead_id}/sales-actions/{action_id}/approve','app.modules.sales_action.router.approve_sales_action_endpoint'),
        ('POST','/leads/{lead_id}/sales-actions/{action_id}/queue','app.modules.sales_action.router.queue_reviewed_action'),
        ('POST','/leads/{lead_id}/sales-actions/{action_id}/cancel','app.modules.sales_action.router.cancel_sales_action_endpoint'),
        ('POST','/leads/{lead_id}/follow-up/pause','app.modules.sales_action.router.pause_follow_up_endpoint'),
        ('POST','/leads/{lead_id}/recommendations/generate','app.modules.property_recommendation.router.generate_lead_recommendations_endpoint'),
        ('POST','/calendar/book','app.modules.calendar.router.book_appointment_endpoint'),
        ('POST','/calendar/bookings/{meeting_id}/response-links','app.modules.calendar.visit_evidence.issue_link'),
        ('POST','/visit-response/preview','app.modules.calendar.visit_evidence.preview'),
        ('POST','/visit-response','app.modules.calendar.visit_evidence.respond'),
        ('POST','/calendar/bookings/{meeting_id}/evidence','app.modules.calendar.visit_evidence.record_agent'),
        ('GET','/calendar/bookings/{meeting_id}/evidence','app.modules.calendar.visit_evidence.history'),
    ]
    rows.extend((method,api_prefix+path,endpoint) for method,path,endpoint in relative)
    return tuple(SurfaceOperation(*row) for row in rows)


class _PreparedReleaseGate(ReleaseSurfaceGate):
    def __init__(self,app,*,registry,bindings):
        self.app=app
        self.registry=registry
        self.bindings=bindings


def install_recovery_preview(app,*,api_prefix='/api/v1',operations=None):
    if app.middleware_stack is not None:
        raise SurfaceConfigurationError('Install the application profile before serving requests')
    if not app.user_middleware or app.user_middleware[0].cls is not CORSMiddleware:
        raise SurfaceConfigurationError('Recovery preview requires the existing CORS layer outermost')
    if any(item.cls is _PreparedReleaseGate for item in app.user_middleware):
        raise SurfaceConfigurationError('The application profile is already installed')
    selected=recovery_preview_operations(api_prefix) if operations is None else tuple(operations)
    prepared=ReleaseSurfaceGate(app,registry=app,operations=selected)
    # CORS answers preflight without running handlers. Every other middleware is
    # downstream of the gate, including idempotency and request tracing.
    app.user_middleware.insert(1,Middleware(_PreparedReleaseGate,registry=app,bindings=prepared.bindings))
    app.state.application_profile=RECOVERY_PREVIEW
    app.state.recovery_preview_operations=selected
