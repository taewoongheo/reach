/** The formats page with one format open. */
export function formatUrl(name: string) {
  return `/formats?${new URLSearchParams({ name })}`;
}
