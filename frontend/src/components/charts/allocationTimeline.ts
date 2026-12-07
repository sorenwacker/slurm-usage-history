/** Allocation over time as the charts response sends it (docs/user-guide/utilization.md, Allocation over time). */
export type CapacitySource = 'history' | 'last sync';
export type AllocationResource = 'cpu' | 'gpu' | 'memory';

export interface AllocationTimeline {
  x: (string | number)[];
  cpu?: (number | null)[];
  gpu?: (number | null)[];
  memory?: (number | null)[];
  capacity_source?: Record<AllocationResource, CapacitySource>;
}

export interface AllocationSeries {
  x: (string | number)[];
  y: (number | null)[];
  source: CapacitySource | undefined;
}

/** One resource's line, or null when no period has a value. Gaps stay null so the line is not drawn through them. */
export function allocationSeries(
  timeline: AllocationTimeline | undefined,
  resource: AllocationResource,
): AllocationSeries | null {
  const y = timeline?.[resource];
  if (!timeline || !y || y.every((value) => value === null)) return null;
  return { x: timeline.x, y, source: timeline.capacity_source?.[resource] };
}
