import { describe, expect, it } from 'vitest';
import { countedJobs, dimensionLabel, stackedBy } from './captionHelpers';

describe('dimensionLabel', () => {
  it('maps dimensions to caption wording', () => {
    expect(dimensionLabel('Account')).toBe('account');
    expect(dimensionLabel('State')).toBe('job state');
    expect(dimensionLabel('QOS')).toBe('QoS');
    expect(dimensionLabel(null)).toBeNull();
    expect(dimensionLabel('')).toBeNull();
  });
});

describe('stackedBy', () => {
  it('appends the dimension only when one is active', () => {
    expect(stackedBy('Jobs submitted per period.', 'account')).toBe('Jobs submitted per period, stacked by account.');
    expect(stackedBy('Jobs submitted per period.', null)).toBe('Jobs submitted per period.');
  });
});

describe('countedJobs', () => {
  it('names how many jobs a per-job chart counts', () => {
    expect(countedJobs({ x: ['1'], y: [202813], jobs: 202813 })).toBe('(202,813 jobs)');
    expect(countedJobs({ x: ['1'], y: [1], jobs: 1 })).toBe('(1 job)');
  });

  it('is empty for charts that do not report a count', () => {
    expect(countedJobs({ x: [], y: [] })).toBe('');
    expect(countedJobs(undefined)).toBe('');
  });
});
