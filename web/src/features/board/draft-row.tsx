import type { Node, NodeProps } from "@xyflow/react";
import { ArrowRight } from "lucide-react";
import { useEffect, useRef, type KeyboardEvent, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { NativeSelect } from "@/components/ui/native-select";
import { stepLabel } from "@/features/runs/labels";
import { useCreateRun, type StepName } from "@/features/runs/queries";

import { Fibres } from "./fibres";
import { cornerRadius, PUBLISH, type Place } from "./layout";
import { select } from "./selection";
import { Title } from "./title";

export type DraftNode = Node<
  {
    places: Place[];
    /** Undefined when there is nothing else on the canvas to go back to. */
    onClose: (() => void) | undefined;
  },
  "draft"
>;

/** The next content: its title with a blank in it. Filling in the exercise starts the work. */
export function DraftRow({ data: { places, onClose } }: NodeProps<DraftNode>) {
  const createRun = useCreateRun();
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    // The canvas moves here by itself. The browser's own way to it would break the layout.
    input.current?.focus({ preventScroll: true });
  }, []);

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    createRun.mutate(
      {
        exercise: String(form.get("exercise")),
        stop_after: (form.get("stop_after") as StepName | "") || null,
      },
      {
        onSuccess: (run) => {
          onClose?.();
          select(run.id);
        },
      },
    );
  }

  function cancelOnEscape(event: KeyboardEvent) {
    if (event.key === "Escape") onClose?.();
  }

  return (
    <form
      onSubmit={submit}
      onKeyDown={cancelOnEscape}
      aria-label="새 콘텐츠"
      className="absolute inset-0"
    >
      <Fibres
        places={places}
        statuses={places.map(() => undefined)}
        returns={[]}
      />
      <Title
        exercise={
          <input
            ref={input}
            name="exercise"
            aria-label="운동 이름 (영어)"
            placeholder="deadlift"
            // The same as in server/app/making/ten_days/schema.py
            pattern="[A-Za-z][A-Za-z\-]*( +[A-Za-z\-]+){0,7} *"
            title="영어로 여덟 단어까지. 대사에 그대로 들어갑니다."
            maxLength={60}
            required
            autoComplete="off"
            className="nodrag nopan border-fibre placeholder:text-foreground/20 -ml-1 block w-full border-b-3 bg-transparent pb-1 pl-1 text-[56px] leading-none font-bold tracking-[-0.035em] outline-none"
          />
        }
      >
        <NativeSelect
          name="stop_after"
          aria-label="어디까지 실행할지"
          className="nodrag nopan w-34"
        >
          <option value="">끝까지</option>
          {places
            .filter(({ name }) => name !== PUBLISH)
            .map(({ name }) => (
              <option key={name} value={name}>
                {stepLabel(name)}까지
              </option>
            ))}
        </NativeSelect>
        <Button type="submit" size="lg" disabled={createRun.isPending}>
          기획 시작
          <ArrowRight />
        </Button>
        {onClose && (
          <Button type="button" size="lg" variant="ghost" onClick={onClose}>
            취소
          </Button>
        )}
        {createRun.error && (
          <p role="alert" className="text-sm text-red-700">
            {createRun.error.message}
          </p>
        )}
      </Title>
      {places.map(({ name, face, x, y, width, height }) => (
        <div
          key={name}
          aria-hidden
          style={{
            left: x,
            top: y,
            width,
            height,
            borderRadius: cornerRadius(face),
          }}
          className="bg-background/45 absolute"
        >
          <span className="text-muted-foreground absolute top-full left-1/2 mt-4 -translate-x-1/2 text-sm font-semibold whitespace-nowrap group-data-far/board:text-2xl">
            {stepLabel(name)}
          </span>
        </div>
      ))}
    </form>
  );
}
