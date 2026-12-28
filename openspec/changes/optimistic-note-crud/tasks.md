# Tasks

## 1. Placeholder constants and note helpers

- [x] 1.1 Add `frontend/constants/notes.ts` with `NOTE_PLACEHOLDER_TITLE` (`What's new?`) and `NOTE_PLACEHOLDER_CONTENT` (`Start writing`). Add a helper that reports whether a field still equals its placeholder constant. Do not compare placeholder literals in components. Covers the constant rule behind scenarios "Fresh note shows hint styling", "Editing a placeholder field uses ink text", and "Reloaded placeholder note keeps hint styling". Verify `frontend/constants/notes.ts` exists and `cd frontend && pnpm lint`.

- [x] 1.2 Add non-UI helpers for the 600 ms text-save pause, the empty title/content skip after trim, and the per-note write generation check. Keep these modules free of React components. Covers the decision rules behind scenarios "Pause persists the latest text", "Empty title or content is not written", and "Stale update response is ignored". Verify `cd frontend && pnpm lint`.

## 2. Optimistic notes state

- [x] 2.1 Drive `NotesScreen` from confirmed notes plus React `useOptimistic`. Run create, update, tag writes, and delete inside a transition around the existing client note helpers. Keep the load spinner only for the initial list fetch. Ignore extra New note clicks while a create is in flight. Covers scenarios "New note appears before the create response", "Failed create rolls back", "Initial load shows a spinner", and "Mutation does not show an editor spinner". Verify `cd frontend && pnpm lint`.

- [x] 2.2 Autosave title and content 600 ms after typing pauses. Persist tag add and remove immediately. Skip empty title or content, toast, and keep last saved server values. Ignore stale write responses. On update or tag failure, restore last saved values and toast. Successful writes stay silent. Covers scenarios "Successful autosave is silent", "Pause persists the latest text", "Empty title or content is not written", "Enter adds a tag", "Blur adds a tag", "Removing a tag persists at once", "Failed tag write rolls back", "Failed text update rolls back", and "Stale update response is ignored". Verify `cd frontend && pnpm lint`.

- [x] 2.3 Make delete optimistic: remove the note immediately, then send delete. On failure restore the note, reopen it, and toast. Select another remaining note or the empty state after a successful delete. Covers scenarios "Overflow delete removes the note immediately" and "Failed delete restores the note". Verify `cd frontend && pnpm lint`.

## 3. Editor chrome and tag field

- [x] 3.1 Remove Save and the bottom action bar. Add a top-right vertical overflow control whose only item is Delete. Close the menu on Escape. Follow the frontend-design skill and current tokens. Covers scenarios "Save control is absent" and "Overflow delete removes the note immediately". Verify `cd frontend && pnpm lint`.

- [x] 3.2 Restyle add-tag as a chip-height dashed field with sheet background and muted placeholder. Enter and blur add a tag. Render placeholder title and content as muted hint text in the editor and list until edited. Covers scenarios "Fresh note shows hint styling", "Editing a placeholder field uses ink text", "Reloaded placeholder note keeps hint styling", and "Add-tag field is a distinct control". Verify `cd frontend && pnpm lint`.

## 4. Local UI verification

- [ ] 4.1 Run `cd frontend && pnpm lint`. Start the local app, open the Chrome DevTools test browser, wait for the owner to sign in, then exercise every scenario in `specs/note-editing/spec.md`, including rollback with a failed request. Record pass or fail per scenario. Covers the full `note-editing` delta. Verify lint exits 0 and every listed scenario is marked pass.

## Workflow follow-up

- After a clean final review, archive this change before any feature pull request.
