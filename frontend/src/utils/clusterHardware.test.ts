import { describe, expect, it } from 'vitest';
import { hardwareCard } from './clusterHardware';

const DAIC = { nodes: 46, cpus: 2240, gpus: 111, memory_gb: 27500, source: 'history' as const, changes: 1 };

describe('hardwareCard', () => {
  it('shows nodes as the value and CPUs, GPUs and memory below', () => {
    expect(hardwareCard(DAIC)).toEqual({
      value: '46 nodes',
      detail: '2,240 CPUs · 111 GPUs · 27,500 GB memory',
      note: '1 hardware change in range',
    });
  });

  it('counts several changes and says when there was none', () => {
    expect(hardwareCard({ ...DAIC, changes: 2 }).note).toBe('2 hardware changes in range');
    expect(hardwareCard({ ...DAIC, changes: 0 }).note).toBe('No hardware change in range');
  });

  it('leaves out GPUs SLURM did not record and keeps fractional memory', () => {
    expect(hardwareCard({ ...DAIC, nodes: 4, cpus: 4, gpus: null, memory_gb: 0.4 }).detail).toBe('4 CPUs · 0.4 GB memory');
  });

  it('names the last sync when there is no capacity history', () => {
    expect(hardwareCard({ ...DAIC, source: 'last sync', changes: null }).note).toBe('From the last configuration sync');
  });

  it('is absent without hardware', () => {
    expect(hardwareCard(null)).toBeNull();
    expect(hardwareCard(undefined)).toBeNull();
  });
});
