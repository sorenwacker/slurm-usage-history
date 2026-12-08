import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const css = readFileSync(join(__dirname, '..', 'App.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');

/** Returns the declaration blocks of every rule whose selector list contains `selector`. */
function blocksFor(selector: string): string[] {
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter(([, selectors]) => selectors.split(',').some((s) => s.trim() === selector))
    .map(([, , block]) => block);
}

describe('dashboard layout', () => {
  it('lets the main content fill the row instead of capping it by the sidebar width', () => {
    const blocks = blocksFor('.main-content');
    expect(blocks.length).toBeGreaterThan(0);
    expect(blocks.filter((b) => b.includes('--sidebar-width'))).toEqual([]);
  });

  it('lets the main content shrink below its charts so a wide chart cannot push it past the viewport', () => {
    expect(blocksFor('.main-content').some((b) => /min-width:\s*0\b/.test(b))).toBe(true);
  });
});

describe('efficiency charts', () => {
  it('span the full content width at every container width', () => {
    const multiColumn = blocksFor('.efficiency-row').filter((b) => /grid-template-columns:\s*(1fr\s+1fr|repeat\()/.test(b));
    expect(multiColumn).toEqual([]);
  });
});

describe('section rows', () => {
  const read = (...parts: string[]) => readFileSync(join(__dirname, '..', 'components', 'charts', ...parts), 'utf8');
  const jobs = read('sections', 'UsersJobsSection.tsx');
  const resources = read('sections', 'ResourceSection.tsx');

  it('opens the jobs and resource sections with the same row, the per-job chart inside it', () => {
    const jobsRow = jobs.slice(jobs.indexOf('Jobs</h2>'));
    const rowsBeforeNodes = [...jobsRow.slice(0, jobsRow.indexOf('data.nodes_per_job')).matchAll(/className="([^"]*row[^"]*)"/g)]
      .map((m) => m[1]);
    expect(rowsBeforeNodes).toEqual(['section-top-row']);
    expect(resources.includes('className="section-top-row"')).toBe(true);
    expect(jobs.includes('chart-row full-width')).toBe(false);
  });

  it('puts the legend of stacked charts above the plot, clear of the axis title', () => {
    const legend = read('StackedPercentageChart.tsx').match(/legend: \{([\s\S]*?)\}/);
    expect(legend?.[1]).toMatch(/yanchor: 'bottom'/);
    expect(legend?.[1]).toMatch(/\by: 1(\.\d+)?,/);
  });
});
