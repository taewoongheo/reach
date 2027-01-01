import type { Evidence, Format, PlanDetail } from "./queries";

/** The lines in the order in which they are said, each with what it was made from. */
export function Script({
  lines,
  format,
  evidence,
}: {
  lines: PlanDetail["script"];
  format: Format;
  evidence: Evidence[];
}) {
  const words = lines.flatMap(({ text }) => text.match(/\S+/g) ?? []).length;
  return (
    <>
      <ol className="divide-y rounded-2xl border">
        {lines.map((line) => (
          <li key={line.slot} className="grid grid-cols-[6rem_1fr] gap-4 p-4">
            <span className="text-muted-foreground pt-0.5 text-xs">
              {format.slots.find(({ name }) => name === line.slot)?.title ??
                line.slot}
            </span>
            <div className="min-w-0 space-y-2">
              <p lang="en" className="text-[15px] leading-relaxed">
                {line.text}
              </p>
              <UsedEvidence
                items={evidence.filter(({ number }) =>
                  line.evidence.includes(number),
                )}
              />
            </div>
          </li>
        ))}
      </ol>
      <p className="text-muted-foreground mt-2 text-right text-xs">
        {words}단어
      </p>
    </>
  );
}

function UsedEvidence({ items }: { items: Evidence[] }) {
  if (items.length === 0)
    return <p className="text-muted-foreground text-xs">근거 없이 씀</p>;
  return (
    <details className="text-xs">
      <summary className="text-muted-foreground cursor-pointer">
        근거 {items.length}개
      </summary>
      <ul className="mt-2 space-y-2">
        {items.map((item) => (
          <li key={item.number}>
            <EvidenceText item={item} />
          </li>
        ))}
      </ul>
    </details>
  );
}

const KINDS: Record<Evidence["source_kind"], string> = {
  video: "영상",
  slides: "슬라이드",
  article: "글",
  paper: "논문",
};

export function EvidenceText({ item }: { item: Evidence }) {
  return (
    <>
      <span>{item.text}</span>{" "}
      <a
        href={item.source_url}
        target="_blank"
        rel="noreferrer"
        title={item.source_title}
        className="text-muted-foreground hover:text-foreground whitespace-nowrap underline underline-offset-2"
      >
        {KINDS[item.source_kind]} 열기
      </a>
    </>
  );
}
