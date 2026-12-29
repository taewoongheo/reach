import {
  keepPreviousData,
  skipToken,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
  type Query,
} from "@tanstack/react-query";
import { useMemo } from "react";

import { isRendering } from "@/features/video/queries";
import { api, unwrap, type Schemas } from "@/lib/api-client";

export type RunSummary = Schemas["RunSummary"];
export type RunRecord = Schemas["RunRecord"];
export type RunDetail = Schemas["RunDetail"];
export type RunStatus = RunSummary["status"];
export type StepView = Schemas["StepView"];
export type StepStatus = StepView["status"];
export type StepName = Schemas["StepFormat"]["name"];
export type Decision = Schemas["Decision"];
export type Board = Schemas["Board"];

export const POLL_MS = 1000;
const HISTORY_PAGE = 30;
const MAX_ROWS = 100; // The most the server gives at once.

export function isWorking(status: RunStatus) {
  return status === "queued" || status === "running";
}

/** Whether a run can change without anyone touching it. */
export function isBusy(run: RunDetail) {
  return isWorking(run.status) || isRendering(run.newest_render);
}

/**
 * What is in production, newest first. A run that is asked for by its id joins the others, also
 * when its content is already posted.
 */
export function useBoard(askedFor: string | null) {
  const board = useQuery({
    queryKey: ["runs", "board"],
    queryFn: () =>
      unwrap(
        api.GET("/runs/board", { params: { query: { limit: MAX_ROWS } } }),
      ),
    refetchInterval: (query: Query<Board>) =>
      query.state.data?.runs.some(isBusy) && POLL_MS,
  });
  const isMissing =
    askedFor !== null && board.data?.runs.every(({ id }) => id !== askedFor);
  const { data: other, error } = useRun(isMissing ? askedFor : null);

  const runs = useMemo(
    () =>
      board.data &&
      [...board.data.runs, ...(other ? [other] : [])].sort((a, b) =>
        b.created_at.localeCompare(a.created_at),
      ),
    [board.data, other],
  );
  return { runs, summary: board.data?.summary, error: board.error ?? error };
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

/** Without an id it asks for nothing. */
export function useRun(id: string | null) {
  return useQuery({
    queryKey: ["runs", id],
    queryFn: id
      ? () => unwrap(api.GET("/runs/{id}", { params: { path: { id } } }))
      : skipToken,
    // Ask again while the worker is busy, and stop when nothing can change by itself.
    refetchInterval: (query: Query<RunDetail>) =>
      query.state.data && isBusy(query.state.data) && POLL_MS,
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
  return useRunMutation((run: Schemas["NewRun"]) =>
    unwrap(api.POST("/runs", { body: run })),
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

/** Lets a run go on until the end of a step, or with null until the end of all. */
export function useGo(id: string) {
  return useRunMutation((step: StepName | null) =>
    unwrap(
      api.POST("/runs/{id}/go", { params: { path: { id } }, body: { step } }),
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
export function useRunMutation<Input, Output>(
  mutationFn: (input: Input) => Promise<Output>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["runs"] }),
  });
}
