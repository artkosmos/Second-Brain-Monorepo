# openspec: t21-async-sqlalchemy 4.1
# openspec: persist-note-tags 3.1
# openspec: persist-note-tags 3.3
# openspec: owner-scoped-note-tags 2.1
# openspec: owner-scoped-note-tags final-review
# openspec: owner-scoped-note-tags reuse-cleanup-race
# openspec: owner-scoped-note-tags insert-order-deadlock
import asyncio
import contextlib
from typing import Any

import pytest
from httpx2 import AsyncClient, Response
from pydantic import TypeAdapter
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.modules.notes.models import NotesORM, TagsORM
from app.modules.notes.repository import SqlNotesRepository
from app.modules.notes.schemas import NoteResponse
from app.modules.notes.types import NoteRecord, NoteUpdateDraft
from app.modules.users.schemas import UserResponse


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


async def _owner_id(client: AsyncClient) -> int:
    # openspec: owner-scoped-note-tags 2.1
    response = await client.get("/user/me")
    assert response.status_code == 200
    return UserResponse.model_validate(response.json()).id


async def _count_tag_name(db_engine: AsyncEngine, owner_id: int, name: str) -> int:
    # openspec: persist-note-tags 3.1
    # openspec: owner-scoped-note-tags 2.1
    async with AsyncSession(db_engine) as session:
        count = await session.scalar(
            select(func.count())
            .select_from(TagsORM)
            .where(TagsORM.owner_id == owner_id, TagsORM.name == name)
        )
    assert isinstance(count, int)
    return count


async def test_create_note(auth_client: AsyncClient) -> None:
    response: Response = await auth_client.post(url="/notes", json=_note_body())
    assert response.status_code == 201
    data = NoteResponse.model_validate(response.json())
    assert data.title == "Title"
    assert data.content == "Content"
    assert data.tags == []


async def test_list_and_get_note(auth_client: AsyncClient) -> None:
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())
    assert note.tags == ["work"]

    listed = await auth_client.get("/notes")
    assert listed.status_code == 200
    rows = TypeAdapter(list[NoteResponse]).validate_python(listed.json())
    assert [row.id for row in rows] == [note.id]
    assert rows[0].title == note.title
    assert rows[0].tags == ["work"]

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    fetched_note = NoteResponse.model_validate(fetched.json())
    assert fetched_note.id == note.id
    assert fetched_note.title == note.title
    assert fetched_note.content == note.content
    assert fetched_note.tags == ["work"]


async def test_update_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.put(
        url=f"/notes/{created_note.id}",
        json={"title": "New Title", "content": "New Content"},
    )
    assert response.status_code == 200
    data = NoteResponse.model_validate(response.json())
    assert data.title == "New Title"
    assert data.content == "New Content"


async def test_patch_title_keeps_content_and_tags(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.2
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

    patched = await auth_client.patch(
        f"/notes/{note.id}",
        json={"title": "Patched"},
    )
    assert patched.status_code == 200
    body = NoteResponse.model_validate(patched.json())
    assert body.title == "Patched"
    assert body.content == note.content
    assert body.tags == ["work"]

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    fetched_note = NoteResponse.model_validate(fetched.json())
    assert fetched_note.title == "Patched"
    assert fetched_note.content == note.content
    assert fetched_note.tags == ["work"]


async def test_delete_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    delete_response: Response = await auth_client.delete(
        url=f"/notes/{created_note.id}"
    )
    assert delete_response.status_code == 204
    get_response: Response = await auth_client.get(url=f"/notes/{created_note.id}")
    assert get_response.status_code == 404


async def test_patch_empty_body_is_rejected(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.patch(
        url=f"/notes/{created_note.id}", json={}
    )
    assert response.status_code == 422


async def test_create_note_with_wrong_values(auth_client: AsyncClient) -> None:
    response: Response = await auth_client.post(
        url="/notes",
        json={"title": "", "content": "", "tags": []},
    )
    assert response.status_code == 422


async def test_get_non_existing_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.get(url=f"/notes/{created_note.id + 1}")
    assert response.status_code == 404


async def test_delete_non_existing_note(
    auth_client: AsyncClient, created_note: NoteResponse
) -> None:
    response: Response = await auth_client.delete(url=f"/notes/{created_note.id + 1}")
    assert response.status_code == 404


async def test_other_user_cannot_read_a_tagged_note(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
) -> None:
    # openspec: persist-note-tags 3.1
    # openspec: owner-scoped-note-tags insert-order-deadlock
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

    listed = await other_auth_client.get("/notes")
    assert listed.status_code == 200
    assert listed.json() == []
    assert "work" not in listed.text

    fetched = await other_auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 404
    assert "work" not in fetched.text


async def test_create_normalizes_and_sorts_tags(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post(
        "/notes",
        json=_note_body(tags=["Work", " work ", "WORK", "a"]),
    )
    assert created.status_code == 201
    assert created.json()["tags"] == ["a", "work"]

    fetched = await auth_client.get(f"/notes/{created.json()['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["tags"] == ["a", "work"]


async def test_full_replace_swaps_the_names(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.1
    # openspec: persist-note-tags 3.3
    # openspec: owner-scoped-note-tags 2.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

    replaced = await auth_client.put(
        f"/notes/{note.id}",
        json=_note_body(title="Home", content="House", tags=["home"]),
    )
    assert replaced.status_code == 200
    assert NoteResponse.model_validate(replaced.json()).tags == ["home"]

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["home"]
    owner_id = await _owner_id(auth_client)
    assert await _count_tag_name(db_engine, owner_id, "work") == 0
    assert await _count_tag_name(db_engine, owner_id, "home") == 1


async def test_full_replace_without_tags_clears_them(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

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
    # openspec: owner-scoped-note-tags 2.1
    created_ids: list[int] = []
    for title in ("One", "Two"):
        created = await auth_client.post(
            "/notes",
            json=_note_body(title=title, tags=["work"]),
        )
        assert created.status_code == 201
        created_ids.append(NoteResponse.model_validate(created.json()).id)

    listed = await auth_client.get("/notes")
    assert listed.status_code == 200
    tags_by_id = {row["id"]: row["tags"] for row in listed.json()}
    assert tags_by_id[created_ids[0]] == ["work"]
    assert tags_by_id[created_ids[1]] == ["work"]
    assert await _count_tag_name(db_engine, await _owner_id(auth_client), "work") == 1


async def test_two_users_store_the_same_name_independently(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    # openspec: owner-scoped-note-tags 2.1
    mine = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert mine.status_code == 201
    my_note = NoteResponse.model_validate(mine.json())
    assert my_note.tags == ["work"]

    theirs = await other_auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert theirs.status_code == 201
    their_note = NoteResponse.model_validate(theirs.json())
    assert their_note.tags == ["work"]

    my_owner_id = await _owner_id(auth_client)
    their_owner_id = await _owner_id(other_auth_client)
    assert my_owner_id != their_owner_id
    assert await _count_tag_name(db_engine, my_owner_id, "work") == 1
    assert await _count_tag_name(db_engine, their_owner_id, "work") == 1


async def test_unique_name_conflict_reuses_the_existing_row(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    # openspec: persist-note-tags 3.1
    # openspec: owner-scoped-note-tags 2.1
    owner_id = await _owner_id(auth_client)
    other_owner_id = await _owner_id(other_auth_client)
    async with AsyncSession(db_engine) as session, session.begin():
        session.add(TagsORM(name="race", owner_id=other_owner_id))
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
            and "owner_id" in statement_text
        ):
            inserted = True
            async with factory() as winner, winner.begin():
                winner.add(TagsORM(name="race", owner_id=owner_id))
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
    assert await _count_tag_name(db_engine, owner_id, "race") == 1
    assert await _count_tag_name(db_engine, other_owner_id, "race") == 1


async def test_whitespace_only_tag_is_rejected_and_creates_no_note(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.1
    created = await auth_client.post("/notes", json=_note_body(tags=["   "]))
    assert created.status_code == 422
    assert await _count_rows(db_engine, NotesORM) == 0


async def test_an_empty_tag_list_clears_tags(auth_client: AsyncClient) -> None:
    # openspec: persist-note-tags 3.2
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

    patched = await auth_client.patch(f"/notes/{note.id}", json={"tags": []})
    assert patched.status_code == 200

    fetched = await auth_client.get(f"/notes/{note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == []


async def test_another_note_keeps_the_name(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.3
    # openspec: owner-scoped-note-tags 2.1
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
    assert await _count_tag_name(db_engine, await _owner_id(auth_client), "work") == 1


async def test_another_users_link_keeps_the_name(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    # openspec: persist-note-tags 3.3
    # openspec: owner-scoped-note-tags 2.1
    # openspec: owner-scoped-note-tags 2.2
    mine = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert mine.status_code == 201
    my_note = NoteResponse.model_validate(mine.json())

    theirs = await other_auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert theirs.status_code == 201
    their_note = NoteResponse.model_validate(theirs.json())

    my_owner_id = await _owner_id(auth_client)
    their_owner_id = await _owner_id(other_auth_client)
    assert await _count_tag_name(db_engine, my_owner_id, "work") == 1
    assert await _count_tag_name(db_engine, their_owner_id, "work") == 1
    assert await _count_rows(db_engine, TagsORM) == 2

    cleared = await auth_client.patch(f"/notes/{my_note.id}", json={"tags": []})
    assert cleared.status_code == 200
    assert NoteResponse.model_validate(cleared.json()).tags == []

    fetched = await other_auth_client.get(f"/notes/{their_note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["work"]
    assert await _count_tag_name(db_engine, their_owner_id, "work") == 1
    assert await _count_tag_name(db_engine, my_owner_id, "work") == 0


async def test_a_failed_replace_keeps_the_previous_tags(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: persist-note-tags 3.3
    # openspec: owner-scoped-note-tags 2.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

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
    assert await _count_tag_name(db_engine, await _owner_id(auth_client), "home") == 0


async def test_deleting_the_only_note_removes_the_name(
    auth_client: AsyncClient, db_engine: AsyncEngine
) -> None:
    # openspec: persist-note-tags 3.3
    # openspec: owner-scoped-note-tags 2.1
    created = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert created.status_code == 201
    note = NoteResponse.model_validate(created.json())

    deleted = await auth_client.delete(f"/notes/{note.id}")
    assert deleted.status_code == 204
    assert await _count_tag_name(db_engine, await _owner_id(auth_client), "work") == 0


async def test_deleting_a_note_keeps_another_users_name(
    auth_client: AsyncClient,
    other_auth_client: AsyncClient,
    db_engine: AsyncEngine,
) -> None:
    # openspec: persist-note-tags 3.3
    # openspec: owner-scoped-note-tags 2.1
    # openspec: owner-scoped-note-tags 2.2
    mine = await auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert mine.status_code == 201
    my_note = NoteResponse.model_validate(mine.json())

    theirs = await other_auth_client.post("/notes", json=_note_body(tags=["work"]))
    assert theirs.status_code == 201
    their_note = NoteResponse.model_validate(theirs.json())

    my_owner_id = await _owner_id(auth_client)
    their_owner_id = await _owner_id(other_auth_client)
    assert await _count_tag_name(db_engine, my_owner_id, "work") == 1
    assert await _count_tag_name(db_engine, their_owner_id, "work") == 1
    assert await _count_rows(db_engine, TagsORM) == 2

    deleted = await auth_client.delete(f"/notes/{my_note.id}")
    assert deleted.status_code == 204

    fetched = await other_auth_client.get(f"/notes/{their_note.id}")
    assert fetched.status_code == 200
    assert NoteResponse.model_validate(fetched.json()).tags == ["work"]
    assert await _count_tag_name(db_engine, their_owner_id, "work") == 1
    assert await _count_tag_name(db_engine, my_owner_id, "work") == 0


async def test_concurrent_last_link_clears_remove_the_unused_tag(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags final-review
    # openspec: owner-scoped-note-tags reuse-cleanup-race
    created_ids: list[int] = []
    for title in ("One", "Two"):
        created = await auth_client.post(
            "/notes",
            json=_note_body(title=title, tags=["work"]),
        )
        assert created.status_code == 201
        created_ids.append(NoteResponse.model_validate(created.json()).id)

    owner_id = await _owner_id(auth_client)
    assert await _count_tag_name(db_engine, owner_id, "work") == 1

    barrier = asyncio.Barrier(2)
    original = SqlNotesRepository._lock_tags_for_sync

    async def wait_then_lock(
        self: SqlNotesRepository,
        owner_id: int,
        names: list[str],
        previous_tag_ids: set[int],
    ) -> None:
        await asyncio.wait_for(barrier.wait(), timeout=5)
        await original(self, owner_id, names, previous_tag_ids)

    monkeypatch.setattr(SqlNotesRepository, "_lock_tags_for_sync", wait_then_lock)

    first, second = await asyncio.gather(
        auth_client.patch(f"/notes/{created_ids[0]}", json={"tags": []}),
        auth_client.patch(f"/notes/{created_ids[1]}", json={"tags": []}),
    )
    assert first.status_code == 200
    assert second.status_code == 200
    assert await _count_tag_name(db_engine, owner_id, "work") == 0


async def test_concurrent_note_deletes_remove_the_unused_tag(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags final-review
    created_ids: list[int] = []
    for title in ("One", "Two"):
        created = await auth_client.post(
            "/notes",
            json=_note_body(title=title, tags=["work"]),
        )
        assert created.status_code == 201
        created_ids.append(NoteResponse.model_validate(created.json()).id)

    owner_id = await _owner_id(auth_client)
    assert await _count_tag_name(db_engine, owner_id, "work") == 1

    barrier = asyncio.Barrier(2)
    original = SqlNotesRepository._delete_unused_tags

    async def wait_then_delete(self: SqlNotesRepository, tag_ids: set[int]) -> None:
        if tag_ids:
            await asyncio.wait_for(barrier.wait(), timeout=5)
        await original(self, tag_ids)

    monkeypatch.setattr(SqlNotesRepository, "_delete_unused_tags", wait_then_delete)

    first, second = await asyncio.gather(
        auth_client.delete(f"/notes/{created_ids[0]}"),
        auth_client.delete(f"/notes/{created_ids[1]}"),
    )
    assert first.status_code == 204
    assert second.status_code == 204
    assert await _count_tag_name(db_engine, owner_id, "work") == 0


async def test_concurrent_attach_while_last_link_clears_does_not_500(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags reuse-cleanup-race
    keeper = await auth_client.post(
        "/notes",
        json=_note_body(title="Keeper", tags=["work"]),
    )
    assert keeper.status_code == 201
    keeper_id = NoteResponse.model_validate(keeper.json()).id

    other = await auth_client.post(
        "/notes",
        json=_note_body(title="Other", tags=[]),
    )
    assert other.status_code == 201
    other_id = NoteResponse.model_validate(other.json()).id

    owner_id = await _owner_id(auth_client)
    assert await _count_tag_name(db_engine, owner_id, "work") == 1

    attach_ready = asyncio.Event()
    cleanup_finished = asyncio.Event()
    original_lock = SqlNotesRepository._lock_tags_for_sync
    original_get = SqlNotesRepository._get_or_insert_tag
    original_delete = SqlNotesRepository._delete_unused_tags

    async def delay_clear_lock_until_attach(
        self: SqlNotesRepository,
        owner_id: int,
        names: list[str],
        previous_tag_ids: set[int],
    ) -> None:
        if not names:
            await asyncio.wait_for(attach_ready.wait(), timeout=5)
        await original_lock(self, owner_id, names, previous_tag_ids)

    async def lookup_then_wait_for_blocked_cleanup(
        self: SqlNotesRepository, owner_id: int, name: str
    ) -> TagsORM:
        tag = await original_get(self, owner_id, name)
        attach_ready.set()
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(cleanup_finished.wait(), timeout=0.05)
        assert not cleanup_finished.is_set()
        return tag

    async def delete_then_signal(self: SqlNotesRepository, tag_ids: set[int]) -> None:
        await original_delete(self, tag_ids)
        if tag_ids:
            cleanup_finished.set()

    monkeypatch.setattr(
        SqlNotesRepository, "_lock_tags_for_sync", delay_clear_lock_until_attach
    )
    monkeypatch.setattr(
        SqlNotesRepository, "_get_or_insert_tag", lookup_then_wait_for_blocked_cleanup
    )
    monkeypatch.setattr(SqlNotesRepository, "_delete_unused_tags", delete_then_signal)

    attached, cleared = await asyncio.gather(
        auth_client.patch(f"/notes/{other_id}", json={"tags": ["work"]}),
        auth_client.patch(f"/notes/{keeper_id}", json={"tags": []}),
    )
    assert attached.status_code == 200
    assert cleared.status_code == 200
    assert NoteResponse.model_validate(attached.json()).tags == ["work"]
    assert NoteResponse.model_validate(cleared.json()).tags == []

    fetched_other = await auth_client.get(f"/notes/{other_id}")
    fetched_keeper = await auth_client.get(f"/notes/{keeper_id}")
    assert fetched_other.status_code == 200
    assert fetched_keeper.status_code == 200
    assert NoteResponse.model_validate(fetched_other.json()).tags == ["work"]
    assert NoteResponse.model_validate(fetched_keeper.json()).tags == []
    assert await _count_tag_name(db_engine, owner_id, "work") == 1


async def test_concurrent_cleanup_then_attach_inserts_or_reloads_tag(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags reuse-cleanup-race
    keeper = await auth_client.post(
        "/notes",
        json=_note_body(title="Keeper", tags=["work"]),
    )
    assert keeper.status_code == 201
    keeper_id = NoteResponse.model_validate(keeper.json()).id

    other = await auth_client.post(
        "/notes",
        json=_note_body(title="Other", tags=[]),
    )
    assert other.status_code == 201
    other_id = NoteResponse.model_validate(other.json()).id

    owner_id = await _owner_id(auth_client)
    assert await _count_tag_name(db_engine, owner_id, "work") == 1

    cleanup_finished = asyncio.Event()
    original_lock = SqlNotesRepository._lock_tags_for_sync
    original_delete = SqlNotesRepository._delete_unused_tags

    async def wait_for_cleanup_then_lock(
        self: SqlNotesRepository,
        owner_id: int,
        names: list[str],
        previous_tag_ids: set[int],
    ) -> None:
        if names:
            await asyncio.wait_for(cleanup_finished.wait(), timeout=5)
        await original_lock(self, owner_id, names, previous_tag_ids)

    async def delete_then_signal(self: SqlNotesRepository, tag_ids: set[int]) -> None:
        await original_delete(self, tag_ids)
        if tag_ids:
            cleanup_finished.set()

    monkeypatch.setattr(
        SqlNotesRepository, "_lock_tags_for_sync", wait_for_cleanup_then_lock
    )
    monkeypatch.setattr(SqlNotesRepository, "_delete_unused_tags", delete_then_signal)

    attached, cleared = await asyncio.gather(
        auth_client.patch(f"/notes/{other_id}", json={"tags": ["work"]}),
        auth_client.patch(f"/notes/{keeper_id}", json={"tags": []}),
    )
    assert attached.status_code == 200
    assert cleared.status_code == 200
    assert NoteResponse.model_validate(attached.json()).tags == ["work"]
    assert NoteResponse.model_validate(cleared.json()).tags == []

    fetched_other = await auth_client.get(f"/notes/{other_id}")
    fetched_keeper = await auth_client.get(f"/notes/{keeper_id}")
    assert fetched_other.status_code == 200
    assert fetched_keeper.status_code == 200
    assert NoteResponse.model_validate(fetched_other.json()).tags == ["work"]
    assert NoteResponse.model_validate(fetched_keeper.json()).tags == []
    assert await _count_tag_name(db_engine, owner_id, "work") == 1


async def test_concurrent_opposite_tag_swaps_do_not_500(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags reuse-cleanup-race
    # openspec: owner-scoped-note-tags insert-order-deadlock
    first = await auth_client.post(
        "/notes",
        json=_note_body(title="First", tags=["alpha"]),
    )
    assert first.status_code == 201
    first_id = NoteResponse.model_validate(first.json()).id

    second = await auth_client.post(
        "/notes",
        json=_note_body(title="Second", tags=["beta"]),
    )
    assert second.status_code == 201
    second_id = NoteResponse.model_validate(second.json()).id

    owner_id = await _owner_id(auth_client)
    assert await _count_tag_name(db_engine, owner_id, "alpha") == 1
    assert await _count_tag_name(db_engine, owner_id, "beta") == 1

    barrier = asyncio.Barrier(2)
    original_lock = SqlNotesRepository._lock_tags_for_sync

    async def wait_then_lock(
        self: SqlNotesRepository,
        owner_id: int,
        names: list[str],
        previous_tag_ids: set[int],
    ) -> None:
        await asyncio.wait_for(barrier.wait(), timeout=5)
        await original_lock(self, owner_id, names, previous_tag_ids)

    monkeypatch.setattr(SqlNotesRepository, "_lock_tags_for_sync", wait_then_lock)

    swapped_first, swapped_second = await asyncio.gather(
        auth_client.patch(f"/notes/{first_id}", json={"tags": ["beta"]}),
        auth_client.patch(f"/notes/{second_id}", json={"tags": ["alpha"]}),
    )
    assert swapped_first.status_code == 200
    assert swapped_second.status_code == 200
    assert NoteResponse.model_validate(swapped_first.json()).tags == ["beta"]
    assert NoteResponse.model_validate(swapped_second.json()).tags == ["alpha"]

    fetched_first = await auth_client.get(f"/notes/{first_id}")
    fetched_second = await auth_client.get(f"/notes/{second_id}")
    assert fetched_first.status_code == 200
    assert fetched_second.status_code == 200
    assert NoteResponse.model_validate(fetched_first.json()).tags == ["beta"]
    assert NoteResponse.model_validate(fetched_second.json()).tags == ["alpha"]
    assert await _count_tag_name(db_engine, owner_id, "alpha") == 1
    assert await _count_tag_name(db_engine, owner_id, "beta") == 1


async def test_concurrent_reverse_order_absent_tag_inserts_do_not_500(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags insert-order-deadlock
    first = await auth_client.post(
        "/notes",
        json=_note_body(title="First", tags=[]),
    )
    assert first.status_code == 201
    first_id = NoteResponse.model_validate(first.json()).id

    second = await auth_client.post(
        "/notes",
        json=_note_body(title="Second", tags=[]),
    )
    assert second.status_code == 201
    second_id = NoteResponse.model_validate(second.json()).id

    owner_id = await _owner_id(auth_client)
    assert await _count_tag_name(db_engine, owner_id, "alpha") == 0
    assert await _count_tag_name(db_engine, owner_id, "beta") == 0

    lock_barrier = asyncio.Barrier(2)
    insert_barrier = asyncio.Barrier(2)
    original_lock = SqlNotesRepository._lock_tags_for_sync
    original_get = SqlNotesRepository._get_or_insert_tag
    inserts_by_repo: dict[int, int] = {}

    async def wait_then_lock(
        self: SqlNotesRepository,
        owner_id: int,
        names: list[str],
        previous_tag_ids: set[int],
    ) -> None:
        await asyncio.wait_for(lock_barrier.wait(), timeout=5)
        await original_lock(self, owner_id, names, previous_tag_ids)

    async def insert_then_wait_for_peer(
        self: SqlNotesRepository, owner_id: int, name: str
    ) -> TagsORM:
        inserts_by_repo[id(self)] = inserts_by_repo.get(id(self), 0) + 1
        if inserts_by_repo[id(self)] == 1:
            insert_task = asyncio.create_task(original_get(self, owner_id, name))
            await asyncio.wait_for(insert_barrier.wait(), timeout=5)
            return await insert_task
        return await original_get(self, owner_id, name)

    monkeypatch.setattr(SqlNotesRepository, "_lock_tags_for_sync", wait_then_lock)
    monkeypatch.setattr(
        SqlNotesRepository, "_get_or_insert_tag", insert_then_wait_for_peer
    )

    first_write, second_write = await asyncio.gather(
        auth_client.patch(f"/notes/{first_id}", json={"tags": ["alpha", "beta"]}),
        auth_client.patch(f"/notes/{second_id}", json={"tags": ["beta", "alpha"]}),
    )
    assert first_write.status_code == 200
    assert second_write.status_code == 200
    assert NoteResponse.model_validate(first_write.json()).tags == ["alpha", "beta"]
    assert NoteResponse.model_validate(second_write.json()).tags == ["alpha", "beta"]

    fetched_first = await auth_client.get(f"/notes/{first_id}")
    fetched_second = await auth_client.get(f"/notes/{second_id}")
    assert fetched_first.status_code == 200
    assert fetched_second.status_code == 200
    assert NoteResponse.model_validate(fetched_first.json()).tags == ["alpha", "beta"]
    assert NoteResponse.model_validate(fetched_second.json()).tags == ["alpha", "beta"]
    assert await _count_tag_name(db_engine, owner_id, "alpha") == 1
    assert await _count_tag_name(db_engine, owner_id, "beta") == 1


async def test_tag_insert_retries_until_row_is_locked_or_inserted(
    auth_client: AsyncClient,
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags insert-order-deadlock
    owner_id = await _owner_id(auth_client)
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    original_locked = SqlNotesRepository._locked_tag
    lookups = 0

    async def churn_then_lock(
        self: SqlNotesRepository, owner_id: int, name: str
    ) -> TagsORM | None:
        nonlocal lookups
        lookups += 1
        if lookups <= 8:
            if lookups % 2 == 1:
                async with factory() as winner, winner.begin():
                    winner.add(TagsORM(name=name, owner_id=owner_id))
                return None
            async with factory() as cleaner, cleaner.begin():
                await cleaner.execute(
                    delete(TagsORM).where(
                        TagsORM.owner_id == owner_id,
                        TagsORM.name == name,
                    )
                )
            return None
        return await original_locked(self, owner_id, name)

    monkeypatch.setattr(SqlNotesRepository, "_locked_tag", churn_then_lock)

    created = await auth_client.post("/notes", json=_note_body(tags=["churn"]))
    assert lookups > 6
    assert created.status_code == 201
    assert NoteResponse.model_validate(created.json()).tags == ["churn"]
    assert await _count_tag_name(db_engine, owner_id, "churn") == 1


async def test_tag_insert_reraises_non_unique_integrity_error(
    db_engine: AsyncEngine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # openspec: owner-scoped-note-tags insert-order-deadlock
    factory = async_sessionmaker(db_engine, expire_on_commit=False)
    original_locked = SqlNotesRepository._locked_tag
    lookups = 0

    async def stop_unbounded_retry(
        self: SqlNotesRepository, owner_id: int, name: str
    ) -> TagsORM | None:
        nonlocal lookups
        lookups += 1
        if lookups > 3:
            raise AssertionError("retried a non-unique integrity error")
        return await original_locked(self, owner_id, name)

    monkeypatch.setattr(SqlNotesRepository, "_locked_tag", stop_unbounded_retry)

    async with factory() as session:
        repo = SqlNotesRepository(session)
        with pytest.raises(IntegrityError) as raised:
            await repo._get_or_insert_tag(owner_id=2_147_483_647, name="ghost")
    assert "tags_owner_id_fkey" in str(raised.value)
