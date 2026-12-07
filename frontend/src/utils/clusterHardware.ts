import { formatNumber } from './format';

/** The cluster's hardware at the end of the selected range, as the charts response sends it (docs/user-guide/dashboard.md). */
export interface ClusterHardware {
  nodes: number;
  cpus: number;
  gpus: number | null;
  memory_gb: number;
  source: 'history' | 'last sync';
  changes: number | null;
}

export interface HardwareCardText {
  value: string;
  detail: string;
  note: string;
}

const changesNote = (changes: number | null): string => {
  if (changes === null) return 'From the last configuration sync';
  if (changes === 0) return 'No hardware change in range';
  return `${formatNumber(changes)} hardware change${changes === 1 ? '' : 's'} in range`;
};

/** Text of the hardware card, or null when no hardware is known for the range. */
export function hardwareCard(hardware: ClusterHardware | null | undefined): HardwareCardText | null {
  if (!hardware) return null;
  const parts = [`${formatNumber(hardware.cpus)} CPUs`];
  if (hardware.gpus !== null) parts.push(`${formatNumber(hardware.gpus)} GPUs`);
  parts.push(`${formatNumber(hardware.memory_gb)} GB memory`);
  return {
    value: `${formatNumber(hardware.nodes)} nodes`,
    detail: parts.join(' · '),
    note: hardware.source === 'last sync' ? changesNote(null) : changesNote(hardware.changes),
  };
}
