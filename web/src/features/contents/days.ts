/**
 * A day is text such as "2026-12-29", the way the server sends it.
 * A Date is a moment, and the same moment can be another day in another time zone.
 */
export function dayOf(date: Date) {
  const month = String(date.getMonth() + 1).padStart(2, "0");
  const day = String(date.getDate()).padStart(2, "0");
  return `${date.getFullYear()}-${month}-${day}`;
}

/** The days a calendar page shows: whole weeks from Monday, so some belong to the next month. */
export function daysOfPage(year: number, month: number) {
  const daysBefore = (new Date(year, month, 1).getDay() + 6) % 7;
  const daysInMonth = new Date(year, month + 1, 0).getDate();
  const weeks = Math.ceil((daysBefore + daysInMonth) / 7);
  return Array.from({ length: weeks * 7 }, (_, index) =>
    // Day 0 is the last day of the month before, and so on.
    dayOf(new Date(year, month, 1 - daysBefore + index)),
  );
}
