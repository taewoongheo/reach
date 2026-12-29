import type { Schemas } from "@/lib/api-client";

import { describeCamera, FORM_LABELS, SLOT_LABELS } from "./labels";

type Plan = Schemas["Plan"];
type Scene = Schemas["Scene"];
type Violation = Schemas["Violation"];

/** The plan, one scene after the other, with the rules it breaks. */
export function SceneList({
  plan,
  violations,
}: {
  plan: Plan;
  violations: Violation[];
}) {
  // These belong to the plan as a whole. The others are shown with their scene.
  const general = violations.filter(({ slot }) => slot === null);
  return (
    <section aria-label="기획안">
      <p className="text-muted-foreground text-xs">
        칠할 근육: {plan.muscles.join(", ")}
      </p>
      <Problems violations={general} />
      <ol className="mt-3 divide-y border-y">
        {plan.scenes.map((scene) => (
          <SceneItem
            key={scene.slot}
            scene={scene}
            violations={violations.filter(({ slot }) => slot === scene.slot)}
          />
        ))}
      </ol>
    </section>
  );
}

function SceneItem({
  scene,
  violations,
}: {
  scene: Scene;
  violations: Violation[];
}) {
  return (
    <li className="grid grid-cols-[4.25rem_1fr] gap-x-3 py-3.5">
      <div>
        <p className="text-xs leading-5 font-semibold">
          {SLOT_LABELS[scene.slot]}
        </p>
        <p className="text-muted-foreground text-xs">
          {FORM_LABELS[scene.form]}
        </p>
      </div>
      <div>
        <p lang="en" className="text-[15px] leading-snug font-medium">
          {scene.line}
        </p>
        <p className="text-muted-foreground mt-0.5 text-xs">{scene.meaning}</p>
        <Problems violations={violations} />
        <p className="mt-2 text-xs">
          {scene.picture}
          {scene.marks && ` (표시: ${scene.marks})`}
        </p>
        <p className="text-muted-foreground mt-0.5 text-xs">
          {describeCamera(scene)}
        </p>
      </div>
    </li>
  );
}

function Problems({ violations }: { violations: Violation[] }) {
  return violations.map(({ message }) => (
    <p key={message} className="mt-1 text-xs text-red-700">
      {message}
    </p>
  ));
}
