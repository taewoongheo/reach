import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type ComponentProps, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { videoTitle } from "@/features/runs/labels";
import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { formatDateTime } from "@/lib/format";

import {
  useChangeContent,
  useDeleteContent,
  useStartRun,
  type Content,
  type ContentChanges,
} from "./queries";

const METRICS = [
  { name: "views", label: "조회" },
  { name: "likes", label: "좋아요" },
  { name: "comments", label: "댓글" },
  { name: "shares", label: "공유" },
  { name: "saves", label: "저장" },
] as const;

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
                {videoTitle(content.exercise)}
              </SheetTitle>
              <SheetDescription>
                {content.published_on ? "게시함" : "아직 올리지 않았습니다"}
              </SheetDescription>
            </SheetHeader>
            <div className="space-y-6 px-4 pb-6">
              <Production content={content} onDeleted={onClose} />
              {/* The key starts the form over when another content is opened. */}
              <Publishing
                key={content.id}
                content={content}
                onSaved={onClose}
              />
            </div>
          </>
        )}
      </SheetContent>
    </Sheet>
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
                href={`/runs/${run.id}`}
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
                onSuccess: (run) => router.push(`/runs/${run.id}`),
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

function Publishing({
  content,
  onSaved,
}: {
  content: Content;
  onSaved: () => void;
}) {
  const changeContent = useChangeContent();
  // `content` can change while the form is open. What the person changed is relative to this.
  const [opened] = useState(content);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const changes = readChanges(opened, new FormData(event.currentTarget));
    changeContent.mutate({ id: content.id, changes }, { onSuccess: onSaved });
  }

  return (
    <form onSubmit={submit} className="space-y-6">
      <fieldset className="space-y-3">
        <legend className="pb-2 font-medium">게시</legend>
        <Field
          label="올릴 예정"
          name="scheduled_on"
          type="date"
          defaultValue={opened.scheduled_on ?? ""}
        />
        <Field
          label="올린 날"
          name="published_on"
          type="date"
          defaultValue={opened.published_on ?? ""}
        />
        <Field
          label="주소"
          name="published_url"
          type="url"
          placeholder="https://"
          defaultValue={opened.published_url ?? ""}
        />
        {content.published_url && (
          <a
            href={content.published_url}
            target="_blank"
            rel="noreferrer"
            className="text-xs underline underline-offset-4"
          >
            올린 영상 보기
          </a>
        )}
      </fieldset>
      <fieldset>
        <legend className="pb-2 font-medium">성과</legend>
        <div className="grid grid-cols-2 gap-3">
          {METRICS.map(({ name, label }) => (
            <Field
              key={name}
              label={label}
              name={name}
              type="number"
              min={0}
              defaultValue={opened[name] ?? ""}
            />
          ))}
        </div>
        <p className="text-muted-foreground mt-2 text-xs">
          {content.measured_at
            ? `${formatDateTime(content.measured_at)}에 적은 숫자`
            : "올린 뒤에 보이는 숫자를 적어 두세요."}
        </p>
      </fieldset>
      {changeContent.error && (
        <p role="alert" className="text-destructive">
          {changeContent.error.message}
        </p>
      )}
      <Button type="submit" disabled={changeContent.isPending}>
        저장
      </Button>
    </form>
  );
}

function Field({
  label,
  ...input
}: { label: string } & ComponentProps<"input">) {
  return (
    <label className="block space-y-1.5">
      <span className="text-muted-foreground text-xs">{label}</span>
      <Input {...input} />
    </label>
  );
}

/** Only what the person changed, so an old form can't undo what was saved elsewhere. */
function readChanges(content: Content, form: FormData): ContentChanges {
  const changes: ContentChanges = {};
  for (const name of [
    "scheduled_on",
    "published_on",
    "published_url",
  ] as const) {
    const value = String(form.get(name)) || null;
    if (value !== content[name]) changes[name] = value;
  }
  for (const { name } of METRICS) {
    const text = String(form.get(name));
    const value = text === "" ? null : Number(text);
    if (value !== content[name]) changes[name] = value;
  }
  return changes;
}
