/** Read the events of a `text/event-stream` answer as they arrive. Each one is a JSON value. */
export async function* readEvents<Event>(
  stream: ReadableStream<Uint8Array>,
): AsyncGenerator<Event> {
  const reader = stream
    .pipeThrough(new TextDecoderStream() as ReadableWritablePair)
    .getReader();
  let unread = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    unread += value;
    // A blank line ends an event. What comes after the last one is not complete yet.
    const blocks = unread.split("\n\n");
    unread = blocks.pop() ?? "";
    for (const block of blocks) {
      const data = block
        .split("\n")
        .filter((line) => line.startsWith("data:"))
        .map((line) => line.slice("data:".length))
        .join("\n");
      // A block without data only keeps the connection open.
      if (data) yield JSON.parse(data);
    }
  }
}
