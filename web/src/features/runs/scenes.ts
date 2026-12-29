import type { Schemas } from "@/lib/api-client";

import { SLOT_LABELS } from "./labels";
import type { RunDetail } from "./queries";

type Slot = Schemas["Scene"]["slot"];

const SLOTS = Object.keys(SLOT_LABELS) as Slot[];

/** How far the picture of each scene is, in the order of the video. */
export function listScenes(run: RunDetail) {
  return SLOTS.map((slot) => {
    const made = run.scenes.find((scene) => scene.slot === slot);
    return {
      slot,
      // The two closing scenes are the same in every video, so they are never made.
      status: made?.status,
      error: made?.error,
      costUsd: made?.cost_usd ?? 0,
      assetId: made?.asset_id ?? run.assets[slot] ?? undefined,
    };
  });
}
