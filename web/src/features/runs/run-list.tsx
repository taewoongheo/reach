"use client";

import Link from "next/link";

import { formatDateTime } from "@/lib/format";

import { useRuns } from "./queries";
import { RunStatusBadge } from "./run-status-badge";

export function RunList() {
  const { data: runs, error } = useRuns();

  if (error) return <p role="alert">불러오지 못했습니다: {error.message}</p>;
  if (!runs)
    return <p className="text-muted-foreground text-sm">불러오는 중…</p>;
  if (runs.length === 0)
    return (
      <p className="text-muted-foreground text-sm">
        아직 만든 영상이 없습니다. 위에 운동 이름을 넣어 시작하세요.
      </p>
    );

  return (
    <ul className="divide-y rounded-xl border">
      {runs.map((run) => (
        <li key={run.id}>
          <Link
            href={`/runs/${run.id}`}
            className="hover:bg-muted/50 flex items-center gap-4 px-5 py-3.5 text-sm"
          >
            <span className="flex-1 truncate font-medium">{run.exercise}</span>
            <RunStatusBadge status={run.status} />
            <time
              dateTime={run.created_at}
              className="text-muted-foreground w-32 text-right text-xs"
            >
              {formatDateTime(run.created_at)}
            </time>
          </Link>
        </li>
      ))}
    </ul>
  );
}
