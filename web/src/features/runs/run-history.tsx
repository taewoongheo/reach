"use client";

import Link from "next/link";
import { useDeferredValue, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { boardUrl } from "@/features/board/selection";
import { formatDateTime, formatDuration, formatNumber } from "@/lib/format";

import { RUN_STATUS_LABELS } from "./labels";
import { useRunHistory, type RunRecord, type RunStatus } from "./queries";
import { RunStatusBadge } from "./run-status-badge";

const STATUSES = Object.entries(RUN_STATUS_LABELS) as [RunStatus, string][];

export function RunHistory() {
  const [exercise, setExercise] = useState("");
  const [status, setStatus] = useState<RunStatus | "">("");
  const history = useRunHistory({
    // While someone types fast, this skips the words in between.
    exercise: useDeferredValue(exercise.trim()),
    status: status || undefined,
  });
  const runs = history.data?.pages.flat();

  return (
    <>
      <div className="mb-4 flex gap-2">
        <Input
          type="search"
          aria-label="운동 이름으로 찾기"
          placeholder="운동 이름으로 찾기"
          className="max-w-60"
          value={exercise}
          onChange={(event) => setExercise(event.target.value)}
        />
        <NativeSelect
          aria-label="상태"
          value={status}
          onChange={(event) => setStatus(event.target.value as RunStatus | "")}
        >
          <option value="">모든 상태</option>
          {STATUSES.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </NativeSelect>
      </div>
      {history.error && (
        <p role="alert" className="text-destructive text-sm">
          불러오지 못했습니다: {history.error.message}
        </p>
      )}
      {runs?.length === 0 && (
        <p className="text-muted-foreground text-sm">맞는 기록이 없습니다.</p>
      )}
      {runs && runs.length > 0 && <HistoryTable runs={runs} />}
      {history.hasNextPage && (
        <Button
          variant="outline"
          size="sm"
          className="mt-4"
          disabled={history.isFetchingNextPage}
          onClick={() => history.fetchNextPage()}
        >
          더 보기
        </Button>
      )}
    </>
  );
}

function HistoryTable({ runs }: { runs: RunRecord[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border">
      <table className="w-full text-sm">
        <thead className="text-muted-foreground border-b text-left text-xs">
          <tr className="*:px-4 *:py-2.5 *:font-normal">
            <th>운동</th>
            <th>상태</th>
            <th>시작</th>
            <th className="text-right">모델 호출</th>
            <th className="text-right">모델이 쓴 시간</th>
            <th className="text-right">토큰 (입력 / 캐시 / 출력)</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {runs.map((run) => (
            <HistoryRow key={run.id} run={run} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function HistoryRow({ run }: { run: RunRecord }) {
  const use = run.model_use;
  return (
    <tr className="hover:bg-muted/50 relative *:px-4 *:py-3">
      <td className="font-medium">
        {/* The link covers the whole row. */}
        <Link href={boardUrl(run.id)} className="after:absolute after:inset-0">
          {run.exercise}
        </Link>
      </td>
      <td>
        <RunStatusBadge status={run.status} />
      </td>
      <td className="text-muted-foreground whitespace-nowrap">
        <time dateTime={run.created_at}>{formatDateTime(run.created_at)}</time>
      </td>
      <td className="text-right tabular-nums">{use.calls}번</td>
      <td className="text-right tabular-nums">
        {formatDuration(use.duration_ms)}
      </td>
      <td className="text-right whitespace-nowrap tabular-nums">
        {formatNumber(use.input_tokens)} / {formatNumber(use.cached_tokens)} /{" "}
        {formatNumber(use.output_tokens)}
      </td>
    </tr>
  );
}
