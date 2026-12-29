import {
  closestCenter,
  DndContext,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import {
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { cn } from "cn";
import { Link2 } from "lucide-react";
import { useId } from "react";

import type { Layer } from "@/features/video/document";

import { useEditor } from "./editor-context";
import { reorderLayer } from "./edits";
import { copiesOf } from "./elements";

export const KIND_LABELS: Record<Layer["kind"], string> = {
  text: "텍스트",
  image: "이미지",
  video: "영상",
  audio: "소리",
  shape: "도형",
};

/** The layers from front to back. Dragging one changes what covers what. */
export function LayerList() {
  const { document, session, select } = useEditor();
  const id = useId();
  const sensors = useSensors(
    // A click selects. Only a real move starts a drag.
    useSensor(PointerSensor, { activationConstraint: { distance: 6 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    }),
  );
  const frontToBack = document.layers.toReversed();

  return (
    <DndContext
      id={id}
      sensors={sensors}
      collisionDetection={closestCenter}
      onDragStart={({ active }) => select(String(active.id))}
      onDragEnd={({ active, over }) => {
        if (over && over.id !== active.id)
          session.edit((document) =>
            reorderLayer(document, String(active.id), String(over.id)),
          );
      }}
    >
      <SortableContext
        items={frontToBack.map((layer) => layer.id)}
        strategy={verticalListSortingStrategy}
      >
        <ul className="min-h-0 flex-1 space-y-1 overflow-y-auto p-3">
          {frontToBack.map((layer) => (
            <LayerItem key={layer.id} layer={layer} />
          ))}
        </ul>
      </SortableContext>
    </DndContext>
  );
}

function LayerItem({ layer }: { layer: Layer }) {
  const { document, selected, select, chat } = useEditor();
  const {
    setNodeRef,
    transform,
    transition,
    isDragging,
    attributes,
    listeners,
  } = useSortable({ id: layer.id });
  return (
    <li
      ref={setNodeRef}
      style={{
        transform: CSS.Transform.toString(transform),
        transition,
      }}
      className={cn(isDragging && "relative z-10 opacity-70")}
    >
      <button
        type="button"
        {...attributes}
        {...listeners}
        aria-pressed={layer.id === selected?.id}
        onClick={() => select(layer.id)}
        onContextMenu={(event) => {
          event.preventDefault();
          chat.open({ x: event.clientX, y: event.clientY }, layer.id);
        }}
        className={cn(
          "flex w-full touch-none items-center gap-2 rounded-md border px-2.5 py-1.5 text-left text-xs",
          layer.id === selected?.id
            ? "border-foreground bg-muted"
            : "bg-background hover:bg-muted/50",
          chat.place && chat.targets.includes(layer.id) && "border-orange-500",
        )}
      >
        <span className="min-w-0 flex-1 truncate font-medium">
          {layer.name}
        </span>
        {copiesOf(document, layer).length > 0 && (
          <Link2
            className="text-muted-foreground size-3.5 shrink-0"
            aria-label="함께 바뀌는 요소"
          />
        )}
        <span className="text-muted-foreground shrink-0">
          {KIND_LABELS[layer.kind]}
        </span>
      </button>
    </li>
  );
}
