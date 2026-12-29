import type { PlayerRef } from "@remotion/player";
import {
  createContext,
  use,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type ReactNode,
  type RefObject,
} from "react";

import {
  documentDuration,
  layerEnd,
  type Layer,
  type VideoDocument,
} from "@/features/video/document";
import type { Video } from "@/features/video/queries";

import { EditingSession, type SessionState } from "./editing-session";
import { clamp, replaceLayer } from "./edits";
import { useChat } from "./use-chat";

type Editor = SessionState & {
  session: EditingSession;
  selected: Layer | undefined;
  select: (id: string | null) => void;
  updateLayer: (layer: Layer) => void;
  player: RefObject<PlayerRef | null>;
  currentFrame: () => number;
  seek: (frame: number) => void;
  chat: ReturnType<typeof useChat>;
};

const EditorContext = createContext<Editor | null>(null);

export function useEditor() {
  const editor = use(EditorContext);
  if (!editor) throw new Error("useEditor needs an EditorProvider above it");
  return editor;
}

export function EditorProvider({
  video,
  children,
}: {
  video: Video;
  children: ReactNode;
}) {
  const [session] = useState(() => new EditingSession(video));
  const state = useSyncExternalStore(
    session.subscribe,
    session.getState,
    session.getState,
  );
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const player = useRef<PlayerRef>(null);
  const chat = useChat();
  useSaveOnLeave(session);

  const currentFrame = () => player.current?.getCurrentFrame() ?? 0;
  const seek = (frame: number) => {
    const last = documentDuration(session.getState().document) - 1;
    player.current?.seekTo(clamp(frame, 0, last));
  };
  const select = (id: string | null) => {
    setSelectedId(id);
    const layer = findLayer(session.getState().document, id);
    if (layer && !isVisibleAt(layer, currentFrame())) seek(layer.start);
  };

  return (
    <EditorContext
      value={{
        ...state,
        session,
        selected: findLayer(state.document, selectedId),
        select,
        updateLayer: (layer) =>
          session.edit((document) => replaceLayer(document, layer)),
        player,
        currentFrame,
        seek,
        chat,
      }}
    >
      {children}
    </EditorContext>
  );
}

export function isVisibleAt(layer: Layer, frame: number) {
  return frame >= layer.start && frame < layerEnd(layer);
}

function findLayer(document: VideoDocument, id: string | null) {
  return document.layers.find((layer) => layer.id === id);
}

function useSaveOnLeave(session: EditingSession) {
  useEffect(() => {
    const warn = (event: BeforeUnloadEvent) => {
      if (session.hasUnsavedChanges) event.preventDefault();
    };
    window.addEventListener("beforeunload", warn);
    return () => {
      window.removeEventListener("beforeunload", warn);
      if (session.hasUnsavedChanges) void session.flush();
    };
  }, [session]);
}

/** The frame on screen. Only small components should use it, because it changes 30 times a second. */
export function usePlayerFrame() {
  const { player } = useEditor();
  const [frame, setFrame] = useState(0);
  useEffect(() => {
    const current = player.current;
    if (!current) return;
    const update = (event: { detail: { frame: number } }) =>
      setFrame(event.detail.frame);
    current.addEventListener("frameupdate", update);
    current.addEventListener("seeked", update);
    return () => {
      current.removeEventListener("frameupdate", update);
      current.removeEventListener("seeked", update);
    };
  }, [player]);
  return frame;
}
