export type CapacitySource = 'history' | 'last sync';

export interface CapacityCovers {
  start: string;
  end: string;
}

/** The utilization gauge's caption, naming which capacity it divided by and, if the record starts or ends inside the range, the dates it covers (docs/user-guide/utilization.md). */
export function gaugeCaption(source: CapacitySource | undefined, covers?: CapacityCovers | null): string {
  if (source === 'history') {
    const caption = 'Capacity as SLURM accounting recorded it for each period of the range.';
    return covers
      ? `${caption} The record covers ${covers.start} to ${covers.end} of the range; jobs before it are not counted.`
      : caption;
  }
  return 'Capacity from the last configuration sync, over nodes with known capacity that SLURM reports or that ran jobs in the range; no capacity history is recorded for this resource.';
}
