# openspec: persist-note-tags 1.1
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.modules.notes.schemas import (
    NoteCreate,
    NotePatch,
    NoteResponse,
    NoteUpdate,
    normalize_tags,
)


def test_normalize_tags_trims_lowercases_dedupes_and_sorts() -> None:
    # openspec: persist-note-tags 1.1
    assert normalize_tags(["Work", " work ", "WORK", "a"]) == ["a", "work"]
    assert normalize_tags(["b", "a"]) == ["a", "b"]


def test_normalize_tags_rejects_whitespace_only() -> None:
    # openspec: persist-note-tags 1.1
    with pytest.raises(ValueError):
        normalize_tags(["   "])


def test_create_collapses_case_and_space_into_sorted_tags() -> None:
    # openspec: persist-note-tags 1.1
    note = NoteCreate(
        title="Title",
        content="Content",
        tags=["Work", " work ", "WORK", "a"],
    )

    assert note.tags == ["a", "work"]
    assert note.to_draft().tags == ["a", "work"]


def test_create_sorts_tags_and_does_not_keep_input_order() -> None:
    # openspec: persist-note-tags 1.1
    note = NoteCreate(title="Title", content="Content", tags=["b", "a"])

    assert note.tags == ["a", "b"]
    assert note.to_draft().tags == ["a", "b"]


def test_create_and_replace_default_tags_to_empty_list() -> None:
    # openspec: persist-note-tags 1.1
    created = NoteCreate(title="Title", content="Content")
    replaced = NoteUpdate(title="Title", content="Content")

    assert created.tags == []
    assert created.to_draft().tags == []
    assert replaced.tags == []
    assert replaced.to_update_draft(1).tags == []


def test_whitespace_only_tag_fails_schema_before_draft() -> None:
    # openspec: persist-note-tags 1.1
    with pytest.raises(ValidationError) as raised:
        NoteCreate(title="Title", content="Content", tags=["   "])

    assert any(error["loc"][0] == "tags" for error in raised.value.errors())

    with pytest.raises(ValidationError):
        NoteUpdate(title="Title", content="Content", tags=["   "])

    with pytest.raises(ValidationError):
        NotePatch(tags=["   "])


def test_patch_keeps_tags_none_when_field_is_absent() -> None:
    # openspec: persist-note-tags 1.1
    patched = NotePatch(title="Title")

    assert patched.tags is None
    assert "tags" not in patched.model_dump(exclude_unset=True)
    assert patched.to_patch_draft().tags is None


def test_patch_stores_normalized_tags_when_field_is_sent() -> None:
    # openspec: persist-note-tags 1.1
    patched = NotePatch(tags=["b", "a", "A"])
    dumped = patched.model_dump(exclude_unset=True)

    assert patched.tags == ["a", "b"]
    assert dumped["tags"] == ["a", "b"]
    assert patched.to_patch_draft().tags == ["a", "b"]


def test_patch_empty_list_is_present_on_the_draft() -> None:
    # openspec: persist-note-tags 1.1
    patched = NotePatch(tags=[])

    assert patched.model_dump(exclude_unset=True)["tags"] == []
    assert patched.to_patch_draft().tags == []


def test_response_returns_normalized_sorted_tags() -> None:
    # openspec: persist-note-tags 1.1
    now = datetime.now(UTC)
    response = NoteResponse(
        id=1,
        title="Title",
        content="Content",
        created_at=now,
        updated_at=now,
        tags=["Work", " work ", "WORK", "a"],
    )

    assert response.tags == ["a", "work"]


def test_response_omitted_tags_default_to_empty_list() -> None:
    # openspec: persist-note-tags 1.1
    now = datetime.now(UTC)

    class _NoteWithoutTags:
        id = 1
        title = "Title"
        content = "Content"
        created_at = now
        updated_at = now

    response = NoteResponse.model_validate(_NoteWithoutTags())

    assert response.tags == []
