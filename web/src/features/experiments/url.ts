import type { StepName } from "@/features/runs/queries";

/** The page where a step is tried alone, with the input it was given in a run if one is named. */
export function experimentsUrl(step: StepName, runId?: string | null) {
  const params = new URLSearchParams({ step, ...(runId && { run: runId }) });
  return `/experiments?${params}`;
}
