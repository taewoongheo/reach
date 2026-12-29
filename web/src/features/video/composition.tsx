import type { ComponentProps, CSSProperties } from "react";
import {
  AbsoluteFill,
  getRemotionEnvironment,
  Html5Audio,
  Html5Video,
  Img,
  interpolate,
  Loop,
  OffthreadVideo,
  Sequence,
  useCurrentFrame,
} from "remotion";

import {
  splitWords,
  type Layer,
  type LayerOf,
  type VideoDocument,
} from "./document";
import { ensureFont } from "./fonts";

export type VideoCompositionProps = {
  document: VideoDocument;
  /** Where the files of the layers are, such as http://localhost:8000/assets */
  assetsUrl: string;
};

/** Draws a document. The editor's preview and the renderer both use this, so they look the same. */
export function VideoComposition({
  document,
  assetsUrl,
}: VideoCompositionProps) {
  return (
    <AbsoluteFill
      style={{ backgroundColor: document.background_color, overflow: "hidden" }}
    >
      {document.layers.map((layer) => (
        <Sequence
          key={layer.id}
          name={layer.name}
          from={layer.start}
          durationInFrames={layer.duration}
          layout="none"
        >
          <LayerView layer={layer} assetsUrl={assetsUrl} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
}

function LayerView({ layer, assetsUrl }: { layer: Layer; assetsUrl: string }) {
  switch (layer.kind) {
    case "video":
      return (
        <VideoView layer={layer} src={fileUrl(assetsUrl, layer.asset_id)} />
      );
    case "audio":
      return (
        <AudioView layer={layer} src={fileUrl(assetsUrl, layer.asset_id)} />
      );
    case "image":
      return (
        <Img
          src={fileUrl(assetsUrl, layer.asset_id)}
          style={{ ...boxStyle(layer), objectFit: layer.fit }}
        />
      );
    case "text":
      return <TextView layer={layer} />;
    case "shape":
      return <ShapeView layer={layer} />;
  }
}

function fileUrl(assetsUrl: string, assetId: string) {
  return `${assetsUrl}/${assetId}/file`;
}

function boxStyle(layer: Layer): CSSProperties {
  return {
    position: "absolute",
    left: layer.x,
    top: layer.y,
    width: layer.width,
    height: layer.height,
    transform: `rotate(${layer.rotation}deg)`,
    opacity: layer.opacity,
    overflow: "hidden",
  };
}

function VideoView({ layer, src }: { layer: LayerOf<"video">; src: string }) {
  const Video = getRemotionEnvironment().isRendering ? ExactVideo : Html5Video;
  return (
    <div style={boxStyle(layer)}>
      <Looped layer={layer}>
        <Video
          src={src}
          trimBefore={layer.trim_start}
          volume={layer.volume}
          style={{
            width: "100%",
            height: "100%",
            objectFit: layer.fit,
            objectPosition: `${layer.crop_x}% ${layer.crop_y}%`,
          }}
        />
      </Looped>
    </div>
  );
}

/**
 * The renderer takes exact frames out of the file, where a browser can only play it. Without
 * `transparent` the see-through parts of a WebM would be filled.
 */
function ExactVideo(props: ComponentProps<typeof OffthreadVideo>) {
  return <OffthreadVideo transparent {...props} />;
}

function AudioView({ layer, src }: { layer: LayerOf<"audio">; src: string }) {
  return (
    <Looped layer={layer}>
      <Html5Audio
        src={src}
        trimBefore={layer.trim_start}
        volume={layer.volume}
      />
    </Looped>
  );
}

function Looped({
  layer,
  children,
}: {
  layer: LayerOf<"video" | "audio">;
  children: React.ReactNode;
}) {
  if (!layer.loop) return children;
  return (
    <Loop durationInFrames={layer.source_frames - layer.trim_start}>
      {children}
    </Loop>
  );
}

function TextView({ layer }: { layer: LayerOf<"text"> }) {
  const frame = useCurrentFrame();
  ensureFont(layer);

  const visible =
    layer.fade_in > 0
      ? interpolate(frame, [0, layer.fade_in], [0, 1], {
          extrapolateRight: "clamp",
        })
      : 1;
  return (
    <div
      style={{
        ...boxStyle(layer),
        opacity: layer.opacity * visible,
        boxSizing: "border-box",
        padding: `${layer.padding_y}px ${layer.padding_x}px`,
        borderRadius: layer.border_radius,
        backgroundColor: `color-mix(in srgb, ${layer.background_color} ${layer.background_opacity * 100}%, transparent)`,
        color: layer.color,
        fontFamily: layer.font_family,
        fontSize: layer.font_size,
        fontWeight: layer.font_weight,
        fontStyle: layer.italic ? "italic" : "normal",
        lineHeight: layer.line_height,
        textAlign: layer.align,
        whiteSpace: "pre-wrap",
        overflowWrap: "break-word",
      }}
    >
      {textAt(layer, frame)}
    </div>
  );
}

/** The word that is said at this frame, or all of the text when it isn't shown word by word. */
function textAt({ text, word_starts: starts }: LayerOf<"text">, frame: number) {
  if (starts.length === 0) return text;
  const words = splitWords(text);
  const index = starts.findLastIndex((start) => start <= frame);
  // The last start is for all words that are left, in case someone made the text longer.
  if (index === starts.length - 1) return words.slice(index).join(" ");
  return words[index];
}

function ShapeView({ layer }: { layer: LayerOf<"shape"> }) {
  return (
    <svg style={boxStyle(layer)} viewBox={`0 0 ${layer.width} ${layer.height}`}>
      <ShapePath layer={layer} />
    </svg>
  );
}

function ShapePath({ layer }: { layer: LayerOf<"shape"> }) {
  const { width, height, stroke_width: stroke } = layer;
  const paint = {
    fill: layer.color,
    stroke: layer.stroke_color,
    strokeWidth: stroke,
  };
  // Half of a stroke lies outside the line it follows, so the shape is drawn that much smaller.
  const innerWidth = Math.max(0, width - stroke);
  const innerHeight = Math.max(0, height - stroke);

  switch (layer.shape) {
    case "ellipse":
      return (
        <ellipse
          cx={width / 2}
          cy={height / 2}
          rx={innerWidth / 2}
          ry={innerHeight / 2}
          {...paint}
        />
      );
    case "triangle":
      return (
        <polygon
          points={`${width / 2},${stroke} ${width - stroke},${height - stroke} ${stroke},${height - stroke}`}
          {...paint}
        />
      );
    case "line":
      return (
        <line
          x1={0}
          y1={height / 2}
          x2={width}
          y2={height / 2}
          stroke={layer.color}
          strokeWidth={Math.max(1, stroke)}
        />
      );
    case "rectangle":
      return (
        <rect
          x={stroke / 2}
          y={stroke / 2}
          width={innerWidth}
          height={innerHeight}
          rx={layer.border_radius}
          {...paint}
        />
      );
  }
}
