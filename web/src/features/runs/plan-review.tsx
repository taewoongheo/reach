"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Schemas } from "@/lib/api-client";
import { cn } from "@/lib/utils";

import { useDecide } from "./queries";

type StuckPoint = Schemas["StuckPoint"];

/** Where a person approves the plan or sends it back. Shown while the run waits for that. */
export function PlanReview({
  runId,
  stepId,
  stuckPoints,
  chosen: current,
}: {
  runId: string;
  /** The waiting step this plan belongs to. */
  stepId: string;
  stuckPoints: StuckPoint[];
  chosen: number;
}) {
  const [chosen, setChosen] = useState(current);
  const [feedback, setFeedback] = useState("");
  const decide = useDecide(runId);

  const wantsChange = chosen !== current || feedback.trim() !== "";

  return (
    <section className="rounded-xl border p-5" aria-labelledby="review-title">
      <h2 id="review-title" className="font-semibold">
        이 기획으로 만들까요?
      </h2>

      <fieldset className="mt-4">
        <legend className="text-sm font-medium">Day 1의 막힘</legend>
        <p className="text-muted-foreground text-xs">
          조사 없이 모델이 제안한 후보입니다. 바꾸면 처음부터 다시 씁니다.
        </p>
        <div className="mt-2 grid gap-2 lg:grid-cols-3">
          {stuckPoints.map((point, index) => (
            <label
              key={point.title}
              className={cn(
                "cursor-pointer rounded-lg border p-3 text-sm",
                chosen === index && "border-foreground ring-foreground ring-1",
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

      <div className="mt-4">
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

      <div className="mt-4 flex items-center gap-2">
        <Button
          disabled={wantsChange || decide.isPending}
          onClick={() =>
            decide.mutate({ step_id: stepId, approved: true, chosen: current })
          }
        >
          승인하고 영상 만들기
        </Button>
        <Button
          variant="outline"
          disabled={!wantsChange || decide.isPending}
          onClick={() =>
            decide.mutate({
              step_id: stepId,
              approved: false,
              chosen,
              feedback: feedback.trim() || null,
            })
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
    </section>
  );
}
