import { describe, expect, it } from 'vitest';
import { initialHostname } from './defaultCluster';

describe('initialHostname', () => {
  it('opens on the default cluster', () => {
    expect(initialHostname(['Old', 'New'], 'New')).toBe('New');
  });

  it('opens on the first cluster without a default or when the default is not listed', () => {
    expect(initialHostname(['Old', 'New'], null)).toBe('Old');
    expect(initialHostname(['Old', 'New'], undefined)).toBe('Old');
    expect(initialHostname(['Old', 'New'], 'Gone')).toBe('Old');
  });

  it('has nothing to open without clusters', () => {
    expect(initialHostname([], 'New')).toBeUndefined();
  });
});
