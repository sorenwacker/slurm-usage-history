import { createContext, useContext } from 'react';

/** A day on which the cluster's nodes, CPUs, GPUs or memory changed (docs/user-guide/dashboard.md). */
export interface HardwareChange {
  date: string;
  label: string;
}

interface MarkerShape {
  type: 'line';
  xref: 'x';
  yref: 'paper';
  x0: string;
  x1: string;
  y0: number;
  y1: number;
  line: { color: string; width: number; dash: 'dot' };
}

interface MarkerAnnotation {
  x: string;
  xref: 'x';
  yref: 'paper';
  y: number;
  text: string;
  hovertext: string;
  showarrow: false;
  xanchor: 'left';
  yanchor: 'bottom';
  font: { size: number; color: string };
}

/** The first change of a label ("+17 nodes"), or "Accounting record starts" for the first period. */
function shortLabel(label: string): string {
  const start = 'Accounting record starts';
  return label.startsWith(start) ? start : label.split(', ')[0];
}

/** Plotly shapes and annotations for the changes inside the selected range [start, end] (ISO dates). */
export function hardwareMarkerLayout(
  changes: HardwareChange[],
  start: string,
  end: string,
  color: string,
): { shapes: MarkerShape[]; annotations: MarkerAnnotation[] } {
  const inRange = changes.filter((change) => (!start || change.date >= start) && (!end || change.date <= end));
  return {
    shapes: inRange.map((change) => ({
      type: 'line',
      xref: 'x',
      yref: 'paper',
      x0: change.date,
      x1: change.date,
      y0: 0,
      y1: 1,
      line: { color, width: 1, dash: 'dot' },
    })),
    annotations: inRange.map((change) => ({
      x: change.date,
      xref: 'x',
      yref: 'paper',
      y: 1,
      text: shortLabel(change.label),
      hovertext: change.label,
      showarrow: false,
      xanchor: 'left',
      yanchor: 'bottom',
      font: { size: 10, color },
    })),
  };
}

/** The cluster's hardware changes and the selected range, provided by the dashboard to its time-series charts. */
export const HardwareChangesContext = createContext<{ changes: HardwareChange[]; start: string; end: string }>({
  changes: [],
  start: '',
  end: '',
});

/** Whether a chart's x axis holds dates (time series) rather than categories such as node names. */
export function isTimeAxis(x: readonly unknown[] | undefined): boolean {
  // Days and weeks are YYYY-MM-DD, months YYYY-MM; yearly axes are plain numbers and get no markers
  return typeof x?.[0] === 'string' && /^\d{4}-\d{2}/.test(x[0]);
}

const NO_MARKERS = { shapes: [], annotations: [] };

/** Marker shapes and annotations for a chart from the dashboard's context; none unless its x axis holds dates. */
export function useHardwareMarkers(color: string, x: readonly unknown[] | undefined) {
  const { changes, start, end } = useContext(HardwareChangesContext);
  return isTimeAxis(x) ? hardwareMarkerLayout(changes, start, end, color) : NO_MARKERS;
}
