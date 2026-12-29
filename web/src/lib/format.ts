const dateTime = new Intl.DateTimeFormat("ko-KR", {
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDateTime(iso: string) {
  return dateTime.format(new Date(iso));
}

const number = new Intl.NumberFormat("ko-KR");

export function formatNumber(value: number) {
  return number.format(value);
}

/** 3.2초, 48초, 2분 5초 */
export function formatDuration(ms: number) {
  if (ms < 10_000) return `${(ms / 1000).toFixed(1)}초`;
  const seconds = Math.round(ms / 1000);
  if (seconds < 60) return `${seconds}초`;
  return `${Math.floor(seconds / 60)}분 ${seconds % 60}초`;
}
