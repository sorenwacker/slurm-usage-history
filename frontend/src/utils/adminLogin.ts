import type { UserInfo } from '../api/client';
import { canOpenAdminPanel } from './roles';

/** What the admin login page shows, given whether SAML is enabled and who is signed in through it. */
export type AdminLoginState =
  | { kind: 'offer-saml' }
  | { kind: 'open-panel' }
  | { kind: 'refused'; notice: string };

/**
 * Decide the admin login page for a SAML session.
 *
 * A signed-in user who may not open the panel is told why, naming the address the
 * identity provider released, so that a mismatch with the admin list is visible.
 */
export function adminLoginState(samlEnabled: boolean, user: UserInfo | null): AdminLoginState {
  // SAML off is allowed only in development, where the server issues a token without a login
  if (!samlEnabled) return { kind: 'open-panel' };
  if (user === null) return { kind: 'offer-saml' };
  if (canOpenAdminPanel(user)) return { kind: 'open-panel' };
  if (user.role === 'admin') {
    return {
      kind: 'refused',
      notice: `Signed in as ${user.email ?? user.username} with the admin role. Admins see per-user data on the dashboard; the admin panel requires the superadmin role.`,
    };
  }
  if (!user.email) {
    return {
      kind: 'refused',
      notice: `Signed in as ${user.username}, but the identity provider released no mail address on the admin list, so the admin panel is not available.`,
    };
  }
  return {
    kind: 'refused',
    notice: `Signed in as ${user.email}, which is not on the admin list, so the admin panel is not available. A superadmin can add this address on the Users page.`,
  };
}

/** The SAML login address that returns to the admin login page. */
export function adminSamlLoginUrl(apiBaseUrl: string, origin: string): string {
  return `${apiBaseUrl}/saml/login?redirect_to=${encodeURIComponent(`${origin}/admin/login`)}`;
}
