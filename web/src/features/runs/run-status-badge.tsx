import { cn } from "@/lib/utils";

import { RUN_STATUS_LABELS } from "./labels";
import type { RunStatus } from "./queries";

const DOT_COLORS: Record<RunStatus, string> = {
  queued: "bg-neutral-300",
  running: "bg-blue-500 animate-pulse",
  waiting: "bg-amber-500",
  paused: "bg-neutral-500",
  succeeded: "bg-emerald-500",
  failed: "bg-red-500",
  cancelled: "bg-neutral-300",
};

export function RunStatusBadge({ status }: { status: RunStatus }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap">
      <span
        className={cn("size-1.5 rounded-full", DOT_COLORS[status])}
        aria-hidden
      />
      {RUN_STATUS_LABELS[status]}
    </span>
  );
}
