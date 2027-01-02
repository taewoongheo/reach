import type { ReactNode } from "react";

import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

import type { Format, FormatDetail } from "./queries";
import { slotTitles } from "./slot-titles";

type Slot = Format["slots"][number];
type Search = Format["searches"][number];

const LIBRARIES: Record<Search["library"], string> = {
  facts: "영상과 논문에서 뽑은 사실",
  comments: "영상에 달린 댓글",
  hooks: "영상의 첫 문장",
};

/** All there is to know about a format, in the order in which it is used to read a script. */
export function FormatView({ detail }: { detail: FormatDetail }) {
  const { format, videos, video_count } = detail;
  return (
    <article className="mx-auto max-w-3xl space-y-10 px-8 py-7">
      <header className="space-y-2">
        <h2 className="text-xl font-semibold">{format.title || format.name}</h2>
        <p className="text-sm">{format.about}</p>
        <Instruction title="주제의 모양" text={format.topic_shape} />
        <Instruction title="말투와 길이" text={format.style} />
      </header>

      <Part title="대본의 칸" about="위에서부터 이 순서로 말합니다.">
        <ol className="divide-y rounded-2xl border">
          {format.slots.map((slot) => (
            <SlotRow key={slot.name} slot={slot} format={format} />
          ))}
        </ol>
      </Part>

      <Part
        title="주제를 고르는 질문"
        about="주제 후보마다 답합니다. 필수를 모두 통과한 것 중에서 가점이 가장 많은 주제로 씁니다."
      >
        <Questions format={format} />
      </Part>

      <Part
        title="찾는 자료"
        about="모아 둔 영상, 댓글, 논문에서 대본에 쓸 것을 찾습니다."
      >
        <ul className="divide-y rounded-2xl border">
          {format.searches.map((search) => (
            <SearchRow key={search.name} search={search} format={format} />
          ))}
        </ul>
      </Part>

      <Part
        title="이 포맷의 영상"
        about={`모아 둔 영상 중 ${formatNumber(video_count)}편이 이 포맷입니다. 조회수가 높은 순서입니다.`}
      >
        <ol className="divide-y rounded-2xl border">
          {videos.map((video) => (
            <li key={video.url}>
              <a
                href={video.url}
                target="_blank"
                rel="noreferrer"
                className="hover:bg-muted/50 flex items-baseline gap-4 p-4 text-sm"
              >
                <span lang="en" className="min-w-0 flex-1">
                  {video.hook}
                </span>
                <span className="text-muted-foreground shrink-0 text-right text-xs">
                  {video.account}
                  <span className="block tabular-nums">
                    {formatNumber(video.views)}회
                  </span>
                </span>
              </a>
            </li>
          ))}
        </ol>
      </Part>
    </article>
  );
}

function Part({
  title,
  about,
  children,
}: {
  title: string;
  about?: string;
  children: ReactNode;
}) {
  return (
    <section>
      <h3 className="font-semibold">{title}</h3>
      {about && (
        <p className="text-muted-foreground mt-1 mb-3 text-sm">{about}</p>
      )}
      {children}
    </section>
  );
}

function SlotRow({ slot, format }: { slot: Slot; format: Format }) {
  const search = format.searches.find(({ slots }) => slots.includes(slot.name));
  return (
    <li className="grid grid-cols-[6rem_1fr] gap-4 p-4">
      <span className="text-sm font-medium">{slot.title}</span>
      <div className="min-w-0 space-y-2 text-sm">
        <p>{slot.about}</p>
        {slot.examples?.[0] && <p lang="en">“{slot.examples[0]}”</p>}
        <p className="text-muted-foreground text-xs">
          {search && `재료: ${search.title || search.name}. `}
          {withoutMaterial(slot)}
        </p>
        <Instruction title="모델에게 주는 지시" text={slot.job} />
      </div>
    </li>
  );
}

function withoutMaterial({ required, is_fact }: Slot) {
  if (required) return "없으면 다른 주제로 넘어갑니다.";
  return is_fact ? "없으면 이 칸을 뺍니다." : "없으면 모델이 직접 씁니다.";
}

function Questions({ format }: { format: Format }) {
  const study = format.searches.find(({ query }) => query);
  const required = format.questions.filter(({ required }) => required);
  const others = format.questions.filter(({ required }) => !required);
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <QuestionList
        title="필수"
        questions={[
          // To the plan run, a topic without its study fails like any other required question.
          ...(study
            ? [{ title: `자료: ${study.title}`, text: study.wanted }]
            : []),
          ...required,
        ]}
      />
      <QuestionList title="가점" questions={others} />
    </div>
  );
}

function QuestionList({
  title,
  questions,
}: {
  title: string;
  questions: Pick<Format["questions"][number], "title" | "text">[];
}) {
  return (
    <div className="rounded-2xl border p-4">
      <h4 className="text-muted-foreground text-xs font-medium">{title}</h4>
      <ul className="mt-3 space-y-3 text-sm">
        {questions.map(({ title, text }) => (
          <li key={text}>
            <Instruction
              title={title || text}
              text={text}
              className="text-foreground"
            />
          </li>
        ))}
      </ul>
    </div>
  );
}

function SearchRow({ search, format }: { search: Search; format: Format }) {
  return (
    <li className="grid grid-cols-[6rem_1fr] gap-4 p-4 text-sm">
      <span className="font-medium">{slotTitles(format, search)}</span>
      <div className="min-w-0 space-y-2">
        <p>{search.title || search.wanted}</p>
        <p className="text-muted-foreground text-xs">
          {LIBRARIES[search.library]}에서{" "}
          {search.query
            ? `주제마다 출처 ${search.count}개를 찾아 하나를 고릅니다.`
            : `${search.count}개를 찾습니다.`}
          {search.same_format && " 같은 포맷의 영상만 봅니다."}
          {search.hits_only && " 평소보다 훨씬 잘된 영상만 봅니다."}
        </p>
        <p className="text-muted-foreground text-xs">
          검색어{search.query ? "" : "는 모델이 씁니다. 예"}:{" "}
          <span lang="en">“{search.query ?? search.example}”</span>
        </p>
      </div>
    </li>
  );
}

/** The English text a model gets, folded away under what it is about. */
function Instruction({
  title,
  text,
  className = "text-muted-foreground",
}: {
  title: string;
  text: string;
  className?: string;
}) {
  return (
    <details className="text-sm">
      <summary className={cn("cursor-pointer", className)}>{title}</summary>
      <p lang="en" className="text-muted-foreground mt-2 leading-relaxed">
        {text}
      </p>
    </details>
  );
}
