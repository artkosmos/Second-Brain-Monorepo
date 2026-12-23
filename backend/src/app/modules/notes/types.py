# openspec: t03-feature-modules 2.2
# openspec: persist-note-tags 1.1
# openspec: persist-note-tags 3.1
from dataclasses import dataclass, field
from datetime import datetime


@dataclass(kw_only=True)
class NoteDraft:
    title: str
    content: str
    tags: list[str] = field(default_factory=list)


@dataclass(kw_only=True)
class NoteUpdateDraft(NoteDraft):
    id: int


@dataclass(kw_only=True)
class NotePatchDraft:
    title: str | None = None
    content: str | None = None
    tags: list[str] | None = None


@dataclass(kw_only=True)
class NoteRecord:
    # openspec: persist-note-tags 3.1
    id: int
    title: str
    content: str
    owner_id: int
    created_at: datetime
    updated_at: datetime
    tags: list[str]
