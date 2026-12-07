import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { escapePlotlyText, escapeTraceText } from './plotText';

const LINK = '<a href="https://x.example">x</a>';

describe('chart names are plain text', () => {
  it('escapes the characters Plotly reads as markup', () => {
    expect(escapePlotlyText(LINK)).toBe('&lt;a href="https://x.example"&gt;x&lt;/a&gt;');
    expect(escapePlotlyText('R&D')).toBe('R&amp;D');
    expect(escapePlotlyText('ewi-insy')).toBe('ewi-insy');
  });

  it('escapes names, categories, labels and text of a trace', () => {
    const trace = escapeTraceText({
      type: 'bar',
      name: LINK,
      x: [LINK, 'gpu01'],
      y: [1, 2],
      labels: [LINK],
      text: LINK,
      hovertext: [LINK],
    });

    expect(JSON.stringify(trace)).not.toContain('<a');
    expect(trace.x).toEqual(['&lt;a href="https://x.example"&gt;x&lt;/a&gt;', 'gpu01']);
    expect(trace.y).toEqual([1, 2]);
  });

  it('keeps the markup the charts build themselves in customdata and templates', () => {
    const trace = escapeTraceText({ customdata: ['<br>Configured: 8 cores'], hovertemplate: '%{x}<br>%{y}' });

    expect(trace.customdata).toEqual(['<br>Configured: 8 cores']);
    expect(trace.hovertemplate).toBe('%{x}<br>%{y}');
  });

  it('is applied by the Plot wrapper every chart uses', () => {
    const wrapper = readFileSync(join(__dirname, 'Plot.ts'), 'utf8');
    expect(wrapper).toMatch(/data:\s*props\.data\.map\(escapeTraceText\)/);
  });
});
