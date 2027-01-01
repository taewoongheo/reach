import { useState } from "react";

import { stepLabel } from "@/features/runs/labels";
import type { StepView } from "@/features/runs/queries";
import { StepDuration } from "@/features/runs/step-duration";
import { Execution } from "@/features/runs/step-log";

/** Every step in the order in which it ran. A step that ran again is there again. */
export function StepList({
  runId,
  steps,
}: {
  runId: string;
  steps: StepView[];
}) {
  return (
    <section aria-labelledby="steps" className="border-t pt-4">
      <h3 id="steps" className="text-sm font-semibold">
        실행 기록
      </h3>
      <ol className="mt-2 divide-y">
        {steps.map((step) => (
          <StepItem key={step.id} runId={runId} step={step} />
        ))}
      </ol>
    </section>
  );
}

function StepItem({ runId, step }: { runId: string; step: StepView }) {
  // What a step gave can be large, so it is read only when someone wants to see it.
  const [isOpen, setIsOpen] = useState(false);
  return (
    <li>
      <details
        open={isOpen}
        onToggle={(event) => setIsOpen(event.currentTarget.open)}
      >
        <summary className="flex cursor-pointer justify-between py-2 text-sm">
          {stepLabel(step.name)}
          <span className="text-muted-foreground text-xs tabular-nums">
            <StepDuration step={step} />
          </span>
        </summary>
        {isOpen && (
          <ol>
            <Execution runId={runId} step={step} />
          </ol>
        )}
      </details>
    </li>
  );
}
