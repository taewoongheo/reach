import type { VideoDocument } from "@/features/video/document";
import { fetchVideo, type Video } from "@/features/video/queries";
import { api, ApiError, unwrap } from "@/lib/api-client";

const SAVE_AFTER_MS = 800;

export type SessionState = {
  /** What the screen shows. */
  document: VideoDocument;
  /** What the server has. Its document is the same object once everything is saved. */
  saved: Video;
  /** An undo, a redo, a reload, or the assistant is about to replace the document. */
  replacing: boolean;
  problem: { message: string; conflict: boolean } | null;
};

/**
 * One video that is being edited. Changes show at once and are saved a moment later, so a drag
 * becomes one step of the history and not a hundred.
 */
export class EditingSession {
  #state: SessionState;
  #listeners = new Set<() => void>();
  #timer: ReturnType<typeof setTimeout> | undefined;
  #lastCall: Promise<unknown> = Promise.resolve();
  #replacements = 0;

  constructor(video: Video) {
    this.#state = {
      document: video.document,
      saved: video,
      replacing: false,
      problem: null,
    };
  }

  // useSyncExternalStore calls these two without the object they belong to.
  subscribe = (listener: () => void) => {
    this.#listeners.add(listener);
    return () => {
      this.#listeners.delete(listener);
    };
  };
  getState = () => this.#state;

  get hasUnsavedChanges() {
    return this.#state.document !== this.#state.saved.document;
  }

  edit(change: (document: VideoDocument) => VideoDocument) {
    if (this.#state.replacing) {
      // An upload can end while the assistant works. What it adds belongs on the new document.
      void this.#lastCall.then(() => this.edit(change));
      return;
    }
    this.#set({ document: change(this.#state.document) });
    clearTimeout(this.#timer);
    // Saving again can't resolve a conflict. The user has to choose first.
    if (!this.#state.problem?.conflict)
      this.#timer = setTimeout(
        () => this.#call(() => this.#save()),
        SAVE_AFTER_MS,
      );
  }

  /** Save now. Returns whether the server has everything, also what was changed meanwhile. */
  async flush() {
    clearTimeout(this.#timer);
    while (await this.#call(() => this.#save()))
      if (!this.hasUnsavedChanges) return true;
    return false;
  }

  undo() {
    return this.#replace(async () => {
      await this.#save();
      return this.#step("/videos/{id}/undo");
    });
  }

  redo() {
    return this.#replace(async () => {
      await this.#save();
      return this.#step("/videos/{id}/redo");
    });
  }

  /** Show what the server has. Unsaved changes are lost. */
  reload() {
    clearTimeout(this.#timer);
    return this.#replace(() => fetchVideo(this.#state.saved.id));
  }

  /** Let something else change the saved video, and then show what it made. */
  handOver(work: (version: number) => Promise<void>) {
    return this.#replace(async () => {
      await this.#save();
      await work(this.#state.saved.version);
      return fetchVideo(this.#state.saved.id);
    });
  }

  async #replace(fetchNext: () => Promise<Video>) {
    this.#replacements += 1;
    this.#set({ replacing: true });
    const succeeded = await this.#call(async () => {
      const video = await fetchNext();
      this.#set({ document: video.document, saved: video });
    });
    this.#replacements -= 1;
    // Another one may be waiting, such as after two quick clicks on undo.
    this.#set({ replacing: this.#replacements > 0 });
    return succeeded;
  }

  async #save() {
    const { document, saved } = this.#state;
    if (document === saved.document) return;
    const video = await unwrap(
      api.PUT("/videos/{id}", {
        params: { path: { id: saved.id } },
        body: { version: saved.version, document },
      }),
    );
    // Keep the object that was sent, so later changes can be told apart from it.
    this.#set({ saved: { ...video, document } });
  }

  async #step(path: "/videos/{id}/undo" | "/videos/{id}/redo") {
    const { id, version } = this.#state.saved;
    const video = await unwrap(
      api.POST(path, { params: { path: { id } }, body: { version } }),
    );
    return video as Video;
  }

  /** Run server calls one after another, because each needs the version the last one returned. */
  #call(work: () => Promise<void>): Promise<boolean> {
    const call = this.#lastCall.then(async () => {
      try {
        await work();
        this.#set({ problem: null });
        return true;
      } catch (error) {
        this.#set({
          problem: {
            message: error instanceof Error ? error.message : String(error),
            conflict: error instanceof ApiError && error.status === 409,
          },
        });
        return false;
      }
    });
    this.#lastCall = call;
    return call;
  }

  #set(change: Partial<SessionState>) {
    this.#state = { ...this.#state, ...change };
    this.#listeners.forEach((listener) => listener());
  }
}
