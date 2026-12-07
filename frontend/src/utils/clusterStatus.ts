export type ClusterStatus = 'active' | 'inactive' | 'archived';
export type StatusAction = 'activate' | 'deactivate' | 'archive' | 'restore';

/** Archived clusters have no keys and stay visible; inactive ones keep their keys and are hidden. */
export function clusterStatus(cluster: { active: boolean; archived?: boolean }): ClusterStatus {
  if (cluster.archived) return 'archived';
  return cluster.active ? 'active' : 'inactive';
}

/** Status changes the cluster list offers; an archived cluster can only be restored. */
export function statusActions(status: ClusterStatus): StatusAction[] {
  if (status === 'archived') return ['restore'];
  return [status === 'active' ? 'deactivate' : 'activate', 'archive'];
}

/** The cluster selector's label, marking archived clusters. */
export function clusterOptionLabel(hostname: string, archivedHostnames: string[] | undefined): string {
  return archivedHostnames?.includes(hostname) ? `${hostname} (archived)` : hostname;
}
