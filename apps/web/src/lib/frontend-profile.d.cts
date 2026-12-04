export type FrontendApplicationProfile = 'recovery_preview' | 'legacy_development';
export function resolveFrontendProfile(production: boolean, requested?: string | null): FrontendApplicationProfile;
export function frontendRouteDecision(profile: FrontendApplicationProfile, pathname: string, method: string): 'ALLOW' | 'REDIRECT' | 'DENY';
