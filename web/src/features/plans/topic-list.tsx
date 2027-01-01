import { cn } from "@/lib/utils";

import type { JudgedTopic } from "./queries";
import { Section } from "./section";

/** Every topic with its answers. The ones that were tried come first. */
export function TopicList({
  judged,
  tried,
}: {
  judged: JudgedTopic[];
  /** In the order of their turn. The last one is the topic of the script. */
  tried: string[];
}) {
  const turn = ({ topic }: JudgedTopic) => {
    const index = tried.indexOf(topic);
    return index === -1 ? Infinity : index;
  };
  const sorted = judged.toSorted(
    (a, b) =>
      // Two topics without a turn are equal, and Infinity - Infinity isn't 0.
      (turn(a) === turn(b) ? 0 : turn(a) - turn(b)) || score(b) - score(a),
  );
  return (
    <Section
      title="주제 후보"
      note={`${judged.length}개 중 ${judged.filter(passes).length}개 통과, ${tried.length}개 시도`}
    >
      <ol className="divide-y">
        {sorted.map((topic) => (
          <li key={topic.topic} className="py-3">
            <details>
              <summary className="flex cursor-pointer items-baseline gap-3 text-sm">
                <span lang="en" className="min-w-0 flex-1">
                  {topic.topic}
                </span>
                <span className="text-muted-foreground shrink-0 text-xs">
                  {describe(topic, tried)}
                </span>
              </summary>
              <ul className="mt-2 space-y-1.5 text-xs">
                {topic.answers.map((answer) => (
                  <li key={answer.question}>
                    <span
                      className={cn(
                        "font-medium",
                        answer.yes ? "text-emerald-700" : "text-red-700",
                      )}
                    >
                      {answer.yes ? "예" : "아니오"}
                    </span>{" "}
                    {answer.reason}
                    <span lang="en" className="text-muted-foreground block">
                      {answer.question}
                      {answer.required && " (필수)"}
                    </span>
                  </li>
                ))}
              </ul>
            </details>
          </li>
        ))}
      </ol>
    </Section>
  );
}

function passes({ answers }: JudgedTopic) {
  return answers.every(({ required, yes }) => !required || yes);
}

function points({ answers }: JudgedTopic) {
  return answers.filter(({ required, yes }) => !required && yes).length;
}

function score(topic: JudgedTopic) {
  return passes(topic) ? points(topic) : -1;
}

function describe(topic: JudgedTopic, tried: string[]) {
  if (topic.topic === tried.at(-1)) return "이 대본의 주제";
  if (tried.includes(topic.topic)) return "쓰지 못함";
  return passes(topic) ? `가점 ${points(topic)}` : "탈락";
}
