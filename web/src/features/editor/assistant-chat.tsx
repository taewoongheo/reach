import { Menu } from "@base-ui/react/menu";
import { ArrowUp, Check, Plus, Square, X } from "lucide-react";
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type RefObject,
} from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

import { isVisibleAt, useEditor } from "./editor-context";
import { followPointer } from "./follow-pointer";
import { KIND_LABELS } from "./layer-list";
import type { ChatMessage, useAssistant } from "./use-assistant";
import type { Point } from "./use-chat";

const TOOL_LABELS: Record<string, string> = {
  read_layers: "요소 읽기",
  edit_video: "편집",
  preview_frames: "화면 확인",
};
const WIDTH = 340;
const MARGIN = 12;

type Assistant = ReturnType<typeof useAssistant>;

/** A small window at the place of the right click. Drag its top to see what is under it. */
export function AssistantChat({
  place,
  assistant,
}: {
  place: Point;
  assistant: Assistant;
}) {
  const { moved, drag, input, close } = useEditor().chat;
  const { messages, isRunning } = assistant;
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  return (
    <section
      role="dialog"
      aria-label="AI 편집"
      // A click anywhere in it keeps the focus here, so Escape still works.
      tabIndex={-1}
      onKeyDown={(event) => {
        // It stays open while the assistant works, because the button to stop it is in here.
        if (
          event.key === "Escape" &&
          !event.nativeEvent.isComposing &&
          !isRunning
        )
          close();
      }}
      style={{
        ...besides(place),
        width: WIDTH,
        translate: `${moved.x}px ${moved.y}px`,
      }}
      className="bg-background animate-in fade-in zoom-in-95 fixed z-50 flex flex-col overflow-hidden rounded-2xl border shadow-xl duration-150 outline-none motion-reduce:animate-none"
    >
      <header
        className="flex shrink-0 cursor-grab touch-none items-center justify-between py-2 pr-2 pl-4 active:cursor-grabbing"
        onPointerDown={(event) =>
          followPointer(event, (dx, dy) =>
            drag({ x: moved.x + dx, y: moved.y + dy }),
          )
        }
      >
        <h2 className="text-sm font-semibold">AI 편집</h2>
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label="닫기"
          disabled={isRunning}
          // Or the press would start a drag of the window.
          onPointerDown={(event) => event.stopPropagation()}
          onClick={close}
        >
          <X />
        </Button>
      </header>
      {messages.length > 0 && (
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto px-4 pb-3 text-sm">
          {messages.map((message, index) => (
            <Message
              key={index}
              message={message}
              isWriting={isRunning && index === messages.length - 1}
            />
          ))}
          <div ref={end} />
        </div>
      )}
      <MessageForm assistant={assistant} input={input} />
    </section>
  );
}

/** Next to a point. It grows away from the closer edge of the screen, so it always fits. */
function besides({ x, y }: Point): CSSProperties {
  const left = Math.min(x + MARGIN, window.innerWidth - WIDTH - MARGIN);
  const below = window.innerHeight - y;
  const room = Math.max(y, below) - MARGIN * 2;
  return {
    left,
    maxHeight: Math.min(460, room),
    ...(below > y ? { top: y + MARGIN } : { bottom: below + MARGIN }),
  };
}

/** The layers the next message is about. */
function Targets() {
  const { document, chat } = useEditor();
  const layers = document.layers.filter(({ id }) => chat.targets.includes(id));
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      {layers.map(({ id, name }) => (
        <span
          key={id}
          className="flex h-6 max-w-full items-center gap-1 rounded-full bg-orange-100 pr-1 pl-2.5 text-xs text-orange-950"
        >
          <span className="truncate">{name}</span>
          <button
            type="button"
            aria-label={`${name} 빼기`}
            onClick={() => chat.toggle(id)}
            className="cursor-pointer rounded-full p-0.5 hover:bg-orange-200"
          >
            <X className="size-3" />
          </button>
        </span>
      ))}
      <TargetMenu isEmpty={layers.length === 0} />
    </div>
  );
}

/** Choose among the layers on screen, also the ones that lie under another and can't be clicked. */
function TargetMenu({ isEmpty }: { isEmpty: boolean }) {
  const { document, chat, currentFrame } = useEditor();
  const [open, setOpen] = useState(false);
  const visible = open
    ? document.layers.filter((layer) => isVisibleAt(layer, currentFrame()))
    : [];
  return (
    <Menu.Root open={open} onOpenChange={setOpen}>
      <Menu.Trigger className="hover:bg-muted text-muted-foreground flex h-6 cursor-pointer items-center gap-1 rounded-full border border-dashed px-2 text-xs">
        <Plus className="size-3" /> {isEmpty ? "요소 지정" : "더 지정"}
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner className="z-50" align="start" sideOffset={4}>
          <Menu.Popup className="bg-background max-h-64 w-64 overflow-y-auto rounded-xl border p-1 text-xs shadow-lg outline-none">
            {visible.toReversed().map(({ id, name, kind }) => (
              <Menu.CheckboxItem
                key={id}
                checked={chat.targets.includes(id)}
                onCheckedChange={() => chat.toggle(id)}
                className="data-highlighted:bg-muted flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1.5 outline-none"
              >
                <span className="grid size-3.5 place-items-center">
                  <Menu.CheckboxItemIndicator>
                    <Check className="size-3.5" />
                  </Menu.CheckboxItemIndicator>
                </span>
                <span className="min-w-0 flex-1 truncate">{name}</span>
                <span className="text-muted-foreground">
                  {KIND_LABELS[kind]}
                </span>
              </Menu.CheckboxItem>
            ))}
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}

function Message({
  message,
  isWriting,
}: {
  message: ChatMessage;
  isWriting: boolean;
}) {
  if (message.role === "user")
    return (
      <p className="bg-muted ml-6 rounded-lg px-3 py-2 whitespace-pre-wrap">
        {message.text}
      </p>
    );
  return (
    <div aria-live="polite" className="space-y-2">
      {message.tools.length > 0 && (
        <ul className="text-muted-foreground space-y-0.5 text-xs">
          {message.tools.map((name, index) => (
            <li key={index} className="flex items-center gap-1">
              <Check className="size-3" /> {TOOL_LABELS[name] ?? name}
            </li>
          ))}
        </ul>
      )}
      {message.text && (
        <p className="leading-relaxed whitespace-pre-wrap">{message.text}</p>
      )}
      {message.problem && (
        <p role="alert" className="text-destructive">
          {message.problem}
        </p>
      )}
      {isWriting && (
        <p className="text-muted-foreground animate-pulse text-xs">
          작업하는 중…
        </p>
      )}
    </div>
  );
}

function MessageForm({
  assistant,
  input,
}: {
  assistant: Assistant;
  input: RefObject<HTMLTextAreaElement | null>;
}) {
  const [draft, setDraft] = useState("");

  function send() {
    const message = draft.trim();
    if (!message || assistant.isRunning) return;
    setDraft("");
    void assistant.send(message);
  }

  return (
    <form
      className="shrink-0 space-y-2 px-3 pb-3"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <Targets />
      <Textarea
        ref={input}
        autoFocus
        aria-label="AI에게 할 말"
        placeholder="이걸 어떻게 바꿀까요?"
        className="max-h-40 text-sm"
        maxLength={4000}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onKeyDown={(event) => {
          // While a Korean letter is being composed, Enter only finishes the letter.
          if (
            event.key === "Enter" &&
            !event.shiftKey &&
            !event.nativeEvent.isComposing
          ) {
            event.preventDefault();
            send();
          }
        }}
      />
      <div className="flex items-center gap-2">
        <span className="text-muted-foreground flex-1 text-xs">
          되돌리기 한 번으로 취소됩니다.
        </span>
        {assistant.isRunning ? (
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={assistant.stop}
          >
            <Square /> 멈추기
          </Button>
        ) : (
          <Button size="sm" disabled={!draft.trim()}>
            <ArrowUp /> 보내기
          </Button>
        )}
      </div>
    </form>
  );
}
