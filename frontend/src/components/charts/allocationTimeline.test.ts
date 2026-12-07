import { describe, expect, it } from 'vitest';
import { allocationSeries } from './allocationTimeline';

const TIMELINE = {
  x: ['2026-11-12T00:00:00', '2026-11-13T00:00:00', '2026-11-14T00:00:00'],
  cpu: [43.4, 30.1, 22.3],
  gpu: [null, 50, 27],
  memory: [null, null, null],
  capacity_source: { cpu: 'history', gpu: 'history', memory: 'last sync' } as const,
};

describe('allocationSeries', () => {
  it('returns the periods and percentages of one resource with its capacity source', () => {
    expect(allocationSeries(TIMELINE, 'cpu')).toEqual({ x: TIMELINE.x, y: [43.4, 30.1, 22.3], source: 'history' });
  });

  it('keeps gaps as null so the line is not drawn through them', () => {
    expect(allocationSeries(TIMELINE, 'gpu')?.y).toEqual([null, 50, 27]);
  });

  it('has no chart when no period has a value', () => {
    expect(allocationSeries(TIMELINE, 'memory')).toBeNull();
    expect(allocationSeries(undefined, 'cpu')).toBeNull();
  });
});
