import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { hardwareMarkerLayout, isTimeAxis } from './hardwareMarkers';

const CHANGES = [
  { date: '2026-10-02', label: 'Accounting record starts: 29 nodes, 1,152 CPUs, 60 GPUs, 15,500 GB memory' },
  { date: '2026-11-13', label: '+17 nodes, CPUs 1,152 → 2,240, GPUs 60 → 111, memory 15,500 → 27,500 GB' },
];

describe('hardwareMarkerLayout', () => {
  it('draws a vertical line and a label per change inside the selected range', () => {
    const { shapes, annotations } = hardwareMarkerLayout(CHANGES, '2026-11-01', '2026-11-30', '#888');

    expect(shapes).toHaveLength(1);
    expect(shapes[0]).toMatchObject({ type: 'line', x0: '2026-11-13', x1: '2026-11-13', yref: 'paper', y0: 0, y1: 1 });
    expect(annotations).toHaveLength(1);
    expect(annotations[0]).toMatchObject({ x: '2026-11-13', text: '+17 nodes', hovertext: CHANGES[1].label });
  });

  it('labels the start of the accounting record', () => {
    const { annotations } = hardwareMarkerLayout(CHANGES, '2026-09-01', '2026-12-31', '#888');

    expect(annotations.map((a) => a.text)).toEqual(['Accounting record starts', '+17 nodes']);
  });

  it('includes changes on the first and last day of the range', () => {
    expect(hardwareMarkerLayout(CHANGES, '2026-10-02', '2026-11-13', '#888').shapes).toHaveLength(2);
  });

  it('draws nothing without changes in the range or without a history', () => {
    expect(hardwareMarkerLayout(CHANGES, '2026-12-01', '2026-12-31', '#888').shapes).toEqual([]);
    expect(hardwareMarkerLayout([], '2026-01-01', '2026-12-31', '#888').annotations).toEqual([]);
  });

  it('only treats date axes as time series', () => {
    expect(isTimeAxis(['2026-11-13', '2026-11-14'])).toBe(true);
    expect(isTimeAxis(['2026-11-02T00:00:00'])).toBe(true);
    expect(isTimeAxis(['2026-10', '2026-11'])).toBe(true);
    expect(isTimeAxis([2025, 2026])).toBe(false);
    expect(isTimeAxis(['gpu12', 'gpu14'])).toBe(false);
    expect(isTimeAxis([])).toBe(false);
  });

  it('is used by every time-series chart', () => {
    for (const name of ['TimelineChart', 'StackedAreaChart', 'StackedPercentageChart']) {
      expect(readFileSync(join(__dirname, `${name}.tsx`), 'utf8')).toContain('useHardwareMarkers(');
    }
  });
});
