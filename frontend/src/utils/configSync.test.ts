import { describe, expect, it } from 'vitest';
import { CONFIG_SYNC_MAX_AGE_DAYS, configSyncWarning } from './configSync';

const NOW = new Date('2026-12-07T12:00:00Z');

describe('configSyncWarning', () => {
  it('is quiet while the last sync is recent', () => {
    expect(configSyncWarning('active', '2026-12-06T02:00:00+00:00', NOW)).toBeNull();
    expect(CONFIG_SYNC_MAX_AGE_DAYS).toBe(7);
  });

  it('warns about an old sync with its age in days', () => {
    expect(configSyncWarning('active', '2026-08-28T12:52:49+00:00', NOW)).toBe('Config synced 100 days ago');
  });

  it('warns about a cluster that never synced', () => {
    expect(configSyncWarning('active', null, NOW)).toBe('Config never synced');
  });

  it('does not warn about inactive or archived clusters, which send nothing', () => {
    expect(configSyncWarning('inactive', null, NOW)).toBeNull();
    expect(configSyncWarning('archived', '2026-08-28T12:52:49+00:00', NOW)).toBeNull();
  });
});
