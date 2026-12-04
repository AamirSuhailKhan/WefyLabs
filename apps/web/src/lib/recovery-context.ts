import { fetcher, getApiBase, getOrganizationId, getToken } from './api-client';

// Private in-memory identity only; never render or log this snapshot.
export function recoveryContext(): string {
  return JSON.stringify([getApiBase(), getToken(), getOrganizationId()]);
}
export function serverRecoveryContext(): string { return ''; }
export function subscribeRecoveryContext(changed: () => void): () => void {
  const events = ['storage', 'wefylabs:org_changed', 'wefylabs:auth_change', 'beetlelabs:auth_change'];
  events.forEach(event => window.addEventListener(event, changed));
  return () => events.forEach(event => window.removeEventListener(event, changed));
}
export function requireCurrentRecoveryContext(context: string): void {
  if (context !== recoveryContext()) throw new Error('Workspace or session changed. Refresh current records before retrying.');
}
export async function recoveryRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const context = recoveryContext();
  if (!getToken() || !getOrganizationId()) throw new Error('Choose a current workspace before requesting records.');
  try {
    const value = await fetcher<T>(path, { ...options, cache: 'no-store', signal: options.signal ?? AbortSignal.timeout(20000) });
    requireCurrentRecoveryContext(context);
    return value;
  } catch (error) {
    requireCurrentRecoveryContext(context);
    throw error;
  }
}
