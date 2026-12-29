import type { ReactNode } from "react";

import type { RunDetail } from "@/features/runs/queries";
import { RunControls } from "@/features/runs/run-controls";
import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { formatDateTime } from "@/lib/format";
import { cn } from "@/lib/utils";

import { TITLE_WIDTH } from "./layout";

export function ContentTitle({ run }: { run: RunDetail }) {
  const { exercise } = run;
  return (
    <Title
      exercise={
        <span
          className={cn(
            "block font-bold tracking-[-0.035em] text-balance break-words",
            exercise.length <= 14
              ? "text-[64px] leading-[0.92]"
              : "text-[40px] leading-none",
          )}
        >
          {exercise}
        </span>
      }
    >
      <span className="group-data-far/board:[zoom:1.8]">
        <RunStatusBadge status={run.status} />
      </span>
      <time
        dateTime={run.created_at}
        className="text-muted-foreground text-xs whitespace-nowrap group-data-far/board:hidden"
      >
        {formatDateTime(run.created_at)}
      </time>
      <span className="flex items-center gap-2 group-data-far/board:hidden">
        <RunControls run={run} />
      </span>
    </Title>
  );
}

/** The question every video of the series asks, with the exercise as its headline. */
export function Title({
  exercise,
  children,
}: {
  exercise: ReactNode;
  /** What stands below the question. */
  children: ReactNode;
}) {
  return (
    <header
      style={{ width: TITLE_WIDTH - 40 }}
      className="pointer-events-auto absolute inset-y-0 left-0 flex flex-col justify-center"
    >
      <h2 lang="en" className="font-display">
        <span className="text-muted-foreground block text-lg group-data-far/board:text-2xl">
          What happens after 10
        </span>
        {exercise}
        <span className="text-muted-foreground mt-1 block text-lg group-data-far/board:text-2xl">
          days?
        </span>
      </h2>
      <div className="mt-4 flex min-h-7 flex-wrap items-center gap-x-3 gap-y-2">
        {children}
      </div>
    </header>
  );
}
