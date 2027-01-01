import { useDraggable } from "@dnd-kit/core";

import { RUN_STATUS_LABELS } from "@/features/runs/labels";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { Content } from "./queries";

/** One content on the calendar. Click to open it, drag it to plan it for another day. */
export function ContentChip({
  content,
  onOpen,
}: {
  content: Content;
  onOpen: (id: string) => void;
}) {
  const published = content.published_on !== null;
  const { attributes, listeners, setNodeRef, transform, isDragging } =
    useDraggable({
      id: content.id,
      // The day it was published is a fact, not a plan.
      disabled: published,
    });

  return (
    <button
      ref={setNodeRef}
      type="button"
      {...attributes}
      {...listeners}
      onClick={() => onOpen(content.id)}
      style={{
        transform: transform
          ? `translate(${transform.x}px, ${transform.y}px)`
          : undefined,
      }}
      className={cn(
        "relative block w-full rounded-md border px-2 py-1.5 text-left text-xs",
        published ? "bg-foreground text-background" : "bg-background",
        !published && "hover:border-foreground/40 cursor-grab touch-none",
        isDragging && "z-10 cursor-grabbing shadow-lg",
      )}
    >
      <span className="block truncate font-medium">{content.title}</span>
      <span className="block truncate opacity-70">{describe(content)}</span>
    </button>
  );
}

function describe(content: Content) {
  if (content.published_on) {
    const views = content.posts.flatMap(({ views }) => views ?? []);
    if (views.length === 0) return "게시함";
    return `조회 ${formatNumber(views.reduce((sum, count) => sum + count))}`;
  }
  const latestRun = content.runs.at(0);
  if (latestRun) return RUN_STATUS_LABELS[latestRun.status];
  return content.plan_run_id ? "기획 승인함" : "기획 전";
}
