import { describe, expect, it } from 'vitest';
import { canOpenAdminPanel, canSeeUserData } from './roles';

describe('roles', () => {
  it('opens the admin panel for superadmins only', () => {
    expect(canOpenAdminPanel({ role: 'superadmin' })).toBe(true);
    expect(canOpenAdminPanel({ role: 'admin' })).toBe(false);
    expect(canOpenAdminPanel({ role: null })).toBe(false);
    expect(canOpenAdminPanel(null)).toBe(false);
  });

  it('shows per-user data to admins and superadmins', () => {
    expect(canSeeUserData({ is_admin: true })).toBe(true);
    expect(canSeeUserData({ is_admin: false })).toBe(false);
    expect(canSeeUserData(undefined)).toBe(false);
  });
});
