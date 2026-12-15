# openspec: t03-feature-modules 2.2
# openspec: persist-note-tags 1.1
from dataclasses import dataclass, field

# from typing import TypedDict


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
