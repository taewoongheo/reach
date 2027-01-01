/** The plan page with one plan open. */
export function planUrl(id: string) {
  return `/plans?${new URLSearchParams({ id })}`;
}
