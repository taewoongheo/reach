import type { Node, NodeProps } from "@xyflow/react";
import { Plus } from "lucide-react";
import Link from "next/link";
import { memo } from "react";

import type { Board } from "@/features/runs/queries";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import { HUB } from "./layout";

export type HubNode = Node<
  {
    summary: Board["summary"];
    /** How far below the middle of the hub each row is, and whether its work has begun. */
    rows: { id: string; offset: number; begun: boolean }[];
    onCreate: () => void;
  },
  "hub"
>;

const COUNTS: { name: keyof Board["summary"]; label: string }[] = [
  { name: "making", label: "만드는 중" },
  { name: "waiting", label: "승인 대기" },
  { name: "ready", label: "게시 대기" },
  { name: "stopped", label: "멈춤" },
];

/** Where every content begins: how many there are, and how far they are. */
export const Hub = memo(function Hub({
  data: { summary, rows, onCreate },
}: NodeProps<HubNode>) {
  const total = Object.values(summary).reduce((sum, count) => sum + count, 0);
  return (
    <section aria-label="모든 콘텐츠" className="absolute inset-0">
      <Origins rows={rows} />
      <div className="bg-background shadow-board pointer-events-auto absolute inset-0 flex flex-col rounded-[40px] p-10 break-keep">
        <h2 className="flex items-baseline justify-between">
          <span className="text-3xl font-semibold">콘텐츠</span>
          <span className="font-display text-[112px] leading-[0.8] font-bold tracking-[-0.05em] tabular-nums">
            {formatNumber(total)}
          </span>
        </h2>
        <dl className="mt-10 flex flex-1 flex-col justify-between text-[28px] leading-none">
          {COUNTS.map(({ name, label }) => (
            <Count key={name} label={label} count={summary[name]} />
          ))}
          <Link
            href="/calendar"
            className="hover:text-fibre-ink border-t pt-6"
            title="캘린더에서 보기"
          >
            <Count label="게시함" count={summary.published} />
          </Link>
          <div className="text-muted-foreground flex justify-between text-2xl">
            <dt>유형 1개</dt>
            <dd lang="en">10 days 영상</dd>
          </div>
        </dl>
        <button
          type="button"
          onClick={onCreate}
          className="bg-foreground text-background hover:bg-foreground/85 focus-visible:ring-ring/60 mt-9 flex h-20 cursor-pointer items-center justify-center gap-3 rounded-full text-[28px] font-semibold outline-none focus-visible:ring-4"
        >
          <Plus className="size-7" strokeWidth={2.5} aria-hidden />새 콘텐츠
        </button>
      </div>
    </section>
  );
});

function Count({ label, count }: { label: string; count: number }) {
  return (
    <div
      className={cn(
        "flex justify-between",
        count === 0 && "text-muted-foreground/70",
      )}
    >
      <dt>{label}</dt>
      <dd className="font-semibold tabular-nums">{formatNumber(count)}</dd>
    </div>
  );
}

// The three strands to each row: how far each is from the middle one, and how it looks.
const STRANDS = [
  { side: -1, width: 2.4, tone: "stroke-fibre-light" },
  { side: 0, width: 3.6, tone: "stroke-fibre" },
  { side: 1, width: 2.6, tone: "stroke-fibre-deep" },
];

/** The fibres from the hub to the titles, as a muscle that starts at one bone and spreads out. */
function Origins({ rows }: Pick<HubNode["data"], "rows">) {
  const end = HUB.gap - 26;
  return (
    <svg
      className="pointer-events-none absolute top-1/2 left-full overflow-visible"
      width={1}
      height={1}
      fill="none"
      strokeLinecap="round"
      aria-hidden
    >
      {rows.map(({ id, offset, begun }) => {
        // They leave the hub in the order of their rows, but never at its round corners.
        const reach = HUB.height / 2 - 70;
        const start = Math.max(-reach, Math.min(reach, offset * 0.16));
        return STRANDS.map(({ side, width, tone }) => (
          <path
            key={`${id} ${side}`}
            d={[
              `M -14 ${start + side * 5}`,
              `C ${end * 0.55} ${start + side * 16}`,
              `${end * 0.35} ${offset - side * 18}`,
              `${end} ${offset + side * 9}`,
            ].join(" ")}
            strokeWidth={width}
            className={begun ? tone : "stroke-fibre-idle"}
          />
        ));
      })}
    </svg>
  );
}
