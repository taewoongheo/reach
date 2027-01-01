import Link from "next/link";

import { Button } from "@/components/ui/button";
import { stepLabel } from "@/features/runs/labels";
import { Cancel, Retry } from "@/features/runs/run-controls";
import { RunStatusBadge } from "@/features/runs/run-status-badge";

import { Decision } from "./decision";
import { EvidenceList } from "./evidence-list";
import { MaterialList } from "./material-list";
import { PlanTopic } from "./plan-list";
import type { PlanDetail } from "./queries";
import { Script } from "./script";
import { StepList } from "./step-list";
import { TopicList } from "./topic-list";

export function PlanView({ plan }: { plan: PlanDetail }) {
  const waitingStep = plan.steps.findLast(({ status }) => status === "waiting");
  const runningStep = plan.steps.findLast(({ status }) => status === "running");
  return (
    <article className="mx-auto max-w-3xl space-y-10 px-8 py-7">
      <header className="space-y-3">
        <h2>
          <PlanTopic plan={plan} className="text-xl font-semibold" />
        </h2>
        <div className="text-muted-foreground flex flex-wrap items-center gap-3 text-sm">
          <RunStatusBadge status={plan.status} />
          {plan.is_exploration !== null && (
            <span>{plan.is_exploration ? "탐색 회차" : "평소 회차"}</span>
          )}
          {plan.status === "running" && runningStep && (
            <span>{stepLabel(runningStep.name)}</span>
          )}
          {plan.script.length > 0 && plan.labels.hook && (
            <span>훅 유형: {plan.labels.hook}</span>
          )}
          <span className="ml-auto flex items-center gap-2">
            <Controls plan={plan} />
          </span>
        </div>
        {plan.error && (
          <p role="alert" className="text-destructive text-sm">
            {plan.error}
          </p>
        )}
      </header>

      {plan.script.length > 0 && plan.format && (
        <section aria-label="대본">
          <Script
            lines={plan.script}
            format={plan.format}
            evidence={plan.evidence}
          />
          {waitingStep && (
            // A new script waits in a new step, and begins with an empty form.
            <Decision
              key={waitingStep.id}
              planId={plan.id}
              stepId={waitingStep.id}
            />
          )}
        </section>
      )}

      <div className="space-y-4">
        {plan.judged.length > 0 && (
          <TopicList judged={plan.judged} tried={plan.tried} />
        )}
        {plan.evidence.length > 0 && plan.format && (
          <EvidenceList
            format={plan.format}
            queries={plan.queries}
            evidence={plan.evidence}
          />
        )}
        {plan.materials.length > 0 && (
          <MaterialList materials={plan.materials} />
        )}
        <StepList runId={plan.id} steps={plan.steps} />
      </div>
    </article>
  );
}

function Controls({ plan }: { plan: PlanDetail }) {
  if (plan.content_id)
    return (
      <Button
        size="sm"
        variant="outline"
        nativeButton={false}
        render={<Link href="/calendar" />}
      >
        캘린더에서 날짜 정하기
      </Button>
    );
  if (plan.status === "failed" || plan.status === "cancelled")
    return <Retry runId={plan.id} label="멈춘 단계부터 다시" />;
  return plan.status === "succeeded" ? null : <Cancel runId={plan.id} />;
}
