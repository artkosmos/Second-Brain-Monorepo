# openspec: t03-feature-modules 2.2
# openspec: persist-note-tags 1.1
from datetime import datetime
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.modules.notes.types import NoteDraft, NotePatchDraft, NoteUpdateDraft

# Non-empty tag string. Trim and empty-after-trim live in normalize_tags.
Tag = Annotated[str, StringConstraints(min_length=1)]


def normalize_tags(tags: list[str]) -> list[str]:
    # openspec: persist-note-tags 1.1
    names = [tag.strip().lower() for tag in tags]
    if any(name == "" for name in names):
        raise ValueError("Tag is empty after trim")
    return list(dict.fromkeys(names))


class NoteCreate(BaseModel):
    """Request body for creating a note (POST /notes)."""

    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    tags: list[Tag] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, tags: list[str]) -> list[str]:
        return normalize_tags(tags)

    def to_draft(self) -> NoteDraft:
        return NoteDraft(title=self.title, content=self.content, tags=self.tags)


class NoteResponse(BaseModel):
    """API response contract for a note (what the client receives)."""

    model_config = ConfigDict(from_attributes=True)

    id: Annotated[int, Field(gt=0)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    created_at: datetime
    updated_at: datetime
    tags: list[Tag] = Field(default_factory=list)

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, tags: list[str]) -> list[str]:
        return normalize_tags(tags)


class NoteUpdate(NoteCreate):
    """Request body for full note replacement (PUT /notes/{id}).

    Same required fields as NoteCreate; id comes from the path.
    """

    def to_update_draft(self, note_id: int) -> NoteUpdateDraft:
        return NoteUpdateDraft(
            id=note_id,
            title=self.title,
            content=self.content,
            tags=self.tags,
        )


class NotePatch(BaseModel):
    """Request body for partial note update (PATCH /notes/{id}).

    Only sent fields are applied. At least one field is required.
    """

    title: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None
    ) = None
    content: (
        Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)] | None
    ) = None
    tags: list[Tag] | None = None

    @field_validator("tags")
    @classmethod
    def _normalize_tags(cls, tags: list[str] | None) -> list[str] | None:
        if tags is None:
            return None
        return normalize_tags(tags)

    @model_validator(mode="after")
    def at_least_one_field(self) -> NotePatch:
        """Reject an empty patch body (no fields were set)."""

        if not bool(self.model_dump(exclude_unset=True)):
            raise ValueError("At least one field is required")

        return self

    def to_patch_draft(self) -> NotePatchDraft:
        data = self.model_dump(exclude_unset=True)

        return NotePatchDraft(
            title=data.get("title"),
            content=data.get("content"),
            tags=data.get("tags"),
        )
