import { describe, expect, it } from 'vitest';
import { gaugeCaption } from './gaugeCaption';

describe('gaugeCaption', () => {
  it('names the recorded history when the gauge used it', () => {
    expect(gaugeCaption('history')).toBe('Capacity as SLURM accounting recorded it for each period of the range.');
  });

  it('names the last sync and says the history is missing otherwise', () => {
    expect(gaugeCaption('last sync')).toBe(
      'Capacity from the last configuration sync, over nodes with known capacity that SLURM reports or that ran jobs in the range; no capacity history is recorded for this resource.',
    );
    expect(gaugeCaption(undefined)).toBe(gaugeCaption('last sync'));
  });

  it('names the dates the accounting record covers when it starts inside the range', () => {
    expect(gaugeCaption('history', { start: '2026-10-02', end: '2026-12-07' })).toBe(
      'Capacity as SLURM accounting recorded it for each period of the range. The record covers 2026-10-02 to 2026-12-07 of the range; jobs before it are not counted.',
    );
  });
});
