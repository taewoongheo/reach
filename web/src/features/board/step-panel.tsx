"use client";

import { FlaskConical, X } from "lucide-react";
import Link from "next/link";
import { useEffect } from "react";

import { Button } from "@/components/ui/button";
import { useStepFormats } from "@/features/experiments/queries";
import { experimentsUrl } from "@/features/experiments/url";
import { stepLabel } from "@/features/runs/labels";
import type { RunDetail } from "@/features/runs/queries";
import { RunControls } from "@/features/runs/run-controls";
import { StepLog } from "@/features/runs/step-log";
import { StepResult } from "@/features/runs/step-result";

import {
  currentExecution,
  PUBLISH,
  publishStatus,
  statusLabel,
} from "./layout";
import { PublishPanel } from "./publish-panel";
import { StopHere } from "./stop-here";

/** The panel beside the canvas with everything about one step. The canvas stays usable. */
export function StepPanel({
  run,
  names,
  name,
  onClose,
  onPublished,
}: {
  run: RunDetail;
  /** Every step in order. */
  names: string[];
  /** The step to show. */
  name: string;
  onClose: () => void;
  onPublished: () => void;
}) {
  useEffect(() => {
    function closeOnEscape(event: KeyboardEvent) {
      // While someone writes, Escape must not throw away what they wrote.
      const writes =
        event.target instanceof Element &&
        event.target.matches("input, textarea");
      if (event.key === "Escape" && !writes) onClose();
    }
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  const current = currentExecution(run, names, name);
  const executions = run.steps.filter((step) => step.name === name);
  const status = name === PUBLISH ? publishStatus(run) : current?.status;
  return (
    <aside
      aria-labelledby="panel-title"
      // `nokey` keeps the canvas from taking the space bar away from what is in here.
      className="nokey bg-background shadow-board animate-in fade-in slide-in-from-right-4 absolute inset-y-3 right-3 z-10 flex w-[min(30rem,calc(100%-1.5rem))] flex-col overflow-hidden rounded-3xl break-keep duration-300 motion-reduce:animate-none"
    >
      <header className="flex items-start justify-between gap-3 px-6 pt-5 pb-4">
        <div>
          <h2 id="panel-title" className="text-lg font-semibold">
            {stepLabel(name)}
          </h2>
          <p className="text-muted-foreground text-sm">
            <span lang="en">{run.exercise}</span> · {statusLabel(name, status)}
          </p>
        </div>
        <div className="-mr-2 flex items-center gap-2">
          {/* Only where the run is now, because these stop or restart it there. */}
          {run.steps.at(-1)?.name === name && (
            <RunControls key={run.id} run={run} />
          )}
          <Button
            variant="ghost"
            size="icon"
            aria-label="닫기"
            onClick={onClose}
          >
            <X />
          </Button>
        </div>
      </header>
      {/* Another step starts at its top, which the key does by making a new element.
          It is `relative` so that the hidden radio buttons scroll along with their labels. */}
      <div
        key={`${run.id} ${name}`}
        className="relative flex-1 overflow-y-auto"
      >
        <div className="px-6 pb-6">
          {name === PUBLISH && (
            <PublishPanel run={run} onPublished={onPublished} />
          )}
          {name !== PUBLISH && !current && (
            <p className="text-muted-foreground text-sm">
              앞 단계가 끝나면 시작합니다.
            </p>
          )}
          <StopHere run={run} names={names} name={name} />
          {current && (
            <StepResult run={run} execution={current} onDecided={onClose} />
          )}
          {executions.length > 0 && (
            <StepLog runId={run.id} executions={executions} />
          )}
          <TryAlone runId={run.id} name={name} />
        </div>
      </div>
    </aside>
  );
}

/** The way to try this step again and again, without the steps around it. */
function TryAlone({ runId, name }: { runId: string; name: string }) {
  const { data: formats } = useStepFormats();
  const format = formats?.find((format) => format.name === name);
  if (!format) return null;
  return (
    <Button
      variant="outline"
      className="mt-6"
      nativeButton={false}
      render={<Link href={experimentsUrl(format.name, runId)} />}
    >
      <FlaskConical />이 단계만 실험하기
    </Button>
  );
}
