import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const css = readFileSync(join(__dirname, 'admin.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '');
const clusters = readFileSync(join(__dirname, 'AdminClusters.tsx'), 'utf8');

function blocksFor(selector: string): string[] {
  return [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)]
    .filter(([, selectors]) => selectors.split(',').some((s) => s.trim() === selector))
    .map(([, , block]) => block);
}

describe('cluster table actions', () => {
  it('centres the action buttons vertically in rows of any height', () => {
    expect(blocksFor('.cp-table td.cp-actions-cell').some((b) => /vertical-align:\s*middle/.test(b))).toBe(true);
  });

  it('draws a link styled as a button without an underline', () => {
    expect(blocksFor('.cp-btn').some((b) => /text-decoration:\s*none/.test(b))).toBe(true);
  });

  it('gives Activate and Deactivate the same width so Delete lines up across rows', () => {
    expect(clusters).toContain('cp-btn-toggle');
    expect(blocksFor('.cp-btn-toggle').some((b) => /min-width:/.test(b))).toBe(true);
  });
});
