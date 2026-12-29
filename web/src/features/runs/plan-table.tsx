import type { Schemas } from "@/lib/api-client";
import { cn } from "@/lib/utils";

import { describeCamera, FORM_LABELS, SLOT_LABELS } from "./labels";

type Plan = Schemas["Plan"];
type Scene = Schemas["Scene"];
type Violation = Schemas["Violation"];

export function PlanTable({
  plan,
  violations,
}: {
  plan: Plan;
  violations: Violation[];
}) {
  return (
    <div className="overflow-x-auto rounded-xl border">
      <table className="w-full min-w-3xl text-left text-sm">
        <thead className="text-muted-foreground bg-surface-subtle border-b text-xs">
          <tr>
            <th className="px-4 py-2.5 font-medium">장면</th>
            <th className="px-4 py-2.5 font-medium">대사</th>
            <th className="px-4 py-2.5 font-medium">화면</th>
            <th className="px-4 py-2.5 font-medium">카메라</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {plan.scenes.map((scene) => (
            <SceneRow
              key={scene.slot}
              scene={scene}
              problems={violations.filter(({ slot }) => slot === scene.slot)}
            />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function SceneRow({
  scene,
  problems,
}: {
  scene: Scene;
  problems: Violation[];
}) {
  return (
    <tr className={cn("align-top", problems.length > 0 && "bg-red-50")}>
      <td className="px-4 py-3 whitespace-nowrap">
        <p className="font-medium">{SLOT_LABELS[scene.slot]}</p>
        <p className="text-muted-foreground text-xs">
          {FORM_LABELS[scene.form]}
        </p>
      </td>
      <td className="max-w-sm px-4 py-3">
        <p lang="en">{scene.line}</p>
        <p className="text-muted-foreground mt-0.5 text-xs">{scene.meaning}</p>
        {problems.map(({ message }) => (
          <p key={message} className="mt-1 text-xs text-red-700">
            {message}
          </p>
        ))}
      </td>
      <td className="max-w-xs px-4 py-3 text-xs">
        <p>{scene.picture}</p>
        {scene.marks && (
          <p className="text-muted-foreground mt-1">표시: {scene.marks}</p>
        )}
      </td>
      <td className="text-muted-foreground px-4 py-3 text-xs whitespace-nowrap">
        {describeCamera(scene)}
      </td>
    </tr>
  );
}
