import { describe, expect, it } from 'vitest';
import type { UserInfo } from '../api/client';
import { adminLoginState, adminSamlLoginUrl } from './adminLogin';

function user(overrides: Partial<UserInfo>): UserInfo {
  return { username: 'jdoe', email: 'jane.doe@example.org', is_admin: false, role: null, attributes: {}, ...overrides };
}

describe('adminLoginState', () => {
  it('offers only the password form when SAML is disabled', () => {
    expect(adminLoginState(false, user({ role: 'superadmin', is_admin: true }))).toEqual({ kind: 'password-only' });
  });

  it('offers SAML sign-in to a visitor who is not signed in', () => {
    expect(adminLoginState(true, null)).toEqual({ kind: 'offer-saml' });
  });

  it('opens the panel for a signed-in superadmin', () => {
    expect(adminLoginState(true, user({ role: 'superadmin', is_admin: true }))).toEqual({ kind: 'open-panel' });
  });

  it('names the address of a signed-in user who is on no list', () => {
    const state = adminLoginState(true, user({}));
    expect(state.kind).toBe('refused');
    expect(state.kind === 'refused' && state.notice).toContain('jane.doe@example.org');
    expect(state.kind === 'refused' && state.notice).toContain('not on the admin list');
  });

  it('says when the identity provider released no mail address', () => {
    const state = adminLoginState(true, user({ email: null }));
    expect(state.kind === 'refused' && state.notice).toContain('jdoe');
    expect(state.kind === 'refused' && state.notice).toContain('no mail address');
  });

  it('tells an admin that the panel requires the superadmin role', () => {
    const state = adminLoginState(true, user({ role: 'admin', is_admin: true }));
    expect(state.kind === 'refused' && state.notice).toContain('jane.doe@example.org');
    expect(state.kind === 'refused' && state.notice).toContain('requires the superadmin role');
  });
});

describe('adminSamlLoginUrl', () => {
  it('returns to the admin login page after SAML sign-in', () => {
    expect(adminSamlLoginUrl('https://api.example.org', 'https://dash.example.org')).toBe(
      'https://api.example.org/saml/login?redirect_to=https%3A%2F%2Fdash.example.org%2Fadmin%2Flogin',
    );
  });
});
