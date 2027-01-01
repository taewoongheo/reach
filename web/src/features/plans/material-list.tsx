import type { PlanDetail } from "./queries";
import { Section } from "./section";

export function MaterialList({
  materials,
}: {
  materials: PlanDetail["materials"];
}) {
  return (
    <Section title="재료" note={`${materials.length}개`}>
      <ol className="space-y-2 text-xs">
        {materials.map(({ number, text, about }) => (
          <li key={number}>
            {text}
            {about && (
              <span className="text-muted-foreground block">
                댓글이 달린 영상: {about}
              </span>
            )}
          </li>
        ))}
      </ol>
    </Section>
  );
}
