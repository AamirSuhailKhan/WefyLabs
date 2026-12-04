import { resolveFrontendProfile } from './frontend-profile.cjs';

export function isRecoveryPreview(): boolean {
  return resolveFrontendProfile(process.env.NODE_ENV === 'production', process.env.NEXT_PUBLIC_APPLICATION_PROFILE) === 'recovery_preview';
}
