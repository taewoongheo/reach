import { useSearchParams } from "next/navigation";

/** The step whose panel is open. It lives in the URL, so it can be linked to and survives a reload. */
export function useSelection() {
  const params = useSearchParams();
  return { runId: params.get("run"), step: params.get("step") };
}

/** The canvas at one run, with the panel of a step open if one is named. */
export function boardUrl(runId: string, step?: string) {
  const params = new URLSearchParams({ run: runId, ...(step && { step }) });
  return `/?${params}`;
}

/** Changes the URL without loading a page. useSelection() still notices. */
export function select(runId: string, step?: string) {
  window.history.replaceState(null, "", boardUrl(runId, step));
}

export function selectNothing() {
  window.history.replaceState(null, "", "/");
}
