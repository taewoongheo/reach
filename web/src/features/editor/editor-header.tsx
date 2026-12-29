import { useMutation } from "@tanstack/react-query";
import { ArrowLeft, Redo2, Undo2 } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { boardUrl } from "@/features/board/selection";
import { experimentsUrl } from "@/features/experiments/url";
import { videoTitle } from "@/features/runs/labels";
import type { RunDetail } from "@/features/runs/queries";
import {
  isRendering,
  renderFileUrl,
  useCreateRender,
  useRenders,
} from "@/features/video/queries";

import { useEditor } from "./editor-context";

/** `run` is what made the video. It is undefined while it loads. */
export function EditorHeader({ run }: { run: RunDetail | undefined }) {
  const { session, document, saved, replacing, problem } = useEditor();
  const unsaved = document !== saved.document;

  return (
    <header className="flex h-13 shrink-0 items-center gap-2 border-b px-3">
      <Button
        variant="ghost"
        size="icon"
        aria-label={run?.only_step ? "실험으로" : "제작 화면으로"}
        nativeButton={false}
        render={
          <Link
            href={
              run?.only_step
                ? experimentsUrl(run.only_step)
                : boardUrl(saved.run_id, "render_video")
            }
          />
        }
      >
        <ArrowLeft />
      </Button>
      <h1 className="min-w-0 truncate text-sm font-semibold">
        {run?.only_step && "실험 · "}
        {run && videoTitle(run.exercise)}
      </h1>
      <span role="status" className="text-muted-foreground shrink-0 text-xs">
        {problem ? "저장 안 됨" : unsaved ? "저장 중…" : "저장됨"}
      </span>
      <div className="ml-auto flex items-center gap-1">
        <Button
          variant="ghost"
          size="icon"
          aria-label="되돌리기"
          title="되돌리기 (⌘Z)"
          disabled={replacing || (!saved.can_undo && !unsaved)}
          onClick={() => session.undo()}
        >
          <Undo2 />
        </Button>
        <Button
          variant="ghost"
          size="icon"
          aria-label="다시 하기"
          title="다시 하기 (⇧⌘Z)"
          disabled={replacing || !saved.can_redo || unsaved}
          onClick={() => session.redo()}
        >
          <Redo2 />
        </Button>
        <RenderButtons />
      </div>
    </header>
  );
}

function RenderButtons() {
  const { session, saved, document, replacing } = useEditor();
  const { data: renders } = useRenders(saved.id);
  const createRender = useCreateRender(saved.id);
  const saveAndRender = useMutation({
    // The server renders what it has, so everything must be saved first.
    mutationFn: async () => {
      if (await session.flush()) await createRender.mutateAsync();
    },
  });
  const latest = renders?.[0];
  const upToDate =
    latest?.status === "succeeded" &&
    latest.version === saved.version &&
    document === saved.document;

  if (upToDate)
    return (
      <Button
        nativeButton={false}
        render={<a href={renderFileUrl(latest.id)} />}
      >
        mp4 내려받기
      </Button>
    );
  if (latest && isRendering(latest))
    return (
      <Button disabled className="tabular-nums">
        만드는 중 {Math.round(latest.progress * 100)}%
      </Button>
    );
  return (
    <>
      {saveAndRender.error && (
        <p role="alert" className="text-destructive text-xs">
          {saveAndRender.error.message}
        </p>
      )}
      <Button
        disabled={replacing || saveAndRender.isPending}
        onClick={() => saveAndRender.mutate()}
      >
        mp4 만들기
      </Button>
    </>
  );
}
