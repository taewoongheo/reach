import { useReactFlow, useStore } from "@xyflow/react";
import { ArrowRight, Maximize, Minus, Plus, X } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { isWorking, type RunDetail } from "@/features/runs/queries";

import { select, useSelection } from "./selection";

/* What floats above the canvas and stays in its place when the canvas moves. */

/** Says where a row went that has just left the canvas. */
export function PublishedNotice({
  exercise,
  onClose,
}: {
  exercise: string;
  onClose: () => void;
}) {
  return (
    <div
      role="status"
      className="bg-background shadow-board animate-in fade-in slide-in-from-bottom-2 absolute bottom-20 left-1/2 flex -translate-x-1/2 items-center gap-1 rounded-full py-1.5 pr-1.5 pl-5 text-sm whitespace-nowrap motion-reduce:animate-none"
    >
      <span>
        <b lang="en" className="font-semibold">
          {exercise}
        </b>{" "}
        편을 게시함으로 옮겼습니다.
      </span>
      <Button
        variant="ghost"
        className="rounded-full"
        nativeButton={false}
        render={<Link href="/calendar" />}
      >
        캘린더에서 보기
      </Button>
      <Button
        variant="ghost"
        size="icon"
        className="rounded-full"
        aria-label="알림 닫기"
        onClick={onClose}
      >
        <X />
      </Button>
    </div>
  );
}

/** How much is going on, and a way to the next plan that waits for a person. */
export function Waiting({ runs }: { runs: RunDetail[] }) {
  const { runId } = useSelection();
  const working = runs.filter(({ status }) => isWorking(status)).length;
  const waiting = runs.filter(({ status }) => status === "waiting");
  // From one that is open, go on to the one after it.
  const open = waiting.findIndex(({ id }) => id === runId);
  const next = waiting[(open + 1) % waiting.length];
  if (!working && !next) return null;
  return (
    <div className="absolute top-5 left-5 flex items-center gap-3 text-sm">
      {next && (
        <Button
          size="lg"
          className="shadow-board rounded-full px-4"
          onClick={() => select(next.id, next.steps.at(-1)?.name)}
        >
          승인할 기획 {waiting.length}개
          <ArrowRight />
        </Button>
      )}
      {working > 0 && (
        <p
          role="status"
          className="bg-background shadow-board rounded-full px-4 py-2 font-medium"
        >
          {working}개 만드는 중
        </p>
      )}
    </div>
  );
}

export function ZoomControls({ onShowAll }: { onShowAll: () => void }) {
  const flow = useReactFlow();
  const percent = useStore(({ transform }) => Math.round(transform[2] * 100));
  return (
    <div className="bg-background shadow-board absolute bottom-5 left-5 flex items-center rounded-full p-1">
      <Button
        variant="ghost"
        size="icon"
        className="rounded-full"
        aria-label="축소"
        onClick={() => flow.zoomOut({ duration: 200 })}
      >
        <Minus />
      </Button>
      <span className="w-11 text-center text-xs font-medium tabular-nums">
        {percent}%
      </span>
      <Button
        variant="ghost"
        size="icon"
        className="rounded-full"
        aria-label="확대"
        onClick={() => flow.zoomIn({ duration: 200 })}
      >
        <Plus />
      </Button>
      <Button
        variant="ghost"
        size="icon"
        className="rounded-full"
        aria-label="전체 보기"
        title="전체 보기"
        onClick={onShowAll}
      >
        <Maximize />
      </Button>
    </div>
  );
}
