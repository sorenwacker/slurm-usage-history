import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { apiBaseUrl } from './baseUrl';

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.(ts|tsx)$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : [];
  });
}

describe('apiBaseUrl', () => {
  it('calls the page own origin in a production build without VITE_API_URL', () => {
    expect(apiBaseUrl(undefined, false)).toBe('');
    expect(apiBaseUrl('', false)).toBe('');
  });

  it('calls the backend on localhost:8100 from the Vite dev server', () => {
    expect(apiBaseUrl(undefined, true)).toBe('http://localhost:8100');
  });

  it('uses VITE_API_URL when it is set', () => {
    expect(apiBaseUrl('https://dashboard.example.org', false)).toBe('https://dashboard.example.org');
  });

  it('is the only place that reads VITE_API_URL', () => {
    const readers = sourceFiles(join(__dirname, '..'))
      .filter((path) => readFileSync(path, 'utf8').includes('VITE_API_URL'))
      .map((path) => path.split('/src/')[1]);
    expect(readers).toEqual(['api/baseUrl.ts']);
  });
});
