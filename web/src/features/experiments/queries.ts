import { skipToken, useQuery, type Query } from "@tanstack/react-query";

import {
  isBusy,
  POLL_MS,
  useRunMutation,
  type StepName,
} from "@/features/runs/queries";
import { api, unwrap, type Schemas } from "@/lib/api-client";

export type Experiment = Schemas["Experiment"];
export type StepFormat = Schemas["StepFormat"];

/** The steps that can be tried alone, each with the form of its input. */
export function useStepFormats() {
  return useQuery({
    queryKey: ["step-formats"],
    queryFn: () => unwrap(api.GET("/experiments/steps")),
    staleTime: Infinity,
  });
}

/** What the step was given in a run. Without a run it asks for nothing. */
export function useInputOf(step: StepName, runId: string | null) {
  return useQuery({
    queryKey: ["runs", runId, "input", step],
    queryFn: runId
      ? () =>
          unwrap(
            api.GET("/experiments/input", {
              params: { query: { step, run_id: runId } },
            }),
          )
      : skipToken,
  });
}

/** Under "runs" like everything a run shows, so the same buttons work on them. */
export function useExperiments(step: StepName) {
  return useQuery({
    queryKey: ["runs", "experiments", step],
    queryFn: () =>
      unwrap(api.GET("/experiments", { params: { query: { step } } })),
    refetchInterval: (query: Query<Experiment[]>) =>
      query.state.data?.some(isBusy) && POLL_MS,
  });
}

/** `runId` is where the input was taken from. */
export function useTry(step: StepName, runId: string | null) {
  return useRunMutation((input: Record<string, unknown>) =>
    unwrap(api.POST("/experiments", { body: { step, input, run_id: runId } })),
  );
}
