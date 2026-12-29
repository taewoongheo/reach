"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Schemas } from "@/lib/api-client";
import { cn } from "@/lib/utils";

import { stepLabel } from "./labels";
import { useDecide, usePipelineGraph, type StepName } from "./queries";

type StuckPoint = Schemas["StuckPoint"];

/** Where a person approves the plan or sends it back. Shown while the run waits for that. */
export function PlanReview({
  runId,
  stepId,
  stuckPoints,
  chosen: current,
  stopAfter,
  onDecided,
}: {
  runId: string;
  /** The waiting step this plan belongs to. */
  stepId: string;
  stuckPoints: StuckPoint[];
  chosen: number;
  stopAfter: StepName | null;
  onDecided?: () => void;
}) {
  const [chosen, setChosen] = useState(current);
  const [feedback, setFeedback] = useState("");
  const decide = useDecide(runId);

  const steps = usePipelineGraph().data?.steps ?? [];
  const stopsLater =
    stopAfter && steps.indexOf(stopAfter) > steps.indexOf("approve_plan");

  const wantsChange = chosen !== current || feedback.trim() !== "";

  return (
    <>
      <fieldset className="mt-6">
        <legend className="text-sm font-semibold">Day 1의 막힘</legend>
        <p className="text-muted-foreground text-xs">
          조사 없이 모델이 제안한 후보입니다. 바꾸면 처음부터 다시 씁니다.
        </p>
        <div className="mt-2 space-y-2">
          {stuckPoints.map((point, index) => (
            <label
              key={point.title}
              className={cn(
                "has-focus-visible:ring-ring/60 block cursor-pointer rounded-xl border p-3 text-sm has-focus-visible:ring-3",
                chosen === index && "border-foreground bg-muted/60",
              )}
            >
              <input
                type="radio"
                name="stuck-point"
                className="sr-only"
                checked={chosen === index}
                onChange={() => setChosen(index)}
              />
              <span className="font-medium">{point.title}</span>
              <span lang="en" className="mt-1 block text-xs">
                “{point.beginner_words}”
              </span>
              <span className="text-muted-foreground mt-1 block text-xs">
                {point.why_it_resonates}
              </span>
            </label>
          ))}
        </div>
      </fieldset>

      <div className="mt-5">
        <Label htmlFor="feedback">고칠 점</Label>
        <Textarea
          id="feedback"
          className="mt-1.5"
          value={feedback}
          onChange={(event) => setFeedback(event.target.value)}
          placeholder="예: Day 6 비유를 문 말고 다른 것으로"
          maxLength={2000}
        />
      </div>

      {/* In reach however long the plan is. */}
      <div className="bg-background sticky bottom-0 -mx-6 mt-4 flex flex-wrap items-center gap-2 border-t px-6 py-3">
        <Button
          disabled={wantsChange || decide.isPending}
          onClick={() =>
            decide.mutate(
              { step_id: stepId, approved: true, chosen: current },
              { onSuccess: onDecided },
            )
          }
        >
          {stopAfter === "approve_plan"
            ? "승인하고 멈추기"
            : stopsLater
              ? `승인하고 ${stepLabel(stopAfter)}까지`
              : "승인하고 영상 만들기"}
        </Button>
        <Button
          variant="outline"
          disabled={!wantsChange || decide.isPending}
          onClick={() =>
            decide.mutate(
              {
                step_id: stepId,
                approved: false,
                chosen,
                feedback: feedback.trim() || null,
              },
              { onSuccess: onDecided },
            )
          }
        >
          다시 기획
        </Button>
        {decide.error && (
          <p role="alert" className="text-destructive text-sm">
            {decide.error.message}
          </p>
        )}
      </div>
    </>
  );
}
