import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';

const SRC = join(__dirname, '..');

function sourceFiles(dir: string): string[] {
  return readdirSync(dir).flatMap((name) => {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) return sourceFiles(path);
    return /\.(ts|tsx)$/.test(name) && !/\.test\.tsx?$/.test(name) ? [path] : [];
  });
}

describe('the admin token stays in its HttpOnly cookie', () => {
  const files = sourceFiles(SRC).map((path) => ({ path, text: readFileSync(path, 'utf8') }));

  it('never puts a token into the page storage', () => {
    const offenders = files
      .flatMap(({ path, text }) =>
        text.split('\n').filter((line) => /(local|session)Storage\.\w+\([^)]*token/i.test(line)).map((line) => `${path}: ${line.trim()}`),
      );
    expect(offenders).toEqual([]);
  });

  it('sends no Authorization header; the browser sends the cookie', () => {
    expect(files.filter(({ text }) => /Authorization|Bearer/.test(text)).map(({ path }) => path)).toEqual([]);
  });
});
