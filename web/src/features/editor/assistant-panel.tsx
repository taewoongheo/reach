import { ArrowUp, Check, Square } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";

import { useEditor } from "./editor-context";
import type { ChatMessage, useAssistant } from "./use-assistant";

const TOOL_LABELS: Record<string, string> = {
  read_layers: "요소 읽기",
  edit_video: "편집",
  preview_frames: "화면 확인",
};

export function AssistantPanel({
  assistant,
}: {
  assistant: ReturnType<typeof useAssistant>;
}) {
  const { messages, isRunning } = assistant;
  const end = useRef<HTMLDivElement>(null);
  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-3 text-sm">
        {messages.length === 0 && (
          <p className="text-muted-foreground text-xs leading-relaxed">
            바꾸고 싶은 것을 말해 보세요. 요소를 선택하고 &ldquo;이거&rdquo;라고
            해도 됩니다. 한 번 부탁한 일은 되돌리기 한 번으로 취소됩니다.
          </p>
        )}
        {messages.map((message, index) => (
          <Message
            key={index}
            message={message}
            isWriting={isRunning && index === messages.length - 1}
          />
        ))}
        <div ref={end} />
      </div>
      <MessageForm assistant={assistant} />
    </div>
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
}: {
  assistant: ReturnType<typeof useAssistant>;
}) {
  const { selected } = useEditor();
  const [draft, setDraft] = useState("");

  function send() {
    const message = draft.trim();
    if (!message || assistant.isRunning) return;
    setDraft("");
    void assistant.send(message);
  }

  return (
    <form
      className="space-y-2 border-t p-3"
      onSubmit={(event) => {
        event.preventDefault();
        send();
      }}
    >
      <Textarea
        aria-label="AI에게 할 말"
        placeholder="Day 1 자막을 더 크게 해 줘"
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
        <span className="text-muted-foreground min-w-0 flex-1 truncate text-xs">
          {selected ? `선택: ${selected.name}` : "선택한 요소 없음"}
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
