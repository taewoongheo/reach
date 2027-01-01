import type { Format } from "./queries";

/** The parts of the script a search is for, as people call them. */
export function slotTitles(format: Format, search: Format["searches"][number]) {
  return format.slots
    .filter(({ name }) => search.slots.includes(name))
    .map(({ title }) => title)
    .join(", ");
}
