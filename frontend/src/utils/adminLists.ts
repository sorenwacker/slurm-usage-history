/** Admin lists as GET /api/admin/admin-emails returns them (docs/user-guide/configuration.md, Roles and access). */
export interface AdminLists {
  admin_emails: string[];
  superadmin_emails: string[];
}

/** The note for a panel entry that the deployment's environment lists also set, or null. */
export function repeatsDeployment(email: string, deployment: AdminLists | undefined): string | null {
  const address = email.trim().toLowerCase();
  if (deployment?.superadmin_emails.includes(address)) return 'also set by the deployment as superadmin';
  if (deployment?.admin_emails.includes(address)) return 'also set by the deployment as admin';
  return null;
}
