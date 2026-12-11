# openspec: t03-feature-modules 2.2
# openspec: t03-feature-modules 3.1
# openspec: t21-async-sqlalchemy 2.1
from fastapi import APIRouter

from app.modules.notes.dependencies import ServiceDep
from app.modules.notes.schemas import NoteCreate, NotePatch, NoteResponse, NoteUpdate
from app.modules.users.dependencies import CurrentUserDep

router = APIRouter(prefix="/notes", tags=["Notes 📒"])


@router.get("", summary="List all notes")
async def get_notes(
    user: CurrentUserDep,
    service: ServiceDep,
) -> list[NoteResponse]:
    return [
        NoteResponse.model_validate(note) for note in await service.get_notes(user.id)
    ]


@router.get("/{note_id}", summary="Get one note by id")
async def get_note(
    note_id: int,
    user: CurrentUserDep,
    service: ServiceDep,
) -> NoteResponse:
    return NoteResponse.model_validate(await service.get_note_by_id(note_id, user.id))


@router.post("", summary="Create note", status_code=201)
async def create_note(
    payload: NoteCreate,
    user: CurrentUserDep,
    service: ServiceDep,
) -> NoteResponse:
    added_note = await service.add_note(user.id, payload.to_draft())

    return NoteResponse.model_validate(added_note)


@router.put("/{note_id}", summary="Update note")
async def update_note(
    note_id: int,
    payload: NoteUpdate,
    user: CurrentUserDep,
    service: ServiceDep,
) -> NoteResponse:
    return NoteResponse.model_validate(
        await service.update_note(user.id, payload.to_update_draft(note_id))
    )


@router.patch("/{note_id}", summary="Update note partially")
async def update_note_partially(
    note_id: int,
    payload: NotePatch,
    user: CurrentUserDep,
    service: ServiceDep,
) -> NoteResponse:
    return NoteResponse.model_validate(
        await service.patch_update_note(user.id, note_id, payload.to_patch_draft())
    )


@router.delete("/{note_id}", summary="Delete note by id", status_code=204)
async def delete_note(
    note_id: int,
    user: CurrentUserDep,
    service: ServiceDep,
) -> None:
    await service.delete_note(user.id, note_id)
