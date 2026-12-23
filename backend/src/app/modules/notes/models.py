# openspec: t03-feature-modules 2.2
# openspec: persist-note-tags 2.1
from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, MappedAsDataclass, mapped_column

from app.core.db import Base, created_at_datetime, int_pk, updated_at_datetime


class NotesORM(MappedAsDataclass, Base, kw_only=True):
    __tablename__ = "notes"

    id: Mapped[int_pk] = mapped_column(init=False)
    title: Mapped[str]
    content: Mapped[str]
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    created_at: Mapped[created_at_datetime] = mapped_column(init=False)
    updated_at: Mapped[updated_at_datetime] = mapped_column(init=False)


class TagsORM(Base):
    # openspec: persist-note-tags 2.1
    # openspec: owner-scoped-note-tags 1.1
    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("owner_id", "name", name="tags_owner_id_name_key"),
    )

    id: Mapped[int_pk]
    name: Mapped[str]
    owner_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
    )
    created_at: Mapped[created_at_datetime]


class TagsToNoteORM(Base):
    __tablename__ = "tags_notes"

    note_id: Mapped[int] = mapped_column(
        ForeignKey("notes.id", ondelete="CASCADE"),
        primary_key=True,
    )
    tag_id: Mapped[int] = mapped_column(
        ForeignKey("tags.id", ondelete="CASCADE"),
        primary_key=True,
    )
