import { Button } from "@/components/ui/button";
import { stepLabel } from "@/features/runs/labels";
import { useGo, type RunDetail, type StepName } from "@/features/runs/queries";

import { PUBLISH } from "./layout";

/** Lets the run go as far as this step and no further, before the later ones cost anything. */
export function StopHere({
  run,
  names,
  name,
}: {
  run: RunDetail;
  /** Every step in order. */
  names: string[];
  name: string;
}) {
  const go = useGo(run.id);
  if (!isAhead(run, names, name)) return null;
  const stopsHere = run.stop_after === name;
  return (
    <div className="bg-muted/60 my-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm">
      {stopsHere
        ? `${stepLabel(name)}까지만 실행하고 멈춥니다.`
        : "이 단계의 결과를 보고 나서 이어 갈 수 있습니다."}
      <Button
        size="sm"
        variant={stopsHere ? "outline" : "default"}
        disabled={go.isPending}
        onClick={() => go.mutate(stopsHere ? null : name)}
      >
        {stopsHere ? "멈추지 않기" : "여기까지만 실행"}
      </Button>
      {go.error && (
        <p role="alert" className="text-destructive w-full">
          {go.error.message}
        </p>
      )}
    </div>
  );
}

/** Whether the run still has to finish this step. */
function isAhead(
  run: RunDetail,
  names: string[],
  name: string,
): name is StepName {
  if (name === PUBLISH || run.status === "succeeded") return false;
  const last = run.steps.at(-1);
  if (!last) return true;
  if (last.name === name) return last.status !== "succeeded";
  return names.indexOf(name) > names.indexOf(last.name);
}
