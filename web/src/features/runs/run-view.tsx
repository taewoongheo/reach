"use client";

import { useParams } from "next/navigation";
import { useState } from "react";

import { PageHeader } from "@/components/page-header";
import { VideoResult } from "@/features/video/video-result";

import { videoTitle } from "./labels";
import { PipelineGraph } from "./pipeline-graph";
import { PlanReview } from "./plan-review";
import { PlanTable } from "./plan-table";
import { isWorking, useRun, type RunDetail } from "./queries";
import { RunControls } from "./run-controls";
import { RunStatusBadge } from "./run-status-badge";
import { StepPanel } from "./step-panel";

export function RunView() {
  const { id } = useParams<{ id: string }>();
  const { data: run, error } = useRun(id);
  const [openStep, setOpenStep] = useState<string | null>(null);

  if (error) return <p role="alert">불러오지 못했습니다: {error.message}</p>;
  if (!run)
    return <p className="text-muted-foreground text-sm">불러오는 중…</p>;

  const lastStep = run.steps.at(-1);
  return (
    <>
      <PageHeader title={videoTitle(run.exercise)}>
        <RunStatusBadge status={run.status} />
        <RunControls run={run} />
      </PageHeader>
      <div className="space-y-6">
        <PipelineGraph steps={run.steps} onOpen={setOpenStep} />
        {run.error && <ErrorMessage message={run.error} />}
        {run.status === "waiting" && lastStep && run.chosen !== null && (
          // A new plan resets the form, which the key does by making a new one.
          <PlanReview
            key={lastStep.id}
            runId={run.id}
            stepId={lastStep.id}
            stuckPoints={run.stuck_points}
            chosen={run.chosen}
          />
        )}
        {run.video_id && (
          <VideoResult
            videoId={run.video_id}
            runIsWorking={isWorking(run.status)}
          />
        )}
        {run.plan && (
          <PlanSection plan={run.plan} violations={run.violations} />
        )}
      </div>
      <StepPanel run={run} name={openStep} onClose={() => setOpenStep(null)} />
    </>
  );
}

function PlanSection({
  plan,
  violations,
}: {
  plan: NonNullable<RunDetail["plan"]>;
  violations: RunDetail["violations"];
}) {
  // Problems with a scene are shown in its row. These belong to the plan as a whole.
  const general = violations.filter(({ slot }) => slot === null);
  return (
    <section aria-labelledby="plan-title">
      <h2 id="plan-title" className="font-semibold">
        기획안
      </h2>
      <p className="text-muted-foreground mt-1 mb-3 text-xs">
        칠할 근육: {plan.muscles.join(", ")}
      </p>
      {general.map(({ message }) => (
        <ErrorMessage key={message} message={message} />
      ))}
      <PlanTable plan={plan} violations={violations} />
    </section>
  );
}

function ErrorMessage({ message }: { message: string }) {
  return (
    <p
      role="alert"
      className="mb-3 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm whitespace-pre-wrap text-red-800"
    >
      {message}
    </p>
  );
}
