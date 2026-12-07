export type CapacitySource = 'history' | 'last sync';

/** The utilization gauge's caption, naming which capacity it divided by (docs/user-guide/utilization.md). */
export function gaugeCaption(source: CapacitySource | undefined): string {
  if (source === 'history') return 'Capacity as SLURM accounting recorded it for each period of the range.';
  return 'Capacity from the last configuration sync, over nodes with known capacity that SLURM reports or that ran jobs in the range; no capacity history is recorded for this resource.';
}
