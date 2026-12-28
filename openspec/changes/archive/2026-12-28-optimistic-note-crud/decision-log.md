# Decision log

## Sources

- Owner, 2026-12-23, request: optimistic CRUD for notes instead of explicit buttons; sonner notices; mutation loader only for note load; prefer React or Next optimistic patterns; make add-tag visually distinct; use frontend-design for UI.
- Owner, 2026-12-23, persist timing: debounce text; persist tags immediately.
- Owner, 2026-12-23, create: do not change backend; create on New note with placeholders such as `What's new?`.
- Owner, 2026-12-23, empty fields: do not save empty title or content; toast; keep the last server version.
- Owner, 2026-12-23, delete: keep Delete, move it into a vertical three-dot menu at the top of the note.
- Owner, 2026-12-23, toasts: errors, rollback, and empty fields only.
- Owner, 2026-12-23, add tag: recommended dashed chip field; Enter and blur both add a tag.
- Owner, 2026-12-23, placeholders: muted hint styling, not too faint; while value equals placeholder, render as hint; store placeholder strings in constants, do not compare raw literals in components.
- Owner, 2026-12-23, optimistic approach: React `useOptimistic` with a transition.
- Owner, 2026-12-23, verification: local Chrome DevTools; owner signs in; then run UI checks. Mode `standard`.
- Owner, 2026-12-23, approval: the user approved the plan and `standard` mode.
- `frontend/components/notes-screen.tsx`: Save-driven writes; shared `isLoading` for fetch and mutations; local draft until create.
- `frontend/components/note-editor.tsx`: Save, Delete, faint add-tag field, load spinner replaces the editor.
- `backend/src/app/modules/notes/schemas.py`: title and content `min_length=1` after trim.
- `frontend/package.json`: React 19.3.0, Next 16.4.5, sonner already present. No frontend test runner.
- `frontend/app/globals.css`: paper, sheet, recessed, ink, muted, faint, moss, line tokens.
- Next.js docs `interactive-apps.md`: `useOptimistic` plus transition keeps the optimistic value while async work is pending.
- `openspec/project-patterns.md`: no patterns yet.
- `openspec/specs/note-tags/spec.md`: tag API stays unchanged.

## Decisions

- Change id is `optimistic-note-crud`. Execution mode is `standard` because the work is frontend editing only. The user approved this plan and `standard` mode on 2026-12-23.
- No backend or public API change. Create and update still send non-empty title and content.
- New note creates immediately with `NOTE_PLACEHOLDER_TITLE` and `NOTE_PLACEHOLDER_CONTENT` from `frontend/constants/notes.ts`. Recommended copy: `What's new?` and `Start writing`.
- Title and content autosave 600 ms after typing pauses. Tag add and remove persist immediately.
- Empty title or content after trim skips the write, toasts, keeps editor text, and leaves the last saved server values.
- Delete stays, moves to a vertical overflow menu, no confirm. Save and the bottom bar go away.
- Optimistic UI uses React `useOptimistic` and a transition around the existing client fetch helpers. Server Actions are out of scope.
- Mutation spinner in the editor is removed. Load spinner remains for the initial list fetch.
- Toasts use sonner and only for request failure, rollback, and empty-field skips. No success toast.
- Placeholder match uses the constants. Hint color is muted, not faint.
- Add-tag field: chip height, sheet background, dashed strong border. Enter and blur add a tag.
- UI implementation follows the frontend-design skill and the current visual tokens.
- No frontend unit-test runner. Verify with `pnpm lint` and local Chrome DevTools after the owner signs in.
- Offline drafts stay out of this change.
