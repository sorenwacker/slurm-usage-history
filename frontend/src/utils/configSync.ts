import type { ClusterStatus } from './clusterStatus';

/** A failed sync does not stop job uploads, so an old configuration goes unnoticed without this warning. */
export const CONFIG_SYNC_MAX_AGE_DAYS = 7;

const DAY_MS = 24 * 60 * 60 * 1000;

/** The cluster list's warning for an active cluster whose configuration sync is old or never happened. */
export function configSyncWarning(status: ClusterStatus, lastSync: string | null | undefined, now: Date): string | null {
  if (status !== 'active') return null;
  if (!lastSync) return 'Config never synced';
  const days = Math.floor((now.getTime() - new Date(lastSync).getTime()) / DAY_MS);
  return days > CONFIG_SYNC_MAX_AGE_DAYS ? `Config synced ${days} days ago` : null;
}
