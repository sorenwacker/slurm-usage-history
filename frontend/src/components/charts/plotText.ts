// Plotly renders trace text as pseudo-HTML (<a href>, <b>, <br>, ...). Names come from SLURM through the
// agent, so they are escaped before they reach a chart (docs/user-guide/dashboard.md, Names in charts).
// Plotly decodes these entities back to the plain characters when it draws the text.

const TEXT_FIELDS = ['name', 'x', 'y', 'labels', 'text', 'hovertext'] as const;

/** The text with the characters Plotly reads as markup replaced by entities. */
export function escapePlotlyText(value: string): string {
  return value.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function escapeValue(value: unknown): unknown {
  if (typeof value === 'string') return escapePlotlyText(value);
  if (Array.isArray(value)) return value.map(escapeValue);
  return value;
}

/**
 * A copy of the trace with names, categories, labels and text escaped.
 * Templates and customdata are left as they are: the charts build their markup there themselves.
 */
export function escapeTraceText<T extends object>(trace: T): T {
  const escaped = { ...trace } as Record<string, unknown>;
  for (const field of TEXT_FIELDS) {
    if (field in escaped) escaped[field] = escapeValue(escaped[field]);
  }
  return escaped as T;
}
