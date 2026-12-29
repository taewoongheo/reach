import { Trash2 } from "lucide-react";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { formatDateTime } from "@/lib/format";

import { PLATFORM_LABELS } from "./platforms";
import {
  useChangePost,
  useDeletePost,
  type Post,
  type PostChanges,
} from "./queries";

const METRICS = [
  { name: "views", label: "조회" },
  { name: "likes", label: "좋아요" },
  { name: "comments", label: "댓글" },
  { name: "shares", label: "공유" },
  { name: "saves", label: "저장" },
] as const;

/** One platform a content is on, and the numbers it got there. */
export function PostForm({ post }: { post: Post }) {
  const changePost = useChangePost(post.id);
  const deletePost = useDeletePost(post.id);
  // `post` can change while the form is open. What the person changed is relative to this.
  const [opened, setOpened] = useState(post);
  const problem = changePost.error ?? deletePost.error;

  function remove() {
    const question = "적어 둔 성과도 함께 지워집니다. 지울까요?";
    if (post.measured_at && !window.confirm(question)) return;
    deletePost.mutate(undefined);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const changes = readChanges(opened, new FormData(event.currentTarget));
    changePost.mutate(changes, { onSuccess: setOpened });
  }

  return (
    <form onSubmit={submit} className="space-y-3 rounded-xl border p-4">
      <div className="flex items-center justify-between">
        <a
          href={post.url}
          target="_blank"
          rel="noreferrer"
          className="font-medium underline underline-offset-4"
        >
          {PLATFORM_LABELS[post.platform]}
        </a>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={`${PLATFORM_LABELS[post.platform]} 게시 취소`}
          title="잘못 등록했을 때만 지웁니다. 올린 영상은 그대로 있습니다."
          disabled={deletePost.isPending}
          onClick={remove}
        >
          <Trash2 />
        </Button>
      </div>
      <div className="grid grid-cols-3 gap-3">
        {METRICS.map(({ name, label }) => (
          <label key={name} className="block space-y-1.5">
            <span className="text-muted-foreground text-xs">{label}</span>
            <Input
              name={name}
              type="number"
              min={0}
              defaultValue={opened[name] ?? ""}
            />
          </label>
        ))}
      </div>
      {problem && (
        <p role="alert" className="text-destructive text-sm">
          {problem.message}
        </p>
      )}
      <div className="flex items-center justify-between gap-3">
        <p className="text-muted-foreground text-xs">
          {post.measured_at
            ? `${formatDateTime(post.measured_at)}에 적은 숫자`
            : "올린 뒤에 보이는 숫자를 적어 두세요."}
        </p>
        <Button type="submit" size="sm" disabled={changePost.isPending}>
          저장
        </Button>
      </div>
    </form>
  );
}

/** Only what the person changed, so an old form can't undo what was saved elsewhere. */
function readChanges(post: Post, form: FormData): PostChanges {
  const changes: PostChanges = {};
  for (const { name } of METRICS) {
    const text = String(form.get(name));
    const value = text === "" ? null : Number(text);
    if (value !== post[name]) changes[name] = value;
  }
  return changes;
}
