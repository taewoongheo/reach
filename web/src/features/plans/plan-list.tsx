import Link from "next/link";

import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { Plan } from "./queries";
import { planUrl } from "./url";

export function PlanList({
  plans,
  openId,
}: {
  plans: Plan[];
  openId: string | undefined;
}) {
  return (
    <ol aria-label="기획 목록" className="divide-y">
      {plans.map((plan) => (
        <li key={plan.id}>
          <Link
            href={planUrl(plan.id)}
            aria-current={plan.id === openId ? "page" : undefined}
            className={cn(
              "hover:bg-muted/50 block px-5 py-3",
              plan.id === openId && "bg-muted",
            )}
          >
            <PlanTopic plan={plan} className="text-sm font-medium" />
            <span className="text-muted-foreground mt-1.5 flex items-center gap-2 text-xs">
              <RunStatusBadge status={plan.status} />
              {plan.is_exploration && <span>탐색</span>}
              <time dateTime={plan.created_at} className="ml-auto">
                {formatDateTime(plan.created_at)}
              </time>
            </span>
          </Link>
        </li>
      ))}
    </ol>
  );
}

/** The topic, which is in English, or that there is none yet. */
export function PlanTopic({
  plan,
  className,
}: {
  plan: Plan;
  className?: string;
}) {
  if (plan.topic)
    return (
      <span lang="en" className={cn("block", className)}>
        {plan.topic}
      </span>
    );
  return (
    <span className={cn("text-muted-foreground block", className)}>
      {plan.status === "running" || plan.status === "queued"
        ? "주제를 찾는 중"
        : "주제를 찾지 못함"}
    </span>
  );
}
