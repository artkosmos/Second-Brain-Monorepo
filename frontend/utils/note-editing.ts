// openspec: optimistic-note-crud 1.2

export const NOTE_TEXT_SAVE_PAUSE_MS = 600;

export function createNoteTextSavePause(
  onPause: () => void,
  delayMs: number = NOTE_TEXT_SAVE_PAUSE_MS,
) {
  let timer: ReturnType<typeof setTimeout> | null = null;

  const cancel = () => {
    if (timer === null) return;
    clearTimeout(timer);
    timer = null;
  };

  return {
    schedule() {
      cancel();
      timer = setTimeout(() => {
        timer = null;
        onPause();
      }, delayMs);
    },
    cancel,
  };
}

export function shouldSkipEmptyNoteWrite(title: string, content: string): boolean {
  return title.trim() === "" || content.trim() === "";
}

export function createNoteWriteGeneration() {
  const latestByNoteId = new Map<string, number>();

  return {
    next(noteId: string | number): number {
      const key = String(noteId);
      const generation = (latestByNoteId.get(key) ?? 0) + 1;
      latestByNoteId.set(key, generation);
      return generation;
    },
    isLatest(noteId: string | number, generation: number): boolean {
      return latestByNoteId.get(String(noteId)) === generation;
    },
  };
}
