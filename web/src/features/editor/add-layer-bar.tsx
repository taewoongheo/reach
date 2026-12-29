import { useMutation } from "@tanstack/react-query";
import { Circle, ImagePlus, Square, Type } from "lucide-react";
import { useRef } from "react";

import { Button } from "@/components/ui/button";
import type { Layer, VideoDocument } from "@/features/video/document";
import { api, unwrap } from "@/lib/api-client";

import { useEditor } from "./editor-context";
import {
  addLayer,
  isFull,
  MAX_LAYERS,
  newMediaLayer,
  newShapeLayer,
  newTextLayer,
} from "./edits";

const ACCEPTED =
  "image/png,image/jpeg,image/webp,video/mp4,video/webm,audio/mpeg,audio/mp4,audio/wav";

/** New layers start at the frame on screen, in front of everything else. */
export function AddLayerBar() {
  const { document, session, select, currentFrame } = useEditor();
  const fileInput = useRef<HTMLInputElement>(null);
  const upload = useMutation({ mutationFn: uploadAsset });

  function add(create: (document: VideoDocument, start: number) => Layer) {
    const layer = create(session.getState().document, currentFrame());
    session.edit((document) => addLayer(document, layer));
    select(layer.id);
  }

  async function addFiles(files: File[]) {
    for (const file of files) {
      const asset = await upload.mutateAsync(file);
      add((document, start) => newMediaLayer(document, start, asset));
    }
  }

  if (isFull(document))
    return (
      <p className="text-muted-foreground border-b p-3 text-xs">
        요소는 {MAX_LAYERS}개까지 넣을 수 있습니다.
      </p>
    );
  return (
    <div className="space-y-2 border-b p-3">
      <div className="flex gap-1">
        <Button variant="outline" size="sm" onClick={() => add(newTextLayer)}>
          <Type /> 텍스트
        </Button>
        <Button
          variant="outline"
          size="icon-sm"
          aria-label="사각형 추가"
          onClick={() =>
            add((document, start) =>
              newShapeLayer(document, start, "rectangle"),
            )
          }
        >
          <Square />
        </Button>
        <Button
          variant="outline"
          size="icon-sm"
          aria-label="원 추가"
          onClick={() =>
            add((document, start) => newShapeLayer(document, start, "ellipse"))
          }
        >
          <Circle />
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={upload.isPending}
          onClick={() => fileInput.current?.click()}
        >
          <ImagePlus /> {upload.isPending ? "올리는 중" : "파일"}
        </Button>
      </div>
      <input
        ref={fileInput}
        type="file"
        hidden
        multiple
        accept={ACCEPTED}
        onChange={(event) => {
          const files = Array.from(event.target.files ?? []);
          // Choosing the same file again must count as a change.
          event.target.value = "";
          // The mutation keeps the error, which is shown below.
          addFiles(files).catch(() => {});
        }}
      />
      {upload.error && (
        <p role="alert" className="text-destructive text-xs">
          {upload.error.message}
        </p>
      )}
    </div>
  );
}

function uploadAsset(file: File) {
  const form = new FormData();
  form.set("file", file);
  return unwrap(
    api.POST("/assets", {
      // The API describes a file as a string. The form below is what is really sent.
      body: { file: file.name },
      bodySerializer: () => form,
    }),
  );
}
