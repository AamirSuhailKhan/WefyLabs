"""OFFLINE RESEARCH PROTOTYPE. Not imported by the CRM or a legal determination."""
from datetime import date


def decide(config, market, channel, action, evidence, *, today, no_send=True):
    if no_send:
        return False, 'NO_SEND'
    policy = config.get('jurisdictions', {}).get(market)
    if not policy or policy.get('counsel_signed_off') is not True:
        return False, 'POLICY_UNAPPROVED'
    try:
        current = date.fromisoformat(today)
        start = date.fromisoformat(policy['effective_from'])
        end = date.fromisoformat(policy['effective_until'])
    except (ValueError, TypeError, KeyError):
        return False, 'POLICY_DATES_UNKNOWN'
    if not start <= current <= end:
        return False, 'POLICY_NOT_EFFECTIVE'
    if action not in policy.get('allowed_actions', []) or channel not in policy.get('channels', {}):
        return False, 'ACTION_CHANNEL_UNKNOWN'
    if policy['channels'][channel] != 'APPROVED':
        return False, 'CHANNEL_UNAPPROVED'
    required = {'tenant_authorized', 'not_revoked'} | set(policy.get('required_evidence', []))
    if any(evidence.get(key) is not True for key in required):
        return False, 'EVIDENCE_MISSING_OR_DENIED'
    return True, 'SYNTHETIC_POLICY_ALLOW_NOT_LEGAL_OPINION'

