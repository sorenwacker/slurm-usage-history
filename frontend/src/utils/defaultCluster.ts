/** The cluster the dashboard opens on: the default set in the admin panel if it is listed, else the first one. */
export function initialHostname(hostnames: string[], defaultHostname: string | null | undefined): string | undefined {
  if (defaultHostname && hostnames.includes(defaultHostname)) return defaultHostname;
  return hostnames[0];
}
