import { describe, expect, it } from 'vitest';
import { clusterOptionLabel, clusterStatus, statusActions } from './clusterStatus';

describe('clusterStatus', () => {
  it('names the three states', () => {
    expect(clusterStatus({ active: true, archived: false })).toBe('active');
    expect(clusterStatus({ active: false, archived: false })).toBe('inactive');
    expect(clusterStatus({ active: false, archived: true })).toBe('archived');
    expect(clusterStatus({ active: true })).toBe('active');
  });

  it('offers archiving to active and inactive clusters and only restoring to archived ones', () => {
    expect(statusActions('active')).toEqual(['deactivate', 'archive']);
    expect(statusActions('inactive')).toEqual(['activate', 'archive']);
    expect(statusActions('archived')).toEqual(['restore']);
  });

  it('marks archived clusters in the cluster selector', () => {
    expect(clusterOptionLabel('DAIC', ['DAIC'])).toBe('DAIC (archived)');
    expect(clusterOptionLabel('DAIC (new)', ['DAIC'])).toBe('DAIC (new)');
    expect(clusterOptionLabel('DAIC', undefined)).toBe('DAIC');
  });
});
