import { Button } from "@/components/ui/button";
import { FORM_LABELS, SLOT_LABELS } from "@/features/runs/labels";
import type { Schemas } from "@/lib/api-client";
import { cn } from "@/lib/utils";

import type { Input } from "./input";

type Shot = Schemas["Shot"];
export type Slot = keyof typeof SLOT_LABELS;

const SLOTS = Object.keys(SLOT_LABELS) as Slot[];

/** Which scenes to draw. Each one costs money, so none is chosen until someone does it. */
export function SceneChoice({
  input,
  chosen,
  onChange,
}: {
  input: Input;
  chosen: Slot[];
  onChange: (chosen: Slot[]) => void;
}) {
  const shots = shotsOf(input);
  // In the order of the video, whatever the order in the input is.
  const slots = SLOTS.filter((slot) => slot in shots);
  if (slots.length === 0) return null;
  const all = chosen.length === slots.length;
  return (
    <fieldset>
      <legend className="flex w-full items-center justify-between text-sm font-medium">
        그릴 장면
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => onChange(all ? [] : slots)}
        >
          {all ? "모두 빼기" : "모두 고르기"}
        </Button>
      </legend>
      <p className="text-muted-foreground text-xs">
        고른 장면만 비용이 듭니다. 영상이 이미지보다 훨씬 비쌉니다.
      </p>
      <div className="mt-2.5 grid grid-cols-2 gap-1.5">
        {slots.map((slot) => (
          <label
            key={slot}
            className={cn(
              "has-focus-visible:ring-ring/60 bg-background flex cursor-pointer justify-between rounded-lg border px-2.5 py-1.5 text-xs has-focus-visible:ring-3",
              chosen.includes(slot) &&
                "border-foreground bg-foreground text-background",
            )}
          >
            <input
              type="checkbox"
              className="sr-only"
              checked={chosen.includes(slot)}
              onChange={(event) =>
                onChange(
                  event.target.checked
                    ? [...chosen, slot]
                    : chosen.filter((other) => other !== slot),
                )
              }
            />
            {SLOT_LABELS[slot]}
            <span className="opacity-65">
              {FORM_LABELS[(shots[slot] as Shot).form]}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  );
}

/** The same input with only these scenes to draw. */
export function keepShots(input: Input, slots: Slot[]): Input {
  const shots = Object.entries(shotsOf(input)).filter(([slot]) =>
    slots.includes(slot as Slot),
  );
  return { ...input, shots: Object.fromEntries(shots) };
}

function shotsOf(input: Input): Record<string, unknown> {
  const { shots } = input;
  return typeof shots === "object" && shots !== null
    ? (shots as Record<string, unknown>)
    : {};
}
