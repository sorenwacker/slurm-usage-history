/** The API docs link for the footer; production builds have none, because the server turns the docs off there. */
export function apiDocsUrl(isDevelopmentBuild: boolean, apiBaseUrl: string): string | null {
  return isDevelopmentBuild ? `${apiBaseUrl}/docs` : null;
}
