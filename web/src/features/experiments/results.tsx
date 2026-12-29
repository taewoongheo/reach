import Link from "next/link";
import type { Ref } from "react";

import { Button } from "@/components/ui/button";
import { Disclosure } from "@/features/runs/disclosure";
import { stepLabel } from "@/features/runs/labels";
import { RunControls } from "@/features/runs/run-controls";
import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { StepLog } from "@/features/runs/step-log";
import { StepResult } from "@/features/runs/step-result";
import { formatDateTime } from "@/lib/format";

import type { Experiment, StepFormat } from "./queries";
import { experimentsUrl } from "./url";

/** The experiments with one step beside each other, the newest first, to compare them. */
export function Results({
  ref,
  experiments,
  error,
  next,
  onReuse,
}: {
  ref: Ref<HTMLOListElement>;
  experiments: Experiment[] | undefined;
  error: Error | null;
  /** The step that can go on with a result. */
  next: StepFormat | undefined;
  onReuse: (input: Experiment["input"]) => void;
}) {
  if (error)
    return (
      <p role="alert" className="text-destructive p-8 text-sm">
        불러오지 못했습니다: {error.message}
      </p>
    );
  if (experiments?.length === 0)
    return (
      <p className="text-muted-foreground p-8 text-sm">
        아직 해 본 실험이 없습니다. 왼쪽에서 입력을 고르고 실행하면 결과가
        여기에 나란히 쌓입니다.
      </p>
    );
  return (
    <ol
      ref={ref}
      aria-label="결과"
      className="flex min-w-0 flex-1 gap-4 overflow-x-auto p-6"
    >
      {experiments?.map((experiment) => (
        <li
          key={experiment.id}
          className="w-108 shrink-0 overflow-y-auto rounded-2xl border px-5 pb-5"
        >
          <Result
            experiment={experiment}
            next={next}
            onReuse={() => onReuse(experiment.input)}
          />
        </li>
      ))}
    </ol>
  );
}

function Result({
  experiment,
  next,
  onReuse,
}: {
  experiment: Experiment;
  next: StepFormat | undefined;
  onReuse: () => void;
}) {
  const execution = experiment.steps.at(-1);
  return (
    <article>
      <header className="bg-background sticky top-0 z-10 -mx-5 mb-4 flex min-h-13 flex-wrap items-center gap-x-3 gap-y-1 border-b px-5 py-2.5">
        <RunStatusBadge status={experiment.status} />
        <time
          dateTime={experiment.created_at}
          className="text-muted-foreground text-xs"
        >
          {formatDateTime(experiment.created_at)}
        </time>
        <span className="ml-auto flex items-center gap-2">
          <RunControls run={experiment} />
          <Button variant="outline" size="sm" onClick={onReuse}>
            입력 다시 쓰기
          </Button>
          {next && experiment.status === "succeeded" && (
            <Button
              variant="outline"
              size="sm"
              title={`이 결과로 "${stepLabel(next.name)}" 실험하기`}
              nativeButton={false}
              render={<Link href={experimentsUrl(next.name, experiment.id)} />}
            >
              다음 단계로
            </Button>
          )}
        </span>
      </header>
      {execution && (
        <>
          <StepResult run={experiment} execution={execution} />
          <StepLog runId={experiment.id} executions={experiment.steps} />
        </>
      )}
      <Disclosure title="입력 (JSON)" content={experiment.input} />
    </article>
  );
}
