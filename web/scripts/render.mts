/**
 * Draws a video document. The Python server starts this program:
 *
 *   node --import tsx scripts/render.mts request.json
 *
 * It prints {"progress": 0.4} lines, and exits with an error code when it fails.
 */
import { bundle } from "@remotion/bundler";
import {
  openBrowser,
  renderMedia,
  renderStill,
  selectComposition,
} from "@remotion/renderer";
import { readFile } from "node:fs/promises";
import path from "node:path";

import type { VideoCompositionProps } from "../src/features/video/composition";
import {
  COMPOSITION_ID,
  type VideoDocument,
} from "../src/features/video/document";

type RenderRequest = {
  document: VideoDocument;
  assets_url: string;
  /** Where to write the mp4. */
  video?: string;
  /** Or: single frames to write as PNG files. */
  stills?: { frame: number; output: string }[];
  scale?: number;
};

const WEB = path.resolve(import.meta.dirname, "..");

function report(progress: number) {
  console.log(JSON.stringify({ progress }));
}

async function main(requestFile: string) {
  const request: RenderRequest = JSON.parse(
    await readFile(requestFile, "utf8"),
  );
  const inputProps: VideoCompositionProps = {
    document: request.document,
    assetsUrl: request.assets_url,
  };

  // Remotion opens a web page, so the React code is first packed into one.
  const serveUrl = await bundle({
    entryPoint: path.join(WEB, "src/features/video/render-entry.tsx"),
    publicDir: null,
    webpackOverride: (config) => ({
      ...config,
      resolve: {
        ...config.resolve,
        alias: { ...config.resolve?.alias, "@": path.join(WEB, "src") },
      },
    }),
  });

  const browser = await openBrowser("chrome");
  const shared = { serveUrl, inputProps, puppeteerInstance: browser };
  try {
    const composition = await selectComposition({
      ...shared,
      id: COMPOSITION_ID,
    });
    for (const { frame, output } of request.stills ?? [])
      await renderStill({
        ...shared,
        composition,
        frame,
        output,
        imageFormat: "png",
        scale: request.scale,
      });
    if (request.video)
      await renderMedia({
        ...shared,
        composition,
        codec: "h264",
        outputLocation: request.video,
        onProgress: ({ progress }) => report(progress),
      });
  } finally {
    await browser.close({ silent: true });
  }
}

await main(process.argv[2]);
