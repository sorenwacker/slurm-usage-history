import { describe, expect, it } from 'vitest';
import { repeatsDeployment } from './adminLists';

const DEPLOYMENT = { admin_emails: ['viewer@example.org'], superadmin_emails: ['ops@example.org'] };

describe('repeatsDeployment', () => {
  it('names the deployment role of a panel entry that repeats a deployment entry', () => {
    expect(repeatsDeployment('ops@example.org', DEPLOYMENT)).toBe('also set by the deployment as superadmin');
    expect(repeatsDeployment('Viewer@Example.org', DEPLOYMENT)).toBe('also set by the deployment as admin');
  });

  it('is null for an entry only the panel sets', () => {
    expect(repeatsDeployment('analyst@example.org', DEPLOYMENT)).toBeNull();
    expect(repeatsDeployment('analyst@example.org', undefined)).toBeNull();
  });
});
