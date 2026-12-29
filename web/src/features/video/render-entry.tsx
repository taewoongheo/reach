import { Composition, registerRoot } from "remotion";

import { VideoComposition, type VideoCompositionProps } from "./composition";
import { COMPOSITION_ID, documentDuration } from "./document";

const NO_PROPS: VideoCompositionProps = {
  document: {
    width: 1080,
    height: 1920,
    fps: 30,
    background_color: "#FFFFFF",
    layers: [],
  },
  assetsUrl: "",
};

/** What the renderer opens. Size and length come from the document it is given. */
function RenderRoot() {
  return (
    <Composition
      id={COMPOSITION_ID}
      component={VideoComposition}
      defaultProps={NO_PROPS}
      calculateMetadata={({ props: { document } }) => ({
        width: document.width,
        height: document.height,
        fps: document.fps,
        durationInFrames: documentDuration(document),
      })}
    />
  );
}

registerRoot(RenderRoot);
