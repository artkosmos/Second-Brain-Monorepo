"use client";

// openspec: optimistic-note-crud 2.2
// openspec: optimistic-note-crud 3.1
// openspec: optimistic-note-crud 3.2

import { useEffect, useId, useRef, useState } from "react";
import { Button } from "@/components/Button/Button";
import { Tooltip } from "@/components/Tooltip/Tooltip";
import { Spinner } from "@/components/spinner";
import {
  NOTE_PLACEHOLDER_CONTENT,
  NOTE_PLACEHOLDER_TITLE,
  isNotePlaceholderField,
} from "@/constants/notes";
import type { NoteMutate } from "@/shared/types/notes";

type NoteEditorProps = {
  isLoading: boolean;
  note: NoteMutate | null;
  canDelete: boolean;
  tagDraft: string;
  onTagDraftChange: (value: string) => void;
  onChange: (patch: Partial<NoteMutate>) => void;
  onAddTag: () => void;
  onRemoveTag: (tag: string) => void;
  onDelete: () => void;
  onNewNote: () => void;
};

export function NoteEditor({
  isLoading,
  note,
  canDelete,
  tagDraft,
  onTagDraftChange,
  onChange,
  onAddTag,
  onRemoveTag,
  onDelete,
  onNewNote,
}: NoteEditorProps) {
  const menuId = useId();
  const menuRootRef = useRef<HTMLDivElement | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);

  useEffect(() => {
    if (!menuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    const onPointerDown = (event: PointerEvent) => {
      if (menuRootRef.current?.contains(event.target as Node)) return;
      setMenuOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("pointerdown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("pointerdown", onPointerDown);
    };
  }, [menuOpen]);

  if (isLoading) {
    return (
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-1 items-center justify-center">
          <Spinner label="Loading note" size="size-6" />
        </div>
      </main>
    );
  }

  if (!note) {
    return (
      <main className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-1 flex-col items-center justify-center gap-4">
          <p className="text-sm text-muted">No notes yet</p>
          <Button onClick={onNewNote} className="px-4">
            New note
          </Button>
        </div>
      </main>
    );
  }

  return (
    <main className="flex min-w-0 flex-1 flex-col">
      <div className="flex justify-end px-8 pt-6">
        <div className="relative" ref={menuRootRef}>
          <button
            type="button"
            aria-label="Note actions"
            aria-haspopup="menu"
            aria-expanded={menuOpen}
            aria-controls={menuId}
            onClick={() => setMenuOpen((open) => !open)}
            className="flex h-8 w-8 items-center justify-center rounded-lg text-muted hover:bg-recessed"
          >
            <span aria-hidden="true" className="flex flex-col gap-0.5">
              <span className="h-0.5 w-0.5 rounded-full bg-current" />
              <span className="h-0.5 w-0.5 rounded-full bg-current" />
              <span className="h-0.5 w-0.5 rounded-full bg-current" />
            </span>
          </button>
          {menuOpen ? (
            <div
              id={menuId}
              role="menu"
              className="absolute top-9 right-0 z-10 min-w-28 rounded-xl border border-line bg-sheet py-1"
            >
              <button
                type="button"
                role="menuitem"
                disabled={!canDelete}
                onClick={() => {
                  if (!canDelete) return;
                  setMenuOpen(false);
                  onDelete();
                }}
                className="w-full px-3 py-1.5 text-left text-sm text-danger hover:bg-danger-bg disabled:cursor-not-allowed disabled:opacity-50"
              >
                Delete
              </button>
            </div>
          ) : null}
        </div>
      </div>
      <div className="mx-auto flex w-full max-w-195 flex-1 flex-col px-10 py-8">
        <input
          id="note-title"
          name="title"
          value={note.title}
          onChange={(event) => onChange({ title: event.target.value })}
          placeholder={NOTE_PLACEHOLDER_TITLE}
          className={`w-full bg-transparent font-serif text-[40px] leading-12 tracking-tight outline-none placeholder:text-muted ${
            isNotePlaceholderField("title", note.title) ? "text-muted" : "text-ink"
          }`}
        />
        <textarea
          id="note-content"
          name="content"
          value={note.content}
          onChange={(event) => onChange({ content: event.target.value })}
          placeholder={NOTE_PLACEHOLDER_CONTENT}
          className={`mt-6 min-h-48 w-full flex-1 resize-none bg-transparent text-base leading-6.5 outline-none placeholder:text-muted ${
            isNotePlaceholderField("content", note.content) ? "text-muted" : "text-ink"
          }`}
        />
        <div className="mt-6 flex flex-wrap items-center gap-2">
          {(note.tags ?? []).map((tag) => (
            <Tooltip key={tag} content="Click to remove">
              <button
                type="button"
                aria-label={`Remove tag ${tag}`}
                onClick={() => onRemoveTag(tag)}
                className="h-6 cursor-pointer rounded-full border border-line-strong bg-recessed px-2 text-[11px] font-medium text-muted"
              >
                {tag}
              </button>
            </Tooltip>
          ))}
          <input
            id="note-add-tag"
            name="tag"
            value={tagDraft}
            onChange={(event) => onTagDraftChange(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                onAddTag();
              }
            }}
            onBlur={onAddTag}
            aria-label="Add a tag"
            placeholder="Add a tag"
            className="h-6 min-w-28 rounded-full border border-dashed border-line-strong bg-sheet px-2 text-[13px] text-ink outline-none placeholder:text-muted focus:border-moss"
          />
        </div>
      </div>
    </main>
  );
}
