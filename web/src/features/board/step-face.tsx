import {
  AudioLines,
  Boxes,
  Check,
  Circle,
  Clapperboard,
  ListChecks,
  PenLine,
  Square,
  X,
  type LucideIcon,
} from "lucide-react";

import { SLOT_LABELS } from "@/features/runs/labels";
import type { RunDetail, StepStatus } from "@/features/runs/queries";
import { SceneThumbnail } from "@/features/runs/scene-thumbnail";
import { listScenes } from "@/features/runs/scenes";
import { isRendering, renderFileUrl } from "@/features/video/queries";
import { cn } from "@/lib/utils";

import type { Face } from "./layout";

type FaceProps = {
  name: string;
  run: RunDetail;
  /** Undefined for a step the work has not reached. */
  status: StepStatus | undefined;
};

/** What a step looks like on the canvas. It shows the result itself wherever there is one. */
export function StepFace({ face, ...props }: FaceProps & { face: Face }) {
  const Shown = FACES[face];
  return <Shown {...props} />;
}

const FACES: Record<Face, (props: FaceProps) => React.ReactNode> = {
  options: Options,
  script: Script,
  bead: Bead,
  gate: Gate,
  contact: ContactSheet,
  screen: Screen,
};

const PAPER = "bg-background shadow-board";
const GHOST = "bg-background/45";

/** The three candidates as a fanned hand of cards, with the chosen one on top. */
function Options({ run, status }: FaceProps) {
  const point = run.chosen === null ? undefined : run.stuck_points[run.chosen];
  if (status !== "succeeded" || !point)
    return (
      <div
        className={cn("size-full rounded-3xl", status ? PAPER : GHOST, "p-5")}
      >
        {status === "running" && <Writing lines={3} />}
        <Stopped status={status} />
      </div>
    );
  return (
    <>
      <div className="shadow-board bg-paper-back absolute inset-0 -translate-x-3 -rotate-9 rounded-3xl" />
      <div className="shadow-board bg-paper-back absolute inset-0 translate-x-3 rotate-7 rounded-3xl" />
      <div
        className={cn(
          "relative flex size-full flex-col justify-center rounded-3xl p-5 break-keep",
          PAPER,
        )}
      >
        <p className="line-clamp-3 text-[17px] leading-snug font-semibold text-balance group-data-far/board:text-2xl group-data-far/board:leading-tight">
          {point.title}
        </p>
        <p
          lang="en"
          className="text-muted-foreground mt-2 line-clamp-2 text-[13px] leading-snug group-data-far/board:hidden"
        >
          “{point.beginner_words}”
        </p>
      </div>
    </>
  );
}

/** The script itself, small but readable when zoomed in. */
function Script({ run, status }: FaceProps) {
  if (status !== "succeeded" || !run.plan)
    return (
      <div className={cn("size-full rounded-3xl p-6", status ? PAPER : GHOST)}>
        {status === "running" && <Writing lines={9} />}
        <Stopped status={status} />
      </div>
    );
  const broken = new Set(run.violations.map(({ slot }) => slot));
  return (
    <div
      className={cn(
        "flex size-full flex-col justify-between rounded-3xl px-5 py-4.5",
        PAPER,
      )}
    >
      {run.plan.scenes.map(({ slot, line }) => {
        // "Day 1-2" follows "Day 1-1", so only the first of a day carries its name.
        const [day, part] = SLOT_LABELS[slot].split("-");
        return (
          <p key={slot} className="flex gap-3 text-[12px] leading-tight">
            <span className="text-fibre-ink w-10 shrink-0 font-semibold whitespace-nowrap">
              {part === "2" ? "" : day}
            </span>
            <span
              lang="en"
              className={cn("truncate", broken.has(slot) && "text-red-700")}
            >
              {line}
            </span>
          </p>
        );
      })}
    </div>
  );
}

/** What is in the place of a result that never came. */
function Stopped({
  status,
  small,
}: {
  status: StepStatus | undefined;
  small?: boolean;
}) {
  if (status !== "failed" && status !== "cancelled") return null;
  const Icon = status === "failed" ? X : Square;
  return (
    <Icon
      className={cn(
        "absolute inset-0 m-auto",
        small ? "size-5" : "size-9",
        status === "failed" ? "text-red-600" : "text-muted-foreground",
      )}
      strokeWidth={1.75}
    />
  );
}

/** Lines that are being written. */
function Writing({ lines }: { lines: number }) {
  return (
    <div className="flex h-full flex-col justify-around">
      {Array.from({ length: lines }, (_, index) => (
        <span
          key={index}
          className="writing-line bg-fibre/70 h-2 rounded-full"
          style={{
            width: `${92 - ((index * 37) % 45)}%`,
            animationDelay: `${index * 180}ms`,
          }}
        />
      ))}
    </div>
  );
}

const BEAD_ICONS: Record<string, LucideIcon> = {
  check_rules: ListChecks,
  make_voice: AudioLines,
  write_shots: PenLine,
  assemble_video: Boxes,
};

/** A step that only does its work and has nothing to look at. */
function Bead({ name, status }: FaceProps) {
  const Icon =
    status === "failed"
      ? X
      : status === "cancelled"
        ? Square
        : (BEAD_ICONS[name] ?? Circle);
  return (
    <div
      className={cn(
        "grid size-full place-items-center rounded-full",
        !status && "bg-background/45 text-muted-foreground/70",
        status === "running" && "bg-background shadow-board",
        status === "succeeded" && "bg-fibre shadow-board",
        status === "failed" && "shadow-board bg-red-600 text-white",
        status === "cancelled" && "bg-background text-muted-foreground",
      )}
    >
      {status === "running" && <Spinning />}
      <Icon className="size-6.5" strokeWidth={1.75} />
    </div>
  );
}

/** Three fibres winding around a bead at work. */
function Spinning() {
  return (
    <svg
      viewBox="0 0 68 68"
      fill="none"
      strokeLinecap="round"
      className="absolute inset-0 animate-spin [animation-duration:1.6s] motion-reduce:animate-none"
      aria-hidden
    >
      {[31, 27.5, 24].map((radius, index) => (
        <circle
          key={radius}
          cx={34}
          cy={34}
          r={radius}
          pathLength={1}
          strokeDasharray="0.34 0.66"
          strokeDashoffset={index * -0.12}
          strokeWidth={2 - index * 0.3}
          className="stroke-fibre"
        />
      ))}
    </svg>
  );
}

const GATE_TEXTS: Record<
  string,
  { ahead: string; waiting: string; done: string }
> = {
  approve_plan: { ahead: "승인", waiting: "기획 확인하기", done: "승인함" },
  publish: { ahead: "게시", waiting: "게시하기", done: "게시함" },
};

/** Where a person has something to do. Only while it waits for them it is dark. */
function Gate({ name, status }: FaceProps) {
  const waiting = status === "waiting";
  const { ahead, done, ...texts } = GATE_TEXTS[name];
  return (
    <div
      className={cn(
        "flex size-full items-center justify-center gap-2 rounded-full text-[17px] font-semibold group-data-far/board:text-[22px]",
        !status && "bg-background/45 text-muted-foreground/70",
        waiting && "gate-waiting bg-foreground text-background shadow-board",
        status && !waiting && PAPER,
      )}
    >
      {status === "succeeded" && (
        <Check className="text-fibre-deep size-5" strokeWidth={2.5} />
      )}
      {waiting ? texts.waiting : status === "succeeded" ? done : ahead}
    </div>
  );
}

/** All scenes on one sheet, as a photographer looks at a roll. Each one appears when it is made. */
function ContactSheet({ run, status }: FaceProps) {
  return (
    <div
      className={cn(
        "grid size-full grid-cols-4 grid-rows-3 gap-1.5 rounded-3xl p-3.5",
        status ? PAPER : GHOST,
      )}
    >
      {listScenes(run).map(({ slot, status: made, assetId }) => (
        <div
          key={slot}
          className={cn(
            "relative overflow-hidden rounded-lg",
            assetId ? "bg-room" : "bg-foreground/5",
            made === "running" && "writing-line bg-fibre/45",
          )}
        >
          {assetId && <SceneThumbnail assetId={assetId} />}
          {(made === "failed" || made === "cancelled") && (
            <Stopped status={made} small />
          )}
        </div>
      ))}
    </div>
  );
}

/** The video in the shape of the phone it is made for. It fills up while the mp4 is made. */
function Screen({ run, status }: FaceProps) {
  const { newest_render: newest, finished_render_id: finishedId } = run;
  const making = isRendering(newest) || status === "running";
  const stopped = status === "failed" || status === "cancelled";
  const percent = Math.round((newest?.progress ?? 0) * 100);
  return (
    <div
      className={cn(
        "relative size-full overflow-hidden rounded-[28px]",
        finishedId || making || stopped ? PAPER : GHOST,
      )}
    >
      {finishedId && (
        <video
          key={finishedId}
          // A moment later than the start, where the first picture is still fading in.
          src={`${renderFileUrl(finishedId)}#t=1`}
          muted
          loop
          playsInline
          preload="metadata"
          tabIndex={-1}
          className="size-full object-cover"
          onPointerEnter={(event) => void event.currentTarget.play()}
          onPointerLeave={(event) => event.currentTarget.pause()}
        />
      )}
      {making && (
        <>
          <div
            className="bg-fibre absolute inset-x-0 bottom-0 h-full origin-bottom transition-transform duration-700 ease-out"
            style={{ transform: `scaleY(${percent / 100})` }}
          />
          <p className="font-display absolute inset-0 grid place-items-center text-4xl font-semibold tabular-nums">
            {percent}%
          </p>
        </>
      )}
      {!finishedId && <Stopped status={status} />}
      {!finishedId && !making && !stopped && (
        <Clapperboard
          className="text-muted-foreground/60 absolute inset-0 m-auto size-8"
          strokeWidth={1.5}
        />
      )}
    </div>
  );
}
