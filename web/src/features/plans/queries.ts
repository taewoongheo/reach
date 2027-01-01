import { skipToken, useQuery, type Query } from "@tanstack/react-query";

import { isWorking, POLL_MS, useRunMutation } from "@/features/runs/queries";
import { api, unwrap, type Schemas } from "@/lib/api-client";

export type Plan = Schemas["PlanRun"];
export type PlanDetail = Schemas["PlanRunDetail"];
export type PlanSettings = Schemas["PlanSettings"];
export type PlanDecision = Schemas["PlanDecision"];
export type Evidence = Schemas["Evidence"];
export type Format = Schemas["Format"];
export type JudgedTopic = Schemas["JudgedTopic"];

export function usePlanOptions() {
  return useQuery({
    queryKey: ["plan-options"],
    queryFn: () => unwrap(api.GET("/plans/options")),
    staleTime: Infinity,
  });
}

// A plan is a run, so its key begins like theirs. Every change to a run then reads it again.
export function usePlans() {
  return useQuery({
    queryKey: ["runs", "plans"],
    queryFn: () => unwrap(api.GET("/plans")),
    refetchInterval: (query: Query<Plan[]>) =>
      query.state.data?.some(({ status }) => isWorking(status)) && POLL_MS,
  });
}

/** Without an id it asks for nothing. */
export function usePlan(id: string | undefined) {
  return useQuery({
    queryKey: ["runs", "plans", id],
    queryFn: id
      ? () => unwrap(api.GET("/plans/{id}", { params: { path: { id } } }))
      : skipToken,
    refetchInterval: (query: Query<PlanDetail>) =>
      query.state.data && isWorking(query.state.data.status) && POLL_MS,
  });
}

export function useCreatePlan() {
  return useRunMutation((settings: PlanSettings) =>
    unwrap(api.POST("/plans", { body: settings })),
  );
}

export function useDecideOnScript(id: string) {
  return useRunMutation((decision: PlanDecision) =>
    unwrap(
      api.POST("/plans/{id}/decision", {
        params: { path: { id } },
        body: decision,
      }),
    ),
  );
}
