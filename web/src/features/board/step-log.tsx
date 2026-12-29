import { STEP_STATUS_LABELS } from "@/features/runs/labels";
import { useStepDetail, type StepView } from "@/features/runs/queries";
import { StepDuration } from "@/features/runs/step-duration";
import type { Schemas } from "@/lib/api-client";
import { formatDuration, formatNumber } from "@/lib/format";

type LLMCall = Schemas["LLMCallView"];

/** What happened inside a step: each execution, what the model was asked, and what it answered. */
export function StepLog({
  runId,
  executions,
}: {
  runId: string;
  /** Oldest first. */
  executions: StepView[];
}) {
  return (
    <section aria-labelledby="log-title" className="mt-8">
      <h3 id="log-title" className="text-sm font-semibold">
        실행 기록
      </h3>
      <ol className="mt-2 divide-y">
        {executions.toReversed().map((step) => (
          <Execution key={step.id} runId={runId} step={step} />
        ))}
      </ol>
    </section>
  );
}

function Execution({ runId, step }: { runId: string; step: StepView }) {
  const { data: detail, error } = useStepDetail(runId, step);
  return (
    <li className="space-y-2.5 py-3">
      <p className="flex justify-between text-sm">
        {STEP_STATUS_LABELS[step.status]}
        <span className="text-muted-foreground text-xs tabular-nums">
          <StepDuration step={step} />
        </span>
      </p>
      {step.error && (
        <p className="text-xs whitespace-pre-wrap text-red-700">{step.error}</p>
      )}
      {error && <p className="text-xs text-red-700">{error.message}</p>}
      {detail?.llm_calls.map((call) => (
        <ModelCall key={call.id} call={call} />
      ))}
      {detail?.output && (
        <Disclosure title="결과 (JSON)" content={detail.output} />
      )}
    </li>
  );
}

function ModelCall({ call }: { call: LLMCall }) {
  const inputTokens = call.input_tokens + call.cached_tokens;
  return (
    <div className="space-y-2">
      <p className="text-muted-foreground text-xs tabular-nums">
        <span className="text-foreground font-medium">{call.model}</span> ·{" "}
        {formatDuration(call.duration_ms)} · 입력 {formatNumber(inputTokens)}{" "}
        토큰 (캐시 {formatNumber(call.cached_tokens)}) · 출력{" "}
        {formatNumber(call.output_tokens)} 토큰 · API 정가로 $
        {call.cost_usd.toFixed(3)}
      </p>
      {call.error && <p className="text-xs text-red-700">{call.error}</p>}
      <Disclosure title="시스템 프롬프트" content={call.system} />
      <Disclosure title="프롬프트" content={call.prompt} />
      {call.output && <Disclosure title="응답" content={call.output} />}
    </div>
  );
}

function Disclosure({ title, content }: { title: string; content: unknown }) {
  const text =
    typeof content === "string" ? content : JSON.stringify(content, null, 2);
  return (
    <details className="text-xs">
      <summary className="cursor-pointer font-medium">{title}</summary>
      <pre className="bg-muted mt-1.5 max-h-96 overflow-auto rounded-md p-3 whitespace-pre-wrap">
        {text}
      </pre>
    </details>
  );
}
