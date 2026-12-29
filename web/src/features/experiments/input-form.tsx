import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { NativeSelect } from "@/components/ui/native-select";
import { Textarea } from "@/components/ui/textarea";
import { Disclosure } from "@/features/runs/disclosure";
import { stepLabel } from "@/features/runs/labels";
import { useRun, useRunHistory } from "@/features/runs/queries";
import { formatDateTime } from "@/lib/format";

import { emptyInput, missingFields, readInput } from "./input";
import { useInputOf, useTry, type StepFormat } from "./queries";
import { keepShots, SceneChoice, type Slot } from "./scene-choice";
import { experimentsUrl } from "./url";

/** Where the input of a step is taken from a content, changed, and tried. */
export function InputForm({
  format,
  runId,
  text: typed,
  onChange,
  onStarted,
}: {
  format: StepFormat;
  runId: string | null;
  /** Null as long as nobody changed what came from the content. */
  text: string | null;
  onChange: (text: string | null) => void;
  onStarted: () => void;
}) {
  const { data: loaded, error: loadError } = useInputOf(format.name, runId);
  const tryStep = useTry(format.name, runId);
  const [scenes, setScenes] = useState<Slot[]>([]);

  const text = typed ?? JSON.stringify(loaded ?? emptyInput(format), null, 2);
  const { input, problem } = readInput(text);
  const missing = input ? missingFields(format, input) : [];
  const drawsScenes = format.name === "make_assets";

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!input) return;
    tryStep.mutate(drawsScenes ? keepShots(input, scenes) : input, {
      onSuccess: onStarted,
    });
  }

  return (
    <form
      onSubmit={submit}
      className="bg-surface-subtle flex w-104 shrink-0 flex-col gap-5 overflow-y-auto border-r px-8 py-6"
    >
      <SourceChoice
        format={format}
        runId={runId}
        onChoose={() => onChange(null)}
      />
      <div className="flex min-h-80 flex-1 flex-col">
        <Label htmlFor="input">입력 (JSON)</Label>
        <Textarea
          id="input"
          value={text}
          onChange={(event) => onChange(event.target.value)}
          spellCheck={false}
          aria-invalid={problem !== null}
          aria-describedby="input-problem"
          className="bg-background mt-1.5 field-sizing-fixed flex-1 resize-none font-mono text-xs leading-relaxed md:text-xs"
        />
        <p id="input-problem" className="text-destructive mt-1.5 text-xs">
          {problem}
        </p>
        {missing.length > 0 && (
          <p className="text-muted-foreground text-xs">
            아직 없는 값: {missing.join(", ")}
          </p>
        )}
      </div>
      {drawsScenes && input && (
        <SceneChoice input={input} chosen={scenes} onChange={setScenes} />
      )}
      <div className="space-y-3">
        <Button
          type="submit"
          className="w-full"
          disabled={
            !input ||
            missing.length > 0 ||
            (drawsScenes && scenes.length === 0) ||
            tryStep.isPending
          }
        >
          이 단계만 실행
        </Button>
        {(tryStep.error ?? loadError) && (
          <p
            role="alert"
            className="text-destructive text-xs break-words whitespace-pre-line"
          >
            {(tryStep.error ?? loadError)?.message}
          </p>
        )}
        <Disclosure
          title="입력 형식 (JSON Schema)"
          content={format.input_schema}
        />
      </div>
    </form>
  );
}

/** The run whose values fill the input. It lives in the URL, so it stays for the next step. */
function SourceChoice({
  format,
  runId,
  onChoose,
}: {
  format: StepFormat;
  runId: string | null;
  onChoose: () => void;
}) {
  const router = useRouter();
  const { data } = useRunHistory({ exercise: "", status: undefined });
  const runs = data?.pages.flat() ?? [];
  // An experiment, or a content from long ago.
  const isOther =
    runId !== null && data && !runs.some(({ id }) => id === runId);
  const { data: other } = useRun(isOther ? runId : null);
  return (
    <div>
      <Label htmlFor="source">값을 가져올 곳</Label>
      <NativeSelect
        id="source"
        className="mt-1.5 w-full"
        value={runId ?? ""}
        onChange={(event) => {
          onChoose();
          router.replace(experimentsUrl(format.name, event.target.value));
        }}
      >
        <option value="">없음, 직접 입력</option>
        {other && (
          <option value={other.id}>
            {other.only_step
              ? `실험: ${stepLabel(other.only_step)}`
              : other.exercise}{" "}
            · {formatDateTime(other.created_at)}
          </option>
        )}
        {runs.map(({ id, exercise, created_at }) => (
          <option key={id} value={id}>
            {exercise} · {formatDateTime(created_at)}
          </option>
        ))}
      </NativeSelect>
    </div>
  );
}
