import { Button } from "@/components/ui/button";

import { useCancelRun, useRetryRun, type RunDetail } from "./queries";

export function RunControls({ run }: { run: RunDetail }) {
  const retry = useRetryRun(run.id);
  const cancel = useCancelRun(run.id);

  if (run.status === "succeeded") return null;
  if (run.status === "failed" || run.status === "cancelled")
    return (
      <Button
        variant="outline"
        size="sm"
        disabled={retry.isPending}
        onClick={() => retry.mutate(undefined)}
      >
        멈춘 단계부터 다시
      </Button>
    );
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={cancel.isPending}
      onClick={() => cancel.mutate(undefined)}
    >
      중단
    </Button>
  );
}
