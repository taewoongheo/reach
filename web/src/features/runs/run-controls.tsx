import { Button } from "@/components/ui/button";

import {
  useCancelRun,
  useGo,
  usePipelineGraph,
  useRetryRun,
  type RunDetail,
} from "./queries";

/** What a person can do with a run as a whole, wherever it is now. */
export function RunControls({ run }: { run: RunDetail }) {
  if (run.status === "succeeded") return null;
  if (run.status === "paused") return <GoOn run={run} />;
  if (run.status === "failed" || run.status === "cancelled")
    return (
      <Retry
        runId={run.id}
        label={run.only_step ? "다시 시도" : "멈춘 단계부터 다시"}
      />
    );
  return <Cancel runId={run.id} />;
}

function GoOn({ run }: { run: RunDetail }) {
  const { data: graph } = usePipelineGraph();
  const go = useGo(run.id);
  const last = run.steps.at(-1)?.name;
  const next = graph?.steps.find(
    (_, index, steps) => steps[index - 1] === last,
  );
  return (
    <>
      <Button
        size="sm"
        disabled={!next || go.isPending}
        onClick={() => next && go.mutate(next)}
      >
        다음 단계만
      </Button>
      <Button
        variant="outline"
        size="sm"
        disabled={go.isPending}
        onClick={() => go.mutate(null)}
      >
        끝까지
      </Button>
      <Problem error={go.error} />
    </>
  );
}

export function Retry({ runId, label }: { runId: string; label: string }) {
  const retry = useRetryRun(runId);
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        disabled={retry.isPending}
        onClick={() => retry.mutate(undefined)}
      >
        {label}
      </Button>
      <Problem error={retry.error} />
    </>
  );
}

export function Cancel({ runId }: { runId: string }) {
  const cancel = useCancelRun(runId);
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        disabled={cancel.isPending}
        onClick={() => cancel.mutate(undefined)}
      >
        중단
      </Button>
      <Problem error={cancel.error} />
    </>
  );
}

function Problem({ error }: { error: Error | null }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-destructive text-sm">
      {error.message}
    </p>
  );
}
