import { slotTitles } from "@/features/formats/slot-titles";

import type { Evidence, Format, PlanDetail } from "./queries";
import { EvidenceText } from "./script";
import { Section } from "./section";

/** What each query found, in the order in which it was found. */
export function EvidenceList({
  format,
  queries,
  evidence,
}: {
  format: Format;
  queries: PlanDetail["queries"];
  evidence: Evidence[];
}) {
  return (
    <Section title="찾은 자료" note={`${evidence.length}개`}>
      <ul className="space-y-5">
        {format.searches.map((search) => {
          const found = evidence.filter((item) => item.search === search.name);
          return (
            <li key={search.name}>
              <p className="text-sm font-medium">
                {slotTitles(format, search)}{" "}
                <span className="text-muted-foreground text-xs font-normal">
                  {found.length}개
                </span>
              </p>
              <p lang="en" className="text-muted-foreground mt-0.5 text-xs">
                “{queries[search.name]}”
              </p>
              <ol className="mt-2 max-h-72 space-y-2 overflow-y-auto rounded-lg border p-3 text-xs">
                {found.map((item) => (
                  <li key={item.number}>
                    <EvidenceText item={item} />
                  </li>
                ))}
              </ol>
            </li>
          );
        })}
      </ul>
    </Section>
  );
}
