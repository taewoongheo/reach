import { loadVariableFont as loadInter } from "@remotion/google-fonts/Inter";
import { loadVariableFont as loadOswald } from "@remotion/google-fonts/Oswald";

import type { LayerOf } from "./document";

/** Load the font of a text layer. Remotion waits for it before it draws a frame. */
export function ensureFont({ font_family, italic }: LayerOf<"text">) {
  if (font_family === "Oswald") loadOswald("normal", { subsets: ["latin"] });
  else loadInter(italic ? "italic" : "normal", { subsets: ["latin"] });
}
