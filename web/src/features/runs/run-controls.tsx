import { Button } from "@/components/ui/button";

import { useCancelRun, useRetryRun, type RunDetail } from "./queries";

export function RunControls({ run }: { run: RunDetail }) {
  const retry = useRetryRun(run.id);
  const cancel = useCancelRun(run.id);

  if (run.status === "succeeded") return null;
  const stopped = run.status === "failed" || run.status === "cancelled";
  const action = stopped ? retry : cancel;
  return (
    <>
      <Button
        variant="outline"
        size="sm"
        disabled={action.isPending}
        onClick={() => action.mutate(undefined)}
      >
        {stopped ? "멈춘 단계부터 다시" : "중단"}
      </Button>
      {action.error && (
        <p role="alert" className="text-destructive text-sm">
          {action.error.message}
        </p>
      )}
    </>
  );
}
