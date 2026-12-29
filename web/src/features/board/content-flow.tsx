import type { Node, NodeProps } from "@xyflow/react";
import { CirclePause, RotateCcw } from "lucide-react";
import { memo } from "react";

import { stepLabel } from "@/features/runs/labels";
import type { RunDetail, StepStatus, StepView } from "@/features/runs/queries";
import { StepDuration } from "@/features/runs/step-duration";
import { cn } from "@/lib/utils";

import { Fibres } from "./fibres";
import {
  cornerRadius,
  currentExecution,
  findReturns,
  PUBLISH,
  publishStatus,
  statusLabel,
  type Place,
} from "./layout";
import { select } from "./selection";
import { StepFace } from "./step-face";
import { ContentTitle } from "./title";

export type ContentNode = Node<
  { run: RunDetail; places: Place[]; openStep: string | null },
  "content"
>;

/** One content on the canvas: its title, and the steps it goes through on the way to a video. */
export const ContentFlow = memo(function ContentFlow({
  data: { run, places, openStep },
}: NodeProps<ContentNode>) {
  const names = places.map(({ name }) => name);
  const executions = names.map((name) => currentExecution(run, names, name));
  const statuses = names.map((name, index) =>
    name === PUBLISH ? publishStatus(run) : executions[index]?.status,
  );
  const returns = findReturns(run, names);
  return (
    <section aria-label={run.exercise} className="absolute inset-0">
      <Fibres places={places} statuses={statuses} returns={returns} />
      <ContentTitle run={run} />
      {places.map((place, index) => (
        <Step
          key={place.name}
          run={run}
          place={place}
          status={statuses[index]}
          execution={executions[index]}
          timesBack={returns
            .filter(({ from }) => from === place.name)
            .reduce((sum, { times }) => sum + times, 0)}
          open={openStep === place.name}
        />
      ))}
    </section>
  );
});

function Step({
  run,
  place: { name, face, ...rect },
  status,
  execution,
  timesBack,
  open,
}: {
  run: RunDetail;
  place: Place;
  /** Undefined for a step the work has not reached. */
  status: StepStatus | undefined;
  execution: StepView | undefined;
  /** How often the run went back from here to an earlier step. */
  timesBack: number;
  open: boolean;
}) {
  const stopped = status === "failed" || status === "cancelled";
  return (
    <button
      type="button"
      aria-label={`${run.exercise}, ${stepLabel(name)}, ${statusLabel(name, status)}${run.stop_after === name ? ", 여기까지만 실행" : ""}`}
      aria-expanded={open}
      onClick={() => select(run.id, name)}
      style={{
        left: rect.x,
        top: rect.y,
        width: rect.width,
        height: rect.height,
        borderRadius: cornerRadius(face),
      }}
      className={cn(
        "group/step pointer-events-auto absolute cursor-pointer text-left outline-none",
        "focus-visible:ring-ring/60 focus-visible:ring-4",
        open && "ring-foreground ring-offset-board ring-2 ring-offset-6",
        // The fanned cards stick out.
        open && face === "options" && "ring-offset-18",
      )}
    >
      {/* The button stays still, so the pointer can't lose it when the face moves. */}
      <span className="ease-out-expo absolute inset-0 block transition-transform duration-300 group-hover/step:-translate-y-1 motion-reduce:transition-none">
        <StepFace face={face} name={name} run={run} status={status} />
      </span>
      <span className="absolute bottom-full left-1/2 mb-3 flex -translate-x-1/2 gap-1.5 text-xs font-semibold whitespace-nowrap *:flex *:items-center *:gap-1 *:rounded-full *:px-2 *:py-1">
        {timesBack > 0 && (
          <span
            title={`앞 단계로 ${timesBack}번 되돌아갔습니다`}
            className="bg-background text-fibre-ink shadow-board tabular-nums"
          >
            <RotateCcw className="size-3" strokeWidth={2.5} aria-hidden />
            {timesBack}
          </span>
        )}
        {run.stop_after === name && (
          <span className="bg-foreground text-background group-data-far/board:text-xl">
            <CirclePause
              className="size-3.5 group-data-far/board:size-5"
              aria-hidden
            />
            여기까지
          </span>
        )}
      </span>
      <span
        className={cn(
          "absolute top-full left-1/2 mt-4 -translate-x-1/2 text-center text-sm whitespace-nowrap group-data-far/board:text-2xl",
          !status && "text-muted-foreground",
        )}
      >
        <span className="font-semibold">{stepLabel(name)}</span>
        <span
          className={cn(
            "text-muted-foreground block text-xs tabular-nums",
            // From far away, only what is going on or went wrong.
            status === "running" || stopped
              ? "group-data-far/board:text-xl"
              : "group-data-far/board:hidden",
            status === "failed" && "font-semibold text-red-700",
          )}
        >
          {stopped
            ? statusLabel(name, status)
            : execution && <StepDuration step={execution} />}
        </span>
      </span>
    </button>
  );
}
