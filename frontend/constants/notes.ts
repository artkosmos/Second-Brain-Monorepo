// openspec: optimistic-note-crud 1.1

export const NOTE_PLACEHOLDER_TITLE = "What's new?";
export const NOTE_PLACEHOLDER_CONTENT = "Start writing";

export type NoteTextField = "title" | "content";

const NOTE_PLACEHOLDER_BY_FIELD: Record<NoteTextField, string> = {
  title: NOTE_PLACEHOLDER_TITLE,
  content: NOTE_PLACEHOLDER_CONTENT,
};

export function isNotePlaceholderField(field: NoteTextField, value: string): boolean {
  return value === NOTE_PLACEHOLDER_BY_FIELD[field];
}
