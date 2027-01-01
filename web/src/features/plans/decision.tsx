import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

import { useDecideOnScript, type PlanDecision } from "./queries";

/** Where a person approves the script, or says why it has to change. */
export function Decision({
  planId,
  stepId,
}: {
  planId: string;
  /** The waiting step this script belongs to. */
  stepId: string;
}) {
  const [reason, setReason] = useState("");
  const decide = useDecideOnScript(planId);
  const isExplained = reason.trim() !== "";

  function submit(action: PlanDecision["action"]) {
    decide.mutate({ step_id: stepId, action, reason: reason.trim() || null });
  }

  return (
    <div className="mt-4 space-y-3">
      <div className="space-y-1.5">
        <Label htmlFor="reason">고칠 점이나 이 주제를 버리는 이유</Label>
        <Textarea
          id="reason"
          value={reason}
          onChange={(event) => setReason(event.target.value)}
          placeholder="예: 훅이 너무 길다 / 이미 본 주제다"
          maxLength={2000}
        />
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Button
          disabled={isExplained || decide.isPending}
          onClick={() => submit("approve")}
        >
          승인
        </Button>
        <Button
          variant="outline"
          disabled={!isExplained || decide.isPending}
          onClick={() => submit("revise")}
        >
          이 주제로 다시 쓰기
        </Button>
        <Button
          variant="outline"
          disabled={!isExplained || decide.isPending}
          onClick={() => submit("another")}
        >
          다른 주제로
        </Button>
        {decide.error && (
          <p role="alert" className="text-destructive text-sm">
            {decide.error.message}
          </p>
        )}
      </div>
    </div>
  );
}
