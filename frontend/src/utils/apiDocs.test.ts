import { describe, expect, it } from 'vitest';
import { apiDocsUrl } from './apiDocs';

describe('apiDocsUrl', () => {
  it('links the API docs in development builds', () => {
    expect(apiDocsUrl(true, 'http://localhost:8100')).toBe('http://localhost:8100/docs');
    expect(apiDocsUrl(true, '')).toBe('/docs');
  });

  it('has no link in production builds, where the server turns the docs off', () => {
    expect(apiDocsUrl(false, '')).toBeNull();
  });
});
