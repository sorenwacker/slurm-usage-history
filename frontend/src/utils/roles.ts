import type { UserInfo } from '../api/client';

/** Only superadmins may open the admin panel; the API refuses everyone else. */
export function canOpenAdminPanel(user: Pick<UserInfo, 'role'> | null | undefined): boolean {
  return user?.role === 'superadmin';
}

/** Admins and superadmins see per-user data: the Users filter and colour by User. */
export function canSeeUserData(user: Pick<UserInfo, 'is_admin'> | null | undefined): boolean {
  return user?.is_admin ?? false;
}
