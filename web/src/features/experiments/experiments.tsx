"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useRef, useState } from "react";

import { stepLabel } from "@/features/runs/labels";
import { cn } from "@/lib/utils";

import { InputForm } from "./input-form";
import { useExperiments, useStepFormats, type StepFormat } from "./queries";
import { Results } from "./results";
import { experimentsUrl } from "./url";

/** Tries one step alone, as often as needed, and shows the results beside each other. */
export function Experiments() {
  const params = useSearchParams();
  const runId = params.get("run");
  const { data: formats, error } = useStepFormats();
  const format =
    formats?.find(({ name }) => name === params.get("step")) ?? formats?.[0];

  return (
    <div data-full-bleed className="flex h-svh flex-col">
      <header className="border-b px-8 pt-7">
        <h1 className="text-xl font-semibold tracking-tight">실험</h1>
        <p className="text-muted-foreground mt-1 text-sm">
          단계 하나만 실행합니다. 결과는 콘텐츠에 들어가지 않습니다.
        </p>
        <nav
          aria-label="단계"
          className="mt-5 -mb-px flex gap-6 overflow-x-auto"
        >
          {formats?.map(({ name }) => (
            <Link
              key={name}
              href={experimentsUrl(name, runId)}
              aria-current={name === format?.name ? "page" : undefined}
              className={cn(
                "text-muted-foreground hover:text-foreground border-b-2 border-transparent pb-2.5 text-sm whitespace-nowrap",
                name === format?.name &&
                  "border-foreground text-foreground font-medium",
              )}
            >
              {stepLabel(name)}
            </Link>
          ))}
        </nav>
      </header>
      {error && (
        <p role="alert" className="text-destructive px-8 py-6 text-sm">
          불러오지 못했습니다: {error.message}
        </p>
      )}
      {format && (
        <Workbench
          key={format.name}
          format={format}
          next={formats?.[formats.indexOf(format) + 1]}
          runId={runId}
        />
      )}
    </div>
  );
}

function Workbench({
  format,
  next,
  runId,
}: {
  format: StepFormat;
  /** The step after this one, unless it is the last. */
  next: StepFormat | undefined;
  runId: string | null;
}) {
  // What someone typed or took from an earlier experiment. Null: the input of the run is shown.
  const [text, setText] = useState<string | null>(null);
  const { data: experiments, error } = useExperiments(format.name);
  const results = useRef<HTMLOListElement>(null);

  return (
    <div className="flex min-h-0 flex-1">
      <InputForm
        format={format}
        runId={runId}
        text={text}
        onChange={setText}
        onStarted={() => results.current?.scrollTo({ left: 0 })}
      />
      <Results
        ref={results}
        experiments={experiments}
        error={error}
        next={next}
        onReuse={(input) => setText(JSON.stringify(input, null, 2))}
      />
    </div>
  );
}
