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

  it('gives Make default and Unset default the same width', () => {
    expect(clusters).toContain('cp-btn-default');
    expect(blocksFor('.cp-btn-default').some((b) => /min-width:/.test(b))).toBe(true);
  });

  it('keeps an empty slot where an archived cluster has one status button instead of two', () => {
    expect(clusters).toContain('cp-btn-placeholder');
    expect(blocksFor('.cp-btn-placeholder').some((b) => /visibility:\s*hidden/.test(b))).toBe(true);
  });
});
