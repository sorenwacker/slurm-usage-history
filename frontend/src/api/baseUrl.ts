/**
 * Where the API is. The dashboard serves the frontend and the API from one origin, and its CSP allows requests
 * only to that origin, so a production build calls its own origin unless VITE_API_URL is set; the Vite dev server
 * on port 5173 calls the backend on localhost:8100 (docs/getting-started/installation.md, Frontend Configuration).
 */
export function apiBaseUrl(configured: string | undefined, isDevelopmentBuild: boolean): string {
  if (configured) return configured;
  return isDevelopmentBuild ? 'http://localhost:8100' : '';
}

export const API_BASE_URL = apiBaseUrl(import.meta.env.VITE_API_URL, import.meta.env.DEV);
