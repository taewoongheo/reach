import { Copy, Link2, Sparkles, Trash2, Unlink2 } from "lucide-react";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { Layer, LayerOf } from "@/features/video/document";

import { useEditor } from "./editor-context";
import {
  isFull,
  moveInTime,
  removeLayer,
  setWordByWord,
  trimEnd,
  unlink,
} from "./edits";
import { copiesOf } from "./elements";
import { ColorField, Field, NumberField, SelectField } from "./fields";
import { useCopyLayer } from "./use-copy-layer";

const MAX_LENGTH = 7680;
const FIT_OPTIONS: ["cover" | "contain", string][] = [
  ["cover", "꽉 채우기"],
  ["contain", "전체 보이기"],
];

/** The settings of the selected layer, or of the video when nothing is selected. */
export function Inspector() {
  const { selected } = useEditor();
  // The key drops half-typed values when another layer is selected.
  return selected ? (
    <LayerSettings key={selected.id} layer={selected} />
  ) : (
    <VideoSettings />
  );
}

function VideoSettings() {
  const { document, session } = useEditor();
  return (
    <Group title="영상">
      <ColorField
        label="배경색"
        value={document.background_color}
        onChange={(background_color) =>
          session.edit((document) => ({ ...document, background_color }))
        }
      />
      <p className="text-muted-foreground text-xs">
        {document.width} × {document.height} · {document.fps}fps
      </p>
    </Group>
  );
}

function LayerSettings({ layer }: { layer: Layer }) {
  const { document, session, updateLayer, chat } = useEditor();
  const copyLayer = useCopyLayer();
  return (
    <>
      <Group title="요소">
        <Field label="이름">
          {(id) => (
            <Input
              id={id}
              className="h-8"
              maxLength={120}
              value={layer.name}
              // An empty name is refused by the server, so it isn't sent.
              onChange={(event) =>
                event.target.value &&
                updateLayer({ ...layer, name: event.target.value })
              }
            />
          )}
        </Field>
        <LinkedCopies layer={layer} />
        <div className="flex flex-wrap gap-1">
          <Button
            variant="outline"
            size="sm"
            title="모양이 함께 바뀌는 복제본 (⌘D)"
            disabled={isFull(document)}
            onClick={() => copyLayer(layer, { linked: true })}
          >
            <Link2 /> 복제
          </Button>
          <Button
            variant="outline"
            size="sm"
            title="서로 상관없는 복제본 (⇧⌘D)"
            disabled={isFull(document)}
            onClick={() => copyLayer(layer, { linked: false })}
          >
            <Copy /> 따로 복제
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() =>
              session.edit((document) => removeLayer(document, layer.id))
            }
          >
            <Trash2 /> 지우기
          </Button>
          <Button
            variant="outline"
            size="sm"
            title="요소를 우클릭해도 열립니다"
            onClick={(event) =>
              chat.open({ x: event.clientX, y: event.clientY }, layer.id)
            }
          >
            <Sparkles /> AI 편집
          </Button>
        </div>
      </Group>
      <KindSettings layer={layer} />
      {layer.kind !== "audio" && <BoxSettings layer={layer} />}
      <TimeSettings layer={layer} />
    </>
  );
}

/** Says that other layers change with this one, and lets it leave them. */
function LinkedCopies({ layer }: { layer: Layer }) {
  const { document, session } = useEditor();
  const count = copiesOf(document, layer).length;
  if (count === 0) return null;
  return (
    <div className="bg-muted/60 space-y-2 rounded-lg p-3 text-xs">
      <p>
        <span className="font-semibold">같은 요소 {count}개</span>도 색, 글꼴,
        크기가 함께 바뀝니다. 위치, 시간, 글 내용은 따로입니다.
      </p>
      <Button
        variant="outline"
        size="sm"
        onClick={() => session.edit((document) => unlink(document, layer.id))}
      >
        <Unlink2 /> 이것만 따로 바꾸기
      </Button>
    </div>
  );
}

function KindSettings({ layer }: { layer: Layer }) {
  switch (layer.kind) {
    case "text":
      return <TextSettings layer={layer} />;
    case "shape":
      return <ShapeSettings layer={layer} />;
    case "image":
      return <ImageSettings layer={layer} />;
    case "video":
    case "audio":
      return <MediaSettings layer={layer} />;
  }
}

function TextSettings({ layer }: { layer: LayerOf<"text"> }) {
  const { updateLayer } = useEditor();
  const set = (change: Partial<typeof layer>) =>
    updateLayer({ ...layer, ...change });
  return (
    <Group title="텍스트">
      <Field label="내용">
        {(id) => (
          <Textarea
            id={id}
            maxLength={10_000}
            value={layer.text}
            onChange={(event) => set({ text: event.target.value })}
          />
        )}
      </Field>
      <Pair>
        <SelectField
          label="글꼴"
          value={layer.font_family}
          options={[
            ["Inter", "Inter"],
            ["Oswald", "Oswald"],
          ]}
          onChange={(font_family) => set({ font_family })}
        />
        <SelectField
          label="정렬"
          value={layer.align}
          options={[
            ["left", "왼쪽"],
            ["center", "가운데"],
            ["right", "오른쪽"],
          ]}
          onChange={(align) => set({ align })}
        />
        <NumberField
          label="크기"
          value={layer.font_size}
          min={8}
          max={400}
          onChange={(font_size) => set({ font_size })}
        />
        <NumberField
          label="굵기"
          value={layer.font_weight}
          min={100}
          max={900}
          step={100}
          onChange={(font_weight) =>
            set({ font_weight: Math.round(font_weight) })
          }
        />
        <NumberField
          label="줄 높이"
          value={layer.line_height}
          min={0.5}
          max={3}
          step={0.05}
          onChange={(line_height) => set({ line_height })}
        />
        <ColorField
          label="글자색"
          value={layer.color}
          onChange={(color) => set({ color })}
        />
        <ColorField
          label="바탕색"
          value={layer.background_color}
          onChange={(background_color) => set({ background_color })}
        />
        <NumberField
          label="바탕 불투명도 (%)"
          value={layer.background_opacity * 100}
          min={0}
          max={100}
          onChange={(percent) => set({ background_opacity: percent / 100 })}
        />
        <SelectField
          label="보이는 방식"
          value={layer.word_starts.length > 0 ? "words" : "all"}
          options={[
            ["all", "한 번에"],
            ["words", "한 단어씩"],
          ]}
          onChange={(way) => updateLayer(setWordByWord(layer, way === "words"))}
        />
      </Pair>
    </Group>
  );
}

function ShapeSettings({ layer }: { layer: LayerOf<"shape"> }) {
  const { updateLayer } = useEditor();
  const set = (change: Partial<typeof layer>) =>
    updateLayer({ ...layer, ...change });
  return (
    <Group title="도형">
      <Pair>
        <SelectField
          label="모양"
          value={layer.shape}
          options={[
            ["rectangle", "사각형"],
            ["ellipse", "원"],
            ["triangle", "삼각형"],
            ["line", "선"],
          ]}
          onChange={(shape) => set({ shape })}
        />
        <NumberField
          label="둥근 모서리"
          value={layer.border_radius}
          min={0}
          max={100}
          onChange={(border_radius) => set({ border_radius })}
        />
        <ColorField
          label="색"
          value={layer.color}
          onChange={(color) => set({ color })}
        />
        <ColorField
          label="테두리 색"
          value={layer.stroke_color}
          onChange={(stroke_color) => set({ stroke_color })}
        />
        <NumberField
          label="테두리 두께"
          value={layer.stroke_width}
          min={0}
          max={100}
          onChange={(stroke_width) => set({ stroke_width })}
        />
      </Pair>
    </Group>
  );
}

function ImageSettings({ layer }: { layer: LayerOf<"image"> }) {
  const { updateLayer } = useEditor();
  return (
    <Group title="이미지">
      <SelectField
        label="맞춤"
        value={layer.fit}
        options={FIT_OPTIONS}
        onChange={(fit) => updateLayer({ ...layer, fit })}
      />
    </Group>
  );
}

function MediaSettings({ layer }: { layer: LayerOf<"video" | "audio"> }) {
  const { document, updateLayer } = useEditor();
  // A layer that loops can be longer than its file, so it may start at any frame of it.
  const lastStart = layer.loop
    ? layer.source_frames - 1
    : layer.source_frames - layer.duration;
  return (
    <Group title={layer.kind === "video" ? "영상 파일" : "소리 파일"}>
      <Pair>
        <NumberField
          label="음량 (%)"
          value={layer.volume * 100}
          min={0}
          max={100}
          onChange={(percent) =>
            updateLayer({ ...layer, volume: percent / 100 })
          }
        />
        <NumberField
          label="파일에서 시작 (초)"
          value={layer.trim_start / document.fps}
          min={0}
          max={lastStart / document.fps}
          step={0.1}
          onChange={(seconds) =>
            updateLayer({
              ...layer,
              trim_start: Math.round(seconds * document.fps),
            })
          }
        />
      </Pair>
      {layer.kind === "video" && (
        <SelectField
          label="맞춤"
          value={layer.fit}
          options={FIT_OPTIONS}
          onChange={(fit) => updateLayer({ ...layer, fit })}
        />
      )}
    </Group>
  );
}

function BoxSettings({ layer }: { layer: Layer }) {
  const { updateLayer } = useEditor();
  const set = (change: Partial<Layer>) =>
    updateLayer({ ...layer, ...change } as Layer);
  return (
    <Group title="위치와 크기">
      <Pair>
        <NumberField
          label="X"
          value={layer.x}
          min={-MAX_LENGTH}
          max={MAX_LENGTH}
          onChange={(x) => set({ x })}
        />
        <NumberField
          label="Y"
          value={layer.y}
          min={-MAX_LENGTH}
          max={MAX_LENGTH}
          onChange={(y) => set({ y })}
        />
        <NumberField
          label="너비"
          value={layer.width}
          min={1}
          max={MAX_LENGTH}
          onChange={(width) => set({ width })}
        />
        <NumberField
          label="높이"
          value={layer.height}
          min={1}
          max={MAX_LENGTH}
          onChange={(height) => set({ height })}
        />
        <NumberField
          label="회전 (°)"
          value={layer.rotation}
          min={-360}
          max={360}
          onChange={(rotation) => set({ rotation })}
        />
        <NumberField
          label="불투명도 (%)"
          value={layer.opacity * 100}
          min={0}
          max={100}
          onChange={(percent) => set({ opacity: percent / 100 })}
        />
      </Pair>
    </Group>
  );
}

function TimeSettings({ layer }: { layer: Layer }) {
  const { document, updateLayer } = useEditor();
  const { fps } = document;
  const longest = 3600;
  return (
    <Group title="시간">
      <Pair>
        <NumberField
          label="시작 (초)"
          value={layer.start / fps}
          min={0}
          max={longest}
          step={0.1}
          onChange={(seconds) =>
            updateLayer(
              moveInTime(layer, Math.round(seconds * fps) - layer.start),
            )
          }
        />
        <NumberField
          label="길이 (초)"
          value={layer.duration / fps}
          min={1 / fps}
          max={longest}
          step={0.1}
          onChange={(seconds) =>
            updateLayer(
              trimEnd(layer, Math.round(seconds * fps) - layer.duration),
            )
          }
        />
        {layer.kind === "text" && (
          <NumberField
            label="서서히 나타나기 (초)"
            value={layer.fade_in / fps}
            min={0}
            max={10}
            step={0.1}
            onChange={(seconds) =>
              updateLayer({ ...layer, fade_in: Math.round(seconds * fps) })
            }
          />
        )}
      </Pair>
    </Group>
  );
}

function Group({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3 border-b p-4">
      <h2 className="text-sm font-semibold">{title}</h2>
      {children}
    </section>
  );
}

function Pair({ children }: { children: ReactNode }) {
  return <div className="grid grid-cols-2 gap-3">{children}</div>;
}
