import Link from "next/link";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { boardUrl } from "@/features/board/selection";
import { planUrl } from "@/features/plans/url";
import { videoTitle } from "@/features/runs/labels";
import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { formatDateTime } from "@/lib/format";

import { PostForm } from "./post-form";
import { PublishForm } from "./publish-form";
import {
  useChangeContent,
  useDeleteContent,
  useStartRun,
  type Content,
} from "./queries";

export function ContentSheet({
  content,
  onClose,
}: {
  /** Undefined keeps the sheet closed. */
  content: Content | undefined;
  onClose: () => void;
}) {
  return (
    <Sheet
      open={content !== undefined}
      onOpenChange={(open) => !open && onClose()}
    >
      <SheetContent className="overflow-y-auto">
        {content && (
          <>
            <SheetHeader>
              <SheetTitle className="pr-8">
                {content.exercise
                  ? videoTitle(content.exercise)
                  : content.title}
              </SheetTitle>
              <SheetDescription>
                {content.published_on ? "게시함" : "아직 올리지 않았습니다"}
              </SheetDescription>
            </SheetHeader>
            <div className="space-y-6 px-4 pb-6">
              {content.plan_run_id ? (
                <ApprovedPlan runId={content.plan_run_id} />
              ) : (
                <Production content={content} onDeleted={onClose} />
              )}
              {/* The key starts the forms over when another content is opened. */}
              <Publishing key={content.id} content={content} />
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}

function ApprovedPlan({ runId }: { runId: string }) {
  return (
    <section className="space-y-2">
      <h3 className="font-medium">기획</h3>
      <p className="text-muted-foreground text-sm">
        승인한 대본이 있습니다. 영상은 아직 자동으로 만들 수 없습니다.
      </p>
      <Button
        size="sm"
        variant="outline"
        nativeButton={false}
        render={<Link href={planUrl(runId)} />}
      >
        대본 보기
      </Button>
    </section>
  );
}

function Production({
  content,
  onDeleted,
}: {
  content: Content;
  onDeleted: () => void;
}) {
  const router = useRouter();
  const startRun = useStartRun();
  const deleteContent = useDeleteContent();
  const problem = startRun.error ?? deleteContent.error;

  return (
    <section className="space-y-2">
      <h3 className="font-medium">제작</h3>
      {content.runs.length > 0 ? (
        <ul className="divide-y rounded-lg border">
          {content.runs.map((run) => (
            <li key={run.id}>
              <Link
                href={boardUrl(run.id)}
                className="hover:bg-muted/50 flex items-center justify-between px-3 py-2"
              >
                <RunStatusBadge status={run.status} />
                <time
                  dateTime={run.created_at}
                  className="text-muted-foreground text-xs"
                >
                  {formatDateTime(run.created_at)}
                </time>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <div className="flex gap-2">
          <Button
            size="sm"
            disabled={startRun.isPending}
            onClick={() =>
              startRun.mutate(content.id, {
                onSuccess: (run) => router.push(boardUrl(run.id)),
              })
            }
          >
            기획 시작
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={deleteContent.isPending}
            onClick={() =>
              deleteContent.mutate(content.id, { onSuccess: onDeleted })
            }
          >
            캘린더에서 지우기
          </Button>
        </div>
      )}
      {problem && (
        <p role="alert" className="text-destructive">
          {problem.message}
        </p>
      )}
    </section>
  );
}

function Publishing({ content }: { content: Content }) {
  const posted = content.posts.map(({ platform }) => platform);
  return (
    <section className="space-y-4">
      <h3 className="font-medium">게시</h3>
      {content.posts.map((post) => (
        <PostForm key={post.id} post={post} />
      ))}
      {posted.length === 0 && <PlannedDay content={content} />}
      <PublishForm contentId={content.id} posted={posted} />
    </section>
  );
}

function PlannedDay({ content }: { content: Content }) {
  const changeContent = useChangeContent();

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const day = new FormData(event.currentTarget).get("scheduled_on");
    changeContent.mutate({
      id: content.id,
      changes: { scheduled_on: String(day) || null },
    });
  }

  return (
    <form onSubmit={submit} className="flex flex-wrap items-end gap-2">
      <label className="block space-y-1.5">
        <span className="block text-sm font-medium">올릴 예정</span>
        <Input
          name="scheduled_on"
          type="date"
          className="w-44"
          defaultValue={content.scheduled_on ?? ""}
        />
      </label>
      <Button
        type="submit"
        variant="outline"
        disabled={changeContent.isPending}
      >
        날짜 저장
      </Button>
      {changeContent.error && (
        <p role="alert" className="text-destructive w-full text-sm">
          {changeContent.error.message}
        </p>
      )}
    </form>
  );
}
