import Link from "next/link";

import { Button } from "@/components/ui/button";
import {
  FORM_LABELS,
  SLOT_LABELS,
  STEP_STATUS_LABELS,
} from "@/features/runs/labels";
import { PlanReview } from "@/features/runs/plan-review";
import {
  isWorking,
  type RunDetail,
  type StepView,
} from "@/features/runs/queries";
import { SceneList } from "@/features/runs/scene-list";
import { SceneThumbnail } from "@/features/runs/scene-thumbnail";
import { listScenes } from "@/features/runs/scenes";
import { VideoResult } from "@/features/video/video-result";
import { API_URL } from "@/lib/api-client";
import { cn } from "@/lib/utils";

type ResultProps = {
  run: RunDetail;
  execution: StepView;
  /** Called when a person has decided, and the work goes on somewhere else. */
  onDecided: () => void;
};

/** What a step made, in a form a person can read or use. */
export function StepResult(props: ResultProps) {
  const Result = RESULTS[props.execution.name];
  return Result ? <Result {...props} /> : null;
}

const RESULTS: Record<string, (props: ResultProps) => React.ReactNode> = {
  suggest_stuck_points: StuckPoints,
  write_plan: WrittenPlan,
  check_rules: RuleCheck,
  approve_plan: Approval,
  make_voice: Voice,
  write_shots: Shots,
  make_assets: Scenes,
  assemble_video: Assembly,
  render_video: Render,
};

function StuckPoints({ run }: ResultProps) {
  return (
    <ul className="space-y-2.5">
      {run.stuck_points.map((point, index) => (
        <li
          key={point.title}
          className={cn(
            "rounded-2xl p-4 text-sm",
            index === run.chosen ? "bg-fibre-wash" : "bg-muted/60",
          )}
        >
          <p className="flex items-baseline justify-between gap-3 font-semibold">
            {point.title}
            {index === run.chosen && (
              <span className="text-fibre-ink shrink-0 text-xs">
                대본에 쓴 후보
              </span>
            )}
          </p>
          <p lang="en" className="mt-1">
            “{point.beginner_words}”
          </p>
          <p className="text-foreground/65 mt-1.5 text-xs">
            {point.why_it_resonates}
          </p>
          <p lang="en" className="mt-1.5 text-xs">
            {point.cue}
          </p>
        </li>
      ))}
    </ul>
  );
}

function WrittenPlan({ run, execution }: ResultProps) {
  // While it is written again, the plan that is here is the old one.
  if (!run.plan || execution.status !== "succeeded") return null;
  return <SceneList plan={run.plan} violations={run.violations} />;
}

function RuleCheck({ run, execution }: ResultProps) {
  if (execution.status !== "succeeded") return null;
  if (run.violations.length === 0)
    return <p className="text-sm">어긴 규칙이 없습니다.</p>;
  return (
    <ul className="space-y-2">
      {run.violations.map(({ slot, message }) => (
        <li key={`${slot} ${message}`} className="text-sm">
          {slot && <span className="font-semibold">{SLOT_LABELS[slot]} </span>}
          {message}
        </li>
      ))}
    </ul>
  );
}

function Approval({ run, execution, onDecided }: ResultProps) {
  if (!run.plan) return null;
  return (
    <>
      <SceneList plan={run.plan} violations={run.violations} />
      {execution.status === "waiting" && run.chosen !== null && (
        // A new plan resets the form, which the key does by making a new one.
        <PlanReview
          key={execution.id}
          runId={run.id}
          stepId={execution.id}
          stuckPoints={run.stuck_points}
          chosen={run.chosen}
          onDecided={onDecided}
        />
      )}
    </>
  );
}

function Voice({ run }: ResultProps) {
  if (!run.narration) return null;
  const { asset_id: assetId, lines } = run.narration;
  return (
    <>
      {assetId ? (
        <audio
          controls
          src={`${API_URL}/assets/${assetId}/file`}
          className="w-full"
        />
      ) : (
        <MissingKey name="GEMINI_API_KEY">
          음성이 없어서, 대사 길이로 장면 시간을 어림잡았습니다.
        </MissingKey>
      )}
      <ol className="mt-4 divide-y border-y">
        {lines.map(({ text, word_starts }) => (
          <li
            key={word_starts[0]}
            className="grid grid-cols-[3rem_1fr] gap-3 py-2 text-sm"
          >
            <span className="text-muted-foreground text-xs leading-5 tabular-nums">
              {word_starts[0].toFixed(1)}초
            </span>
            <span lang="en">{text}</span>
          </li>
        ))}
      </ol>
    </>
  );
}

function Shots({ run }: ResultProps) {
  return (
    <ol className="divide-y border-y">
      {listScenes(run).map(({ slot }) => {
        const shot = run.shots[slot];
        if (!shot) return null;
        return (
          <li key={slot} className="py-3">
            <p className="flex justify-between text-xs">
              <span className="font-semibold">{SLOT_LABELS[slot]}</span>
              <span className="text-muted-foreground">
                {FORM_LABELS[shot.form]} · {shot.ratio}
              </span>
            </p>
            <p lang="en" className="mt-1.5 text-xs leading-relaxed">
              {shot.prompt}
            </p>
          </li>
        );
      })}
    </ol>
  );
}

function Scenes({ run, execution }: ResultProps) {
  const scenes = listScenes(run);
  const cost = scenes.reduce((sum, { costUsd }) => sum + costUsd, 0);
  return (
    <>
      {run.scenes.length === 0 && execution.status === "succeeded" && (
        <MissingKey name="MUSE_API_KEY">
          새 그림을 만들지 않고, 장면마다 도형을 대신 넣었습니다.
        </MissingKey>
      )}
      {cost > 0 && (
        <p className="text-sm">
          지금까지 <span className="font-semibold">${cost.toFixed(2)}</span>{" "}
          들었습니다.
        </p>
      )}
      <ol className="mt-4 grid grid-cols-3 gap-x-3 gap-y-5">
        {scenes.map(({ slot, status, error, assetId }) => (
          <li key={slot} className="text-xs">
            <a
              href={assetId && `${API_URL}/assets/${assetId}/file`}
              target="_blank"
              rel="noreferrer"
              aria-label={`${SLOT_LABELS[slot]} 크게 보기`}
              className={cn(
                "relative block aspect-square overflow-hidden rounded-xl",
                assetId ? "bg-room" : "bg-muted",
                status === "running" && "writing-line bg-fibre/45",
              )}
            >
              {assetId && <SceneThumbnail assetId={assetId} />}
            </a>
            <p className="mt-1.5 flex justify-between gap-2">
              <span className="font-semibold">{SLOT_LABELS[slot]}</span>
              <span className="text-muted-foreground">
                {status ? STEP_STATUS_LABELS[status] : assetId && "공통 장면"}
              </span>
            </p>
            {error && <p className="mt-1 break-words text-red-700">{error}</p>}
          </li>
        ))}
      </ol>
    </>
  );
}

function MissingKey({
  name,
  children,
}: {
  name: string;
  children: React.ReactNode;
}) {
  return (
    <p className="bg-fibre-wash rounded-2xl p-4 text-sm">
      {children} <code className="font-mono text-xs">.env</code>에{" "}
      <code className="font-mono text-xs">{name}</code>를 넣고 새로 만들면
      진짜가 들어갑니다.
    </p>
  );
}

function Assembly({ run }: ResultProps) {
  if (!run.video_id) return null;
  return (
    <>
      <p className="mb-4 text-sm">
        음성에 맞춰 장면과 자막을 배치했습니다. 편집기에서 고칠 수 있습니다.
      </p>
      <Button
        nativeButton={false}
        render={<Link href={`/videos/${run.video_id}`} />}
      >
        편집하기
      </Button>
    </>
  );
}

function Render({ run }: ResultProps) {
  if (!run.video_id) return null;
  return (
    <VideoResult videoId={run.video_id} runIsWorking={isWorking(run.status)} />
  );
}
