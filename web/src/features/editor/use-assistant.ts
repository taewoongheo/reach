import { useRef, useState } from "react";

import { api, unwrap, type Schemas } from "@/lib/api-client";
import { readEvents } from "@/lib/event-stream";

import { useEditor } from "./editor-context";

type AssistantEvent =
  | Schemas["TextWritten"]
  | Schemas["ToolUsed"]
  | Schemas["Finished"]
  | Schemas["Failed"];

export type ChatMessage = {
  role: "user" | "assistant";
  text: string;
  /** The tools used so far, in order. */
  tools: string[];
  problem?: string;
};

const MAX_HISTORY = 20; // The same limit as in server/app/assistant/service.py

/** A conversation with the assistant about the open video. It lasts as long as the page. */
export function useAssistant() {
  const { session, selected, currentFrame } = useEditor();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [running, setRunning] = useState<AbortController | null>(null);
  // Unlike `running`, this is already set when the user presses Enter twice quickly.
  const busy = useRef(false);

  function updateAnswer(change: (answer: ChatMessage) => ChatMessage) {
    setMessages((messages) => [
      ...messages.slice(0, -1),
      change(messages[messages.length - 1]),
    ]);
  }

  function show(event: AssistantEvent) {
    updateAnswer((answer) => {
      switch (event.type) {
        case "text":
          return { ...answer, text: answer.text + event.text };
        case "tool":
          return { ...answer, tools: [...answer.tools, event.name] };
        case "failed":
          return { ...answer, problem: event.message };
        case "finished":
          return answer;
      }
    });
  }

  async function ask(message: string, version: number, signal: AbortSignal) {
    const stream = await unwrap(
      api.POST("/videos/{id}/assistant", {
        params: { path: { id: session.getState().saved.id } },
        body: {
          version,
          message,
          history: messages
            .filter(({ text }) => text)
            .slice(-MAX_HISTORY)
            .map(({ role, text }) => ({ role, text })),
          frame: currentFrame(),
          selected_layer_id: selected?.id ?? null,
        },
        parseAs: "stream",
        signal,
      }),
    );
    for await (const event of readEvents<AssistantEvent>(
      stream as ReadableStream<Uint8Array>,
    ))
      show(event);
  }

  async function send(message: string) {
    if (busy.current) return;
    busy.current = true;
    const controller = new AbortController();
    setRunning(controller);
    setMessages((messages) => [
      ...messages,
      { role: "user", text: message, tools: [] },
      { role: "assistant", text: "", tools: [] },
    ]);
    await session.handOver(async (version) => {
      try {
        await ask(message, version, controller.signal);
      } catch (error) {
        updateAnswer((answer) =>
          controller.signal.aborted
            ? // As an answer, so the assistant also knows that this was never done.
              { ...answer, text: "멈췄습니다. 바뀐 것은 없습니다." }
            : {
                ...answer,
                problem: error instanceof Error ? error.message : String(error),
              },
        );
      }
    });
    busy.current = false;
    setRunning(null);
  }

  return {
    messages,
    send,
    isRunning: running !== null,
    stop: () => running?.abort(),
  };
}
