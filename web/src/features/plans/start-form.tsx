import { useRouter } from "next/navigation";
import type { FormEvent, ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect } from "@/components/ui/native-select";
import { slotTitles } from "@/features/formats/slot-titles";
import type { Schemas } from "@/lib/api-client";

import {
  useCreatePlan,
  usePlanOptions,
  type Format,
  type PlanSettings,
} from "./queries";
import { planUrl } from "./url";

const METHODS: Record<PlanSettings["search_method"], string> = {
  embedding: "뜻이 가까운 순서",
  hybrid: "뜻 + 같은 단어",
  rerank: "뜻 + 같은 단어 + 다시 읽기",
};

/** Starts a plan run. Whoever wants to can change its numbers first. */
export function StartForm() {
  const router = useRouter();
  const { data: options, error } = usePlanOptions();
  const create = useCreatePlan();
  const problem = error ?? create.error;

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!options) return;
    const form = new FormData(event.currentTarget);
    create.mutate(settingsFrom(form, options.format), {
      onSuccess: (plan) => router.push(planUrl(plan.id)),
    });
  }

  return (
    <form onSubmit={submit} className="mt-4 space-y-3">
      <Button type="submit" disabled={!options || create.isPending}>
        새로 기획하기
      </Button>
      {options && <Settings {...options} />}
      {problem && (
        <p role="alert" className="text-destructive text-sm">
          {problem.message}
        </p>
      )}
    </form>
  );
}

function Settings({ defaults, format }: Schemas["PlanOptions"]) {
  const { exploration } = defaults;
  return (
    <details className="text-sm">
      <summary className="text-muted-foreground cursor-pointer">변수</summary>
      <div className="mt-3 space-y-5">
        <Group title="재료">
          <NumberField
            name="explore_every"
            label="몇 번에 한 번 탐색할지"
            value={defaults.explore_every}
          />
          <NumberField
            name="hit_times"
            label="터짐 기준 (평소 조회수의 배)"
            value={defaults.hit_times}
            step={0.1}
          />
          <NumberField
            name="reaction_times"
            label="유망 기준 (평소 반응 비율의 배)"
            value={defaults.reaction_times}
            step={0.1}
          />
          <NumberField
            name="material_count"
            label="재료 개수"
            value={defaults.material_count}
          />
          <NumberField
            name="skip_recent"
            label="제외할 최근 주제"
            value={defaults.skip_recent}
            min={0}
          />
        </Group>
        <Group title="탐색 회차의 구성">
          <NumberField
            name="facts"
            label="유망한 영상의 정보"
            value={exploration.facts}
            min={0}
          />
          <NumberField
            name="comments"
            label="댓글"
            value={exploration.comments}
            min={0}
          />
          <NumberField
            name="invented"
            label="모델이 지어낸 주제"
            value={exploration.invented}
            min={0}
          />
        </Group>
        <Group title="자료 찾기">
          <MethodField
            name="study_method"
            label="연구를 찾는 방법"
            value={defaults.study_method}
          />
          <MethodField
            name="search_method"
            label="나머지를 찾는 방법"
            value={defaults.search_method}
          />
          {format.searches.map((search) => (
            <NumberField
              key={search.name}
              name={countField(search.name)}
              label={
                // This search is done for every topic, and its sources are read whole.
                search.query
                  ? "주제마다 읽을 연구"
                  : `${slotTitles(format, search)} 자료`
              }
              value={search.count}
            />
          ))}
        </Group>
      </div>
    </details>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <fieldset className="space-y-2">
      <legend className="pb-1 font-medium">{title}</legend>
      {children}
    </fieldset>
  );
}

function MethodField({
  name,
  label,
  value,
}: {
  name: string;
  label: string;
  value: PlanSettings["search_method"];
}) {
  return (
    <label className="block space-y-1">
      <span>{label}</span>
      <NativeSelect name={name} defaultValue={value} className="w-full">
        {Object.entries(METHODS).map(([method, title]) => (
          <option key={method} value={method}>
            {title}
          </option>
        ))}
      </NativeSelect>
    </label>
  );
}

function NumberField({
  name,
  label,
  value,
  min = 1,
  step = 1,
}: {
  name: string;
  label: string;
  value: number;
  min?: number;
  step?: number;
}) {
  return (
    <label className="flex items-center justify-between gap-3">
      <span>{label}</span>
      <Input
        name={name}
        type="number"
        required
        className="w-20 shrink-0 text-right tabular-nums"
        defaultValue={value}
        // Counted from `min`, a step of 0.1 would make 2.0 invalid.
        min={step < 1 ? step : min}
        step={step}
      />
    </label>
  );
}

function countField(search: string) {
  return `count-${search}`;
}

function settingsFrom(form: FormData, format: Format): PlanSettings {
  const number = (name: string) => Number(form.get(name));
  return {
    explore_every: number("explore_every"),
    hit_times: number("hit_times"),
    reaction_times: number("reaction_times"),
    material_count: number("material_count"),
    skip_recent: number("skip_recent"),
    exploration: {
      facts: number("facts"),
      comments: number("comments"),
      invented: number("invented"),
    },
    study_method: form.get("study_method") as PlanSettings["study_method"],
    search_method: form.get("search_method") as PlanSettings["search_method"],
    search_counts: Object.fromEntries(
      format.searches.map(({ name }) => [name, number(countField(name))]),
    ),
  };
}
