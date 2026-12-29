"use client";

import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import type { Schemas } from "@/lib/api-client";
import { formatDuration, formatNumber } from "@/lib/format";

import { STEP_STATUS_LABELS, stepLabel } from "./labels";
import { useStepDetail, type RunDetail, type StepView } from "./queries";
import { StepDuration } from "./step-duration";

type LLMCall = Schemas["LLMCallView"];

/** Everything one step did: each execution, what the model was asked, and what it answered. */
export function StepPanel({
  run,
  name,
  onClose,
}: {
  run: RunDetail;
  /** The step to show, or null to keep the panel closed. */
  name: string | null;
  onClose: () => void;
}) {
  const executions = run.steps.filter((step) => step.name === name);
  return (
    <Sheet open={name !== null} onOpenChange={(open) => !open && onClose()}>
      <SheetContent className="overflow-y-auto data-[side=right]:w-full data-[side=right]:sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>{name && stepLabel(name)}</SheetTitle>
          <SheetDescription>
            {executions.length === 0
              ? "아직 실행하지 않았습니다."
              : `${executions.length}번 실행했습니다. 최근 실행이 위에 있습니다.`}
          </SheetDescription>
        </SheetHeader>
        <div className="space-y-6 px-4 pb-6">
          {executions.toReversed().map((step) => (
            <Execution key={step.id} runId={run.id} step={step} />
          ))}
        </div>
      </SheetContent>
    </Sheet>
  );
}

function Execution({ runId, step }: { runId: string; step: StepView }) {
  const { data: detail, error } = useStepDetail(runId, step);
  return (
    <section className="space-y-3 border-t pt-4 first:border-t-0 first:pt-0">
      <h3 className="flex justify-between text-sm font-medium">
        {STEP_STATUS_LABELS[step.status]}
        <span className="text-muted-foreground text-xs font-normal tabular-nums">
          <StepDuration step={step} />
        </span>
      </h3>
      {step.error && (
        <p className="text-xs whitespace-pre-wrap text-red-700">{step.error}</p>
      )}
      {error && <p className="text-xs text-red-700">{error.message}</p>}
      {detail?.llm_calls.map((call) => (
        <ModelCall key={call.id} call={call} />
      ))}
      {detail?.output && <Disclosure title="결과" content={detail.output} />}
    </section>
  );
}

function ModelCall({ call }: { call: LLMCall }) {
  const inputTokens = call.input_tokens + call.cached_tokens;
  return (
    <div className="space-y-2 rounded-lg border p-3">
      <p className="flex justify-between text-xs">
        <span className="font-medium">{call.model}</span>
        <span className="text-muted-foreground tabular-nums">
          {formatDuration(call.duration_ms)}
        </span>
      </p>
      <p className="text-muted-foreground text-xs tabular-nums">
        입력 {formatNumber(inputTokens)} 토큰 (캐시{" "}
        {formatNumber(call.cached_tokens)}) · 출력{" "}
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
