# Design

## Context

See proposal.md for why. `NotesScreen` keeps the note list in client state and writes only from Save. Create, update, and delete set the same `isLoading` flag used for the first list fetch, so the editor swaps to a spinner. `NoteEditor` still has Save, Delete, and a faint `add a tag` field. Request errors already go through sonner. The API still requires non-empty title and content. Notes calls stay on the existing client `request` helper. Next.js 16 docs show `useOptimistic` with a transition so the optimistic value lasts until the async work finishes.

## Goals / Non-Goals

**Goals:**

- Drive the list and editor from React `useOptimistic` over the last confirmed notes state.
- Keep debounce, placeholder matching, and the optimistic reducer outside UI components.
- Restyle the editor chrome without changing the paper/moss system.

**Non-Goals:**

- Replacing client `fetch` with Server Actions.
- Showing `isPending` as a mutation spinner.
- Adding a frontend test runner.

## Decisions

### Use `useOptimistic` and a transition, keep client fetch

Confirmed notes live in ordinary state. The screen renders `useOptimistic` output. Each create, update, tag write, and delete runs inside `startTransition` or `useTransition`, applies the optimistic patch, then awaits the current `createNote` / `updateNote` / `deleteNote` helpers. Success writes the server note into confirmed state. Failure lets the transition end so React drops the optimistic layer, then sonner reports the error.

A manual snapshot rollback was rejected: it repeats React's pending-state model and makes overlapping writes easier to get wrong. Server Actions were rejected: they add a Next server hop in front of the existing cookie fetch and do not change the API.

`isPending` MUST NOT drive an editor spinner. The load spinner stays tied to the first list fetch only.

### Create on New note with constant placeholders

`NOTE_PLACEHOLDER_TITLE` and `NOTE_PLACEHOLDER_CONTENT` live in `frontend/constants/notes.ts`. New note POSTs those values. Temporary list ids are client-only until the create response returns the real id. A second New note click while a create is in flight does nothing.

While a field value equals its constant, the editor and the matching list title use muted hint styling. Comparison uses the constants, not copied string literals.

### Debounce text, flush tags immediately

Title and content edits update optimistic state on each keystroke and schedule a 600 ms write. Tag add, tag remove, Enter, and blur write immediately and cancel a pending text timer only after they include the current text. Empty title or content after trim skips the request and toasts.

An in-flight write records a generation per note id. A response whose generation is not the latest is ignored.

### Move Delete into a vertical overflow menu

The bottom bar goes away. A top-right vertical ellipsis opens a menu whose only item is Delete. Escape closes the menu. Delete is optimistic, with no confirm dialog.

### UI implementation follows frontend-design

Editor, overflow menu, and add-tag field follow the frontend-design skill. Keep existing tokens. The add-tag field is chip height, `sheet` background, dashed `line-strong` border, muted placeholder. Spend the visual emphasis there; leave the rest of the editor quiet.

### Verify in Chrome DevTools after a real login

After lint, run the local app, open the Chrome DevTools test browser, wait for the owner to sign in, then exercise the spec scenarios. Do not add Vitest in this change.

## Risks / Trade-offs

- [Empty fields cannot be stored] → Skip the write, toast, keep last saved server values, leave the empty editor text until the next valid edit.
- [Placeholder strings are real data] → Hint styling and create payloads both read the same constants.
- [Stale autosave response] → Ignore any write response that is not the latest generation for that note.
- [Create still in flight] → Ignore extra New note clicks until that create finishes or fails.
- [Owner must sign in for UI checks] → Pause the DevTools run until login completes, then continue the scenario list.

## Migration Plan

Frontend-only deploy. Rollback is a revert of the frontend change. No data migration.

## Open Questions

None.
