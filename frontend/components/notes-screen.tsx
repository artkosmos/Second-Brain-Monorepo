"use client";

// openspec: optimistic-note-crud 2.1
// openspec: optimistic-note-crud 2.2
// openspec: optimistic-note-crud 2.3

import { useEffect, useMemo, useOptimistic, useRef, useState, useTransition } from "react";
import { toast } from "sonner";
import { NoteEditor } from "@/components/note-editor";
import { NoteList } from "@/components/note-list";
import { Sidebar } from "@/components/sidebar";
import {
  NOTE_PLACEHOLDER_CONTENT,
  NOTE_PLACEHOLDER_TITLE,
} from "@/constants/notes";
import { reportRequestError } from "@/external/errors";
import { createNote, deleteNote, listNotes, updateNote } from "@/services/notes";
import { type Note, type NoteMutate } from "@/shared/types/notes";
import {
  createNoteTextSavePause,
  createNoteWriteGeneration,
  shouldSkipEmptyNoteWrite,
} from "@/utils/note-editing";
import { notesOptimisticReducer } from "@/utils/note-optimistic";

const normalizeNote = (note: Note): Note => ({ ...note, tags: note.tags ?? [] });

const EMPTY_FIELD_TOAST = "Title and content cannot be empty";

export function NotesScreen() {
  const [notes, setNotes] = useState<Note[]>([]);
  const [optimisticNotes, applyOptimistic] = useOptimistic(notes, notesOptimisticReducer);
  const [, startTransition] = useTransition();
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [editorNote, setEditorNote] = useState<Note | null>(null);
  const [query, setQuery] = useState("");
  const [activeTag, setActiveTag] = useState<string | null>(null);
  const [tagDraft, setTagDraft] = useState("");
  const [isListLoading, setIsListLoading] = useState(true);
  const [creatingNote, setCreatingNote] = useState<Note | null>(null);
  const createInFlight = useRef(false);
  const nextTempId = useRef(-1);
  const notesRef = useRef(notes);
  const editorNoteRef = useRef(editorNote);
  const selectedIdRef = useRef(selectedId);
  const creatingNoteRef = useRef(creatingNote);
  const writeGeneration = useRef(createNoteWriteGeneration());
  const persistEditorNoteRef = useRef<(note: Note) => void>(() => {});
  const textSavePause = useRef<ReturnType<typeof createNoteTextSavePause> | null>(null);
  const draftsRef = useRef(new Map<number, Note>());
  const succeededGeneration = useRef(new Map<string, number>());

  const commitNotes = (updater: (current: Note[]) => Note[]) => {
    const next = updater(notesRef.current);
    notesRef.current = next;
    setNotes(next);
  };

  const lastSavedNote = (noteId: number) =>
    notesRef.current.find((note) => note.id === noteId) ?? null;

  const persistEditorNote = (note: Note) => {
    if (note.id < 0) return;
    if (shouldSkipEmptyNoteWrite(note.title, note.content)) {
      toast.error(EMPTY_FIELD_TOAST);
      return;
    }

    const payload: NoteMutate = {
      title: note.title.trim(),
      content: note.content.trim(),
      tags: (note.tags ?? []).map((tag) => tag.trim()).filter(Boolean),
    };
    const generation = writeGeneration.current.next(note.id);

    startTransition(async () => {
      applyOptimistic({
        type: "update",
        note: { id: note.id, ...payload },
      });
      try {
        const saved = normalizeNote(await updateNote(note.id, payload));
        const key = String(note.id);
        const lastSuccess = succeededGeneration.current.get(key) ?? 0;
        const previousSaved = lastSavedNote(note.id);
        if (generation >= lastSuccess) {
          succeededGeneration.current.set(key, generation);
          commitNotes((current) => current.map((item) => (item.id === note.id ? saved : item)));
          const draft = draftsRef.current.get(note.id) ?? null;
          const currentEditor = editorNoteRef.current;
          const sameAsPrevious = (value: Note | null) =>
            value !== null &&
            previousSaved !== null &&
            value.title === previousSaved.title &&
            value.content === previousSaved.content &&
            (value.tags ?? []).join("\0") === (previousSaved.tags ?? []).join("\0");
          const sameAsWrite = (value: Note | null) =>
            value !== null &&
            value.title === note.title &&
            value.content === note.content &&
            (value.tags ?? []).join("\0") === (note.tags ?? []).join("\0");
          if (sameAsWrite(draft) || sameAsPrevious(draft)) {
            draftsRef.current.set(note.id, saved);
          }
          if (
            selectedIdRef.current === note.id &&
            (sameAsWrite(currentEditor) || sameAsPrevious(currentEditor))
          ) {
            setEditorNote(saved);
          }
        }
      } catch (updateError: unknown) {
        if (!writeGeneration.current.isLatest(note.id, generation)) return;
        reportRequestError(updateError, "Failed to update note");
        const saved = lastSavedNote(note.id);
        const currentEditor = editorNoteRef.current;
        const draft = draftsRef.current.get(note.id) ?? null;
        const editorMatchesWrite =
          currentEditor !== null &&
          currentEditor.id === note.id &&
          currentEditor.title === note.title &&
          currentEditor.content === note.content &&
          (currentEditor.tags ?? []).join("\0") === (note.tags ?? []).join("\0");
        const draftMatchesWrite =
          draft !== null &&
          draft.title === note.title &&
          draft.content === note.content &&
          (draft.tags ?? []).join("\0") === (note.tags ?? []).join("\0");
        if (saved !== null && draftMatchesWrite) {
          draftsRef.current.set(note.id, saved);
        }
        if (saved !== null && selectedIdRef.current === note.id && editorMatchesWrite) {
          setEditorNote(saved);
        }
      }
    });
  };

  useEffect(() => {
    editorNoteRef.current = editorNote;
    selectedIdRef.current = selectedId;
    creatingNoteRef.current = creatingNote;
    persistEditorNoteRef.current = persistEditorNote;
  });

  useEffect(() => {
    textSavePause.current = createNoteTextSavePause(() => {
      const current = editorNoteRef.current;
      if (current === null || current.id < 0) return;
      persistEditorNoteRef.current(current);
    });
    return () => {
      textSavePause.current?.cancel();
    };
  }, []);

  const startNewNote = () => {
    if (createInFlight.current) return;
    createInFlight.current = true;
    textSavePause.current?.cancel();
    const openNote = editorNoteRef.current;
    if (openNote !== null && openNote.id >= 0) {
      const saved = lastSavedNote(openNote.id);
      const unchanged =
        saved !== null &&
        saved.title === openNote.title &&
        saved.content === openNote.content &&
        (saved.tags ?? []).join("\0") === (openNote.tags ?? []).join("\0");
      if (!unchanged) persistEditorNoteRef.current(openNote);
    }
    const previousSelectedId = selectedId;
    const previousEditor = editorNote;
    const tempId = nextTempId.current;
    nextTempId.current -= 1;
    const optimisticNote: Note = {
      id: tempId,
      title: NOTE_PLACEHOLDER_TITLE,
      content: NOTE_PLACEHOLDER_CONTENT,
      tags: [],
    };

    setCreatingNote(optimisticNote);
    setEditorNote(optimisticNote);
    setSelectedId(tempId);
    setTagDraft("");
    setQuery("");
    setActiveTag(null);

    startTransition(async () => {
      applyOptimistic({ type: "create", note: optimisticNote });
      try {
        const created = normalizeNote(
          await createNote({
            title: NOTE_PLACEHOLDER_TITLE,
            content: NOTE_PLACEHOLDER_CONTENT,
            tags: [],
          }),
        );
        commitNotes((current) => [created, ...current]);
        const typed = creatingNoteRef.current;
        const nextEditor =
          typed !== null && typed.id === tempId
            ? { ...created, title: typed.title, content: typed.content, tags: typed.tags }
            : created;
        draftsRef.current.set(created.id, nextEditor);
        setCreatingNote(null);
        if (selectedIdRef.current === tempId) {
          setEditorNote(nextEditor);
          setSelectedId(created.id);
        }
        if (
          nextEditor.title !== created.title ||
          nextEditor.content !== created.content ||
          nextEditor.tags.join("\0") !== created.tags.join("\0")
        ) {
          persistEditorNoteRef.current(nextEditor);
        }
      } catch (createError: unknown) {
        reportRequestError(createError, "Failed to create note");
        setCreatingNote(null);
        if (selectedIdRef.current === tempId) {
          setEditorNote(previousEditor);
          setSelectedId(previousSelectedId);
        }
      } finally {
        createInFlight.current = false;
      }
    });
  };

  const deleteSelected = () => {
    if (selectedId === null || selectedId < 0) return;
    const noteId = selectedId;
    const restoredNote = draftsRef.current.get(noteId) ?? lastSavedNote(noteId) ?? editorNote;
    const remaining = notes.filter((note) => note.id !== noteId);
    const nextSaved = remaining[0] ?? null;
    const nextNote =
      nextSaved === null ? null : (draftsRef.current.get(nextSaved.id) ?? nextSaved);
    textSavePause.current?.cancel();
    setSelectedId(nextNote?.id ?? null);
    setEditorNote(nextNote);
    setTagDraft("");
    startTransition(async () => {
      applyOptimistic({ type: "delete", id: noteId });
      try {
        await deleteNote(noteId);
        draftsRef.current.delete(noteId);
        commitNotes((current) => current.filter((note) => note.id !== noteId));
      } catch (deleteError: unknown) {
        reportRequestError(deleteError, "Failed to delete note");
        if (restoredNote !== null) {
          setSelectedId(noteId);
          setEditorNote(restoredNote);
        }
      }
    });
  };

  useEffect(() => {
    void listNotes()
      .then((loaded) => {
        commitNotes(() => loaded.map(normalizeNote));
      })
      .catch((loadError: unknown) => {
        reportRequestError(loadError, "Failed to fetch notes");
      })
      .finally(() => {
        setIsListLoading(false);
      });
  }, []);

  const selected =
    editorNote !== null && editorNote.id === selectedId
      ? editorNote
      : (optimisticNotes.find((note) => note.id === selectedId) ?? null);

  const tags = useMemo(() => {
    const unique = new Set<string>();
    for (const note of optimisticNotes) {
      for (const tag of note.tags ?? []) unique.add(tag);
    }
    for (const tag of editorNote?.tags ?? []) unique.add(tag);
    return [...unique];
  }, [optimisticNotes, editorNote]);

  const matchesNote = (note: Note) => {
    const noteTags = note.tags ?? [];
    const haystack = `${note.title} ${note.content} ${noteTags.join(" ")}`.toLowerCase();
    const matchesQuery = haystack.includes(query.trim().toLowerCase());
    const matchesTag = activeTag === null || noteTags.includes(activeTag);
    return matchesQuery && matchesTag;
  };

  const listedNotes = (() => {
    const base =
      creatingNote !== null && !optimisticNotes.some((note) => note.id === creatingNote.id)
        ? [creatingNote, ...optimisticNotes]
        : optimisticNotes;
    if (editorNote === null) return base;
    return base.map((note) => (note.id === editorNote.id ? editorNote : note));
  })();
  const visibleNotes = listedNotes.filter(matchesNote);

  const onChangeSelected = (patch: Partial<NoteMutate>) => {
    if (editorNote === null || selectedId === null) return;
    const next = { ...editorNote, ...patch };
    setEditorNote(next);
    if (next.id >= 0) draftsRef.current.set(next.id, next);
    if (creatingNote !== null && creatingNote.id === selectedId) {
      setCreatingNote(next);
      return;
    }
    if (patch.title !== undefined || patch.content !== undefined) {
      textSavePause.current?.schedule();
    }
  };

  const persistTags = (nextTags: string[]) => {
    if (editorNote === null || selectedId === null) return;
    if (shouldSkipEmptyNoteWrite(editorNote.title, editorNote.content)) {
      toast.error(EMPTY_FIELD_TOAST);
      setTagDraft("");
      return;
    }
    const next = { ...editorNote, tags: nextTags };
    setEditorNote(next);
    if (next.id >= 0) draftsRef.current.set(next.id, next);
    setTagDraft("");
    if (creatingNote !== null && creatingNote.id === selectedId) {
      setCreatingNote(next);
      return;
    }
    textSavePause.current?.cancel();
    persistEditorNote(next);
  };

  const addTag = () => {
    if (!editorNote) return;
    const tag = tagDraft.trim();
    const noteTags = editorNote.tags ?? [];
    if (!tag || noteTags.includes(tag)) {
      setTagDraft("");
      return;
    }
    persistTags([...noteTags, tag]);
  };

  const removeTag = (tag: string) => {
    if (!editorNote) return;
    persistTags((editorNote.tags ?? []).filter((item) => item !== tag));
  };

  const selectNote = (id: number) => {
    textSavePause.current?.cancel();
    const openNote = editorNoteRef.current;
    if (openNote !== null && openNote.id >= 0 && openNote.id !== id) {
      draftsRef.current.set(openNote.id, openNote);
      const saved = lastSavedNote(openNote.id);
      const unchanged =
        saved !== null &&
        saved.title === openNote.title &&
        saved.content === openNote.content &&
        (saved.tags ?? []).join("\0") === (openNote.tags ?? []).join("\0");
      if (!unchanged) persistEditorNoteRef.current(openNote);
    }
    const saved =
      draftsRef.current.get(id) ??
      notes.find((note) => note.id === id) ??
      (creatingNote?.id === id ? creatingNote : null);
    setSelectedId(id);
    setEditorNote(saved);
    setTagDraft("");
  };

  return (
    <div className="flex h-full bg-paper text-ink">
      <Sidebar />
      <NoteList
        query={query}
        onQueryChange={setQuery}
        isLoading={isListLoading}
        tags={tags}
        activeTag={activeTag}
        onToggleTag={(tag) => setActiveTag(activeTag === tag ? null : tag)}
        onNewNote={startNewNote}
        hasNotes={listedNotes.length > 0}
        notes={visibleNotes}
        selectedId={selectedId}
        onSelectNote={selectNote}
      />
      <NoteEditor
        key={selectedId ?? "empty"}
        isLoading={isListLoading}
        note={selected}
        canDelete={selectedId !== null && selectedId >= 0}
        tagDraft={tagDraft}
        onTagDraftChange={setTagDraft}
        onChange={onChangeSelected}
        onAddTag={addTag}
        onRemoveTag={removeTag}
        onDelete={() => deleteSelected()}
        onNewNote={startNewNote}
      />
    </div>
  );
}
