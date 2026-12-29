import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type Query,
} from "@tanstack/react-query";

import { api, unwrap, type Schemas } from "@/lib/api-client";

export type RunSummary = Schemas["RunSummary"];
export type RunRecord = Schemas["RunRecord"];
export type RunDetail = Schemas["RunDetail"];
export type RunStatus = RunSummary["status"];
export type StepView = Schemas["StepView"];
export type StepStatus = StepView["status"];
export type Decision = Schemas["Decision"];

const POLL_MS = 1000;
const HISTORY_PAGE = 30;

export function isWorking(status: RunStatus) {
  return status === "queued" || status === "running";
}

export function useRuns() {
  return useQuery({
    queryKey: ["runs"],
    queryFn: () => unwrap(api.GET("/runs")),
    refetchInterval: (query: Query<RunRecord[]>) =>
      query.state.data?.some((run) => isWorking(run.status)) && POLL_MS,
  });
}

export function useRunHistory(filter: {
  exercise: string;
  status: RunStatus | undefined;
}) {
  return useInfiniteQuery({
    queryKey: ["runs", "history", filter],
    queryFn: ({ pageParam: before }) =>
      unwrap(
        api.GET("/runs", {
          params: { query: { ...filter, before, limit: HISTORY_PAGE } },
        }),
      ),
    initialPageParam: undefined as string | undefined,
    // A page that isn't full is the last one.
    getNextPageParam: (page) =>
      page.length === HISTORY_PAGE ? page[page.length - 1].id : undefined,
    placeholderData: keepPreviousData,
  });
}

export function useRun(id: string) {
  return useQuery({
    queryKey: ["runs", id],
    queryFn: () => unwrap(api.GET("/runs/{id}", { params: { path: { id } } })),
    // Ask again while the worker is busy, and stop when nothing can change by itself.
    refetchInterval: (query: Query<RunDetail>) =>
      query.state.data && isWorking(query.state.data.status) && POLL_MS,
  });
}

export function usePipelineGraph() {
  return useQuery({
    queryKey: ["pipeline-graph"],
    queryFn: () => unwrap(api.GET("/runs/graph")),
    staleTime: Infinity,
  });
}

export function useStepDetail(runId: string, step: StepView) {
  return useQuery({
    // The status is part of the key, so the detail is read again when the step finishes.
    queryKey: ["step", step.id, step.status],
    queryFn: () =>
      unwrap(
        api.GET("/runs/{id}/steps/{step_id}", {
          params: { path: { id: runId, step_id: step.id } },
        }),
      ),
  });
}

export function useCreateRun() {
  return useRunMutation((exercise: string) =>
    unwrap(api.POST("/runs", { body: { exercise } })),
  );
}

export function useDecide(id: string) {
  return useRunMutation((decision: Decision) =>
    unwrap(
      api.POST("/runs/{id}/decision", {
        params: { path: { id } },
        body: decision,
      }),
    ),
  );
}

export function useRetryRun(id: string) {
  return useRunMutation(() =>
    unwrap(api.POST("/runs/{id}/retry", { params: { path: { id } } })),
  );
}

export function useCancelRun(id: string) {
  return useRunMutation(() =>
    unwrap(api.POST("/runs/{id}/cancel", { params: { path: { id } } })),
  );
}

/** Every change to a run also changes the lists it appears in. */
function useRunMutation<Input, Output>(
  mutationFn: (input: Input) => Promise<Output>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["runs"] }),
  });
}
