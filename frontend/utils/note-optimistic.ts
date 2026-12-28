// openspec: optimistic-note-crud 2.1

import type { Note } from "@/shared/types/notes";

export type NotesOptimisticAction =
  | { type: "create"; note: Note }
  | { type: "update"; note: Note }
  | { type: "delete"; id: number }
  | { type: "replace"; fromId: number; note: Note };

export function notesOptimisticReducer(
  notes: Note[],
  action: NotesOptimisticAction,
): Note[] {
  switch (action.type) {
    case "create":
      return [action.note, ...notes];
    case "update":
      return notes.map((note) => (note.id === action.note.id ? action.note : note));
    case "delete":
      return notes.filter((note) => note.id !== action.id);
    case "replace":
      return notes.map((note) => (note.id === action.fromId ? action.note : note));
  }
}
