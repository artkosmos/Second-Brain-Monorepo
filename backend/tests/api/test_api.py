# openspec: t21-async-sqlalchemy 4.1
# openspec: persist-note-tags 3.1
# openspec: persist-note-tags 3.3
from typing import Any

import pytest
from httpx2 import AsyncClient, Response
from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.modules.notes.drafts import NoteUpdateDraft
from app.modules.notes.models import NotesORM, TagsORM
from app.modules.notes.repository import NoteRecord, SqlNotesRepository
from app.modules.notes.schemas import NoteCreate, NotePatch, NoteResponse


async def test_get_notes(auth_client: AsyncClient, created_note: NoteResponse) -> None:
    response: Response = await auth_client.get(url="/notes")
    assert response.status_code == 200
    data = response.json()
    assert data != []
    TypeAdapter(list[NoteResponse]).validate_python(data)


async def test_get_note(auth_client: AsyncClient, created_note: NoteResponse) -> None:
    response: Response = await auth_client.get(url=f"/notes/{created_note.id}")
    assert response.status_code == 200
    NoteResponse.model_validate(response.json())


async def test_create_note(
    auth_client: AsyncClient, created_note_sample: NoteCreate
) -> None:
    response: Response = await auth_client.post(
        url="/notes", json=created_note_sample.model_dump()
    )
    assert response.status_code == 201
    data = NoteResponse.model_validate(response.json())
    assert data.title == "Test"
    assert data.content == "Content"


async def test_update_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    new_title = "New Title"
    new_content = "New Content"
    response: Response = await auth_client.put(
        url=f"/notes/{created_note.id}",
        json={"title": new_title, "content": new_content},
    )
    assert response.status_code == 200
    data = NoteResponse.model_validate(response.json())
    assert data.title == new_title
    assert data.content == new_content


async def test_update_note_partially(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    new_title = "Hello World"
    patch = NotePatch(title=new_title)
    response: Response = await auth_client.patch(
        url=f"/notes/{created_note.id}", json=patch.model_dump(exclude_unset=True)
    )
    assert response.status_code == 200
    validated_note = NoteResponse.model_validate(response.json())
    assert validated_note.title == new_title


async def test_delete_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    delete_response: Response = await auth_client.delete(
        url=f"/notes/{created_note.id}"
    )
    assert delete_response.status_code == 204
    get_response: Response = await auth_client.get(url=f"/notes/{created_note.id}")
    assert get_response.status_code == 404


async def test_update_partially_wrong_value(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.patch(
        url=f"/notes/{created_note.id}", json={}
    )
    assert response.status_code == 422


async def test_get_non_existing_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.get(url=f"/notes/{created_note.id + 1}")
    assert response.status_code == 404


async def test_create_note_with_wrong_values(auth_client: AsyncClient) -> None:
    response: Response = await auth_client.post(
        url="/notes",
        json={"title": "", "content": "", "tags": []},
    )
    assert response.status_code == 422


async def test_delete_non_existing_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.delete(url=f"/notes/{created_note.id + 1}")
    assert response.status_code == 404


async def test_other_user_cannot_get_note(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    created_note: NoteResponse,
) -> None:
    response: Response = await other_auth_client.get(url=f"/notes/{created_note.id}")
    assert response.status_code == 404


async def test_other_user_list_excludes_foreign_notes(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    created_note: NoteResponse,
) -> None:
    _ = auth_client, created_note
    response: Response = await other_auth_client.get(url="/notes")
    assert response.status_code == 200
    assert response.json() == []


def _note_body(
    title: str = "Title",
    content: str = "Content",
    tags: list[str] | None = None,
) -> dict[str, str | list[str]]:
    # openspec: persist-note-tags 3.1
    body: dict[str, str | list[str]] = {"title": title, "content": content}
    if tags is not None:
        body["tags"] = tags
    return body


async def _count_rows(db_engine: AsyncEngine, table: type[NotesORM | TagsORM]) -> int:
    # openspec: persist-note-tags 3.1
    async with AsyncSession(db_engine) as session:
        count = await session.scalar(select(func.count()).select_from(table))
    assert isinstance(count, int)
    return count


async def _count_tag_name(db_engine: AsyncEngine, name: str) -> int:
    # openspec: persist-note-tags 3.1
    async with AsyncSession(db_engine) as session:
        count = await session.scalar(
            select(func.count()).select_from(TagsORM).where(TagsORM.name == name)
        )
    assert isinstance(count, int)
    return count


async def test_list_and_get_return_the_saved_tags(
    auth_client: AsyncClient,
) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    listed = await auth_client.get("/notes")
    assert listed.status_code == 200
    rows = TypeAdapter(list[NoteResponse]).validate_python(listed.json())
    assert [row.tags for row in rows if row.id == note.id] == [["work"]]

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["work"]


async def test_create_without_tags_returns_an_empty_list(
    auth_client: AsyncClient,
) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body())
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == []

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == []


async def test_case_and_surrounding_space_collapse(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post(
        "/notes",
        json=_note_body(tags=["Work", " work ", "WORK", "a"]),
    )
    assert created.status_code == 201
    assert created.json()["tags"] == ["a", "work"]


async def test_input_order_is_not_preserved(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["b", "a"]))
    assert created.status_code == 201
    assert created.json()["tags"] == ["a", "b"]


async def test_full_replace_swaps_the_names(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    replaced = await auth_client.put(
        f"/notes/{note.id}",
        json=_note_body(title="Home", content="House", tags=["home"]),
    )
    assert replaced.status_code == 200

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["home"]


async def test_full_replace_without_tags_clears_them(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    replaced = await auth_client.put(
        f"/notes/{note.id}",
        json=_note_body(title="Plain", content="No tags"),
    )
    assert replaced.status_code == 200

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == []


async def test_two_notes_share_one_name(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.1
    created_ids: list[int] = []
    for title in ("One", "Two"):
        created = await auth_client.post(
            "/notes",
            json=_note_body(title=title, tags=["work"]),
        )
        assert created.status_code == 201
        note = NoteResponse.model_validate(created.json())
        assert note.tags == ["work"]
        created_ids.append(note.id)

    listed = await auth_client.get("/notes")
    assert listed.status_code == 200
    tags_by_id = {row["id"]: row["tags"] for row in listed.json()}
    assert tags_by_id[created_ids[0]] == ["work"]
    assert tags_by_id[created_ids[1]] == ["work"]
    assert await _count_tag_name(db_engine, "work") == 1


async def test_unique_name_conflict_reuses_the_existing_row(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.1
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    inserted = False
    real_scalar = AsyncSession.scalar

    async def scalar_then_commit_winner(
        self: AsyncSession, statement: Any, *args: Any, **kwargs: Any
    ) -> Any:
        nonlocal inserted
        found = await real_scalar(self, statement, *args, **kwargs)
        statement_text = str(statement)
        if (
            not inserted
            and found is None
            and "tags" in statement_text
            and "name" in statement_text
        ):
            inserted = True
            async with factory() as winner, winner.begin():
                winner.add(TagsORM(name="race"))
            return None
        return found

    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(AsyncSession, "scalar", scalar_then_commit_winner)
    try:
        created = await auth_client.post("/notes", json=_note_body(tags=["race"]))
    finally:
        monkeypatch.undo()

    assert inserted
    assert created.status_code == 201
    assert created.json()["tags"] == ["race"]
    assert await _count_tag_name(db_engine, "race") == 1


async def test_other_user_cannot_read_a_tagged_note(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    listed = await other_auth_client.get("/notes")
    assert listed.status_code == 200
    assert listed.json() == []
    assert "work" not in listed.text

    fetched = await other_auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 404
    assert "work" not in fetched.text


async def test_whitespace_only_tag_is_rejected_and_creates_no_note(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["   "]))
    assert created.status_code == 422
    assert await _count_rows(db_engine, NotesORM) == 0


async def test_patching_the_title_keeps_tags(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.2
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    patched = await auth_client.patch(
        f"/notes/{note.id}",
        json={"title": "Patched"},
    )
    assert patched.status_code == 200
    body = NoteResponse.model_validate(patched.json())
    assert body.title == "Patched"
    assert body.tags == ["work"]

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    fetched_note = NoteResponse.model_validate(fetched.json())
    assert fetched_note.title == "Patched"
    assert fetched_note.tags == ["work"]


async def test_an_empty_tag_list_clears_tags(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.2
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    patched = await auth_client.patch(f"/notes/{note.id}", json={"tags": []})
    assert patched.status_code == 200

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == []


async def test_the_last_link_removes_the_name(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.3
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    replaced = await auth_client.put(
        f"/notes/{note.id}",
        json=_note_body(title="Home", content="House", tags=["home"]),
    )
    assert replaced.status_code == 200
    assert NoteResponse.model_validate(replaced.json()).tags == ["home"]
    assert await _count_tag_name(db_engine, "work") == 0


async def test_another_note_keeps_the_name(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.3
    created_ids: list[int] = []
    for title in ("One", "Two"):
        created = await auth_client.post(
            "/notes",
            json=_note_body(title=title, tags=["work"]),
        )
        assert created.status_code == 201
        created_ids.append(NoteResponse.model_validate(created.json()).id)

    replaced = await auth_client.put(
        f"/notes/{created_ids[0]}",
        json=_note_body(title="Home", content="House", tags=["home"]),
    )
    assert replaced.status_code == 200
    assert replaced.json()["tags"] == ["home"]

    fetched = await auth_client.get(f"/notes/{created_ids[1]}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["work"]
    assert await _count_tag_name(db_engine, "work") == 1


async def test_another_users_link_keeps_the_name(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    # openspec: persist-note-tags 3.3
    mine = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert mine.status_code == 201
    my_note = NoteResponse.model_validate(mine.json())

    theirs = await other_auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert theirs.status_code == 201
    their_note = NoteResponse.model_validate(theirs.json())
    assert their_note.tags == ["work"]

    cleared = await auth_client.patch(f"/notes/{my_note.id}", json={"tags": []})
    assert cleared.status_code == 200
    assert NoteResponse.model_validate(cleared.json()).tags == []

    fetched = await other_auth_client.get(f"/notes/{their_note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["work"]
    assert await _count_tag_name(db_engine, "work") == 1


async def test_a_failed_replace_keeps_the_previous_tags(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: persist-note-tags 3.3
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    original_update_note = SqlNotesRepository.update_note

    async def update_note_then_fail(
        self: SqlNotesRepository, user_id: int, draft: NoteUpdateDraft
    ) -> NoteRecord:
        # openspec: persist-note-tags 3.3
        await original_update_note(self, user_id, draft)
        raise RuntimeError("replace failed before commit")

    monkeypatch.setattr(SqlNotesRepository, "update_note", update_note_then_fail)
    with pytest.raises(RuntimeError, match="replace failed before commit"):
        await auth_client.put(
            f"/notes/{note.id}",
            json=_note_body(title="Home", content="House", tags=["home"]),
        )

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["work"]
    assert await _count_tag_name(db_engine, "home") == 0


async def test_deleting_the_only_note_removes_the_name(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.3
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

    deleted = await auth_client.delete(f"/notes/{note.id}")
    assert deleted.status_code == 204
    assert await _count_tag_name(db_engine, "work") == 0


async def test_deleting_a_note_keeps_another_users_name(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    # openspec: persist-note-tags 3.3
    mine = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert mine.status_code == 201
    my_note = NoteResponse.model_validate(mine.json())

    theirs = await other_auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert theirs.status_code == 201
    their_note = NoteResponse.model_validate(theirs.json())

    deleted = await auth_client.delete(f"/notes/{my_note.id}")
    assert deleted.status_code == 204

    fetched = await other_auth_client.get(f"/notes/{their_note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["work"]
    assert await _count_tag_name(db_engine, "work") == 1
