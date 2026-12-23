# openspec: persist-note-tags 2.1
import ast
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Table, UniqueConstraint

from app.modules.notes.models import TagsORM

_BACKEND = Path(__file__).resolve().parents[1]
_PARENT_REVISION = "c4e91a7b2d08"


def test_tags_name_has_a_unique_constraint() -> None:
    # openspec: persist-note-tags 2.1
    # openspec: persist-note-tags 3.1
    # openspec: owner-scoped-note-tags 1.1
    table = TagsORM.__table__
    assert isinstance(table, Table)
    owner_name_uniques = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
        and [column.name for column in constraint.columns] == ["owner_id", "name"]
    ]

    assert len(owner_name_uniques) == 1
    assert owner_name_uniques[0].name == "tags_owner_id_name_key"


def test_alembic_head_creates_and_drops_unique_index_on_tags_name() -> None:
    # openspec: persist-note-tags 2.1
    # openspec: owner-scoped-note-tags 1.2
    script = ScriptDirectory.from_config(Config(str(_BACKEND / "alembic.ini")))
    heads = script.get_heads()

    assert len(heads) == 1
    head = script.get_revision(heads[0])
    assert head is not None
    assert head.down_revision == _PARENT_REVISION
    assert head.path is not None

    source = Path(head.path).read_text(encoding="utf-8")
    module = ast.parse(source)
    upgrade = _function(module, "upgrade")
    downgrade = _function(module, "downgrade")
    upgrade_text = ast.get_source_segment(source, upgrade)
    downgrade_text = ast.get_source_segment(source, downgrade)
    assert upgrade_text is not None
    assert downgrade_text is not None

    assert _drops_unique_constraint(upgrade, "tags_name_key")
    assert _adds_owner_id_column(upgrade)
    created = _unique_constraint_on_owner_and_name(upgrade)
    dropped = _dropped_unique_constraint(downgrade)

    assert created == "tags_owner_id_name_key"
    assert dropped == created
    assert _creates_owner_foreign_key(upgrade)
    assert _sets_owner_id_not_null(upgrade)

    # Split a shared name: insert owned copies from existing links, then rewire.
    assert "INSERT INTO tags" in upgrade_text
    assert "notes.owner_id" in upgrade_text
    assert "UPDATE tags_notes" in upgrade_text
    # Drop a tag with no links: originals stay owner_id NULL and are deleted.
    assert "DELETE FROM tags" in upgrade_text
    assert "owner_id IS NULL" in upgrade_text

    assert _drops_foreign_key(downgrade, "tags_owner_id_fkey")
    assert _drops_owner_id_column(downgrade)
    assert "tags_name_key" not in downgrade_text
    assert "INSERT INTO tags" not in downgrade_text


def _function(module: ast.Module, name: str) -> ast.FunctionDef:
    for node in module.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"missing {name}")


def _unique_constraint_on_owner_and_name(function: ast.FunctionDef) -> str | None:
    # openspec: owner-scoped-note-tags 1.2
    for call in _calls(function):
        if not _is_op_call(call, "create_unique_constraint"):
            continue
        if _const_str(_arg(call, 1)) != "tags":
            continue
        columns = _arg(call, 2)
        if not isinstance(columns, ast.List):
            continue
        if [_const_str(item) for item in columns.elts] != ["owner_id", "name"]:
            continue
        return _const_str(_arg(call, 0))
    return None


def _dropped_unique_constraint(function: ast.FunctionDef) -> str | None:
    return _dropped_constraint(function, "unique")


def _drops_unique_constraint(function: ast.FunctionDef, name: str) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    return _dropped_constraint(function, "unique") == name


def _dropped_constraint(function: ast.FunctionDef, constraint_type: str) -> str | None:
    for call in _calls(function):
        if not _is_op_call(call, "drop_constraint"):
            continue
        if _const_str(_arg(call, 1)) != "tags":
            continue
        dropped_type = next(
            (
                _const_str(keyword.value)
                for keyword in call.keywords
                if keyword.arg == "type_"
            ),
            None,
        )
        if dropped_type != constraint_type:
            continue
        return _const_str(_arg(call, 0))
    return None


def _adds_owner_id_column(function: ast.FunctionDef) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    for call in _calls(function):
        if not _is_op_call(call, "add_column"):
            continue
        if _const_str(_arg(call, 0)) != "tags":
            continue
        if _column_name(_arg(call, 1)) == "owner_id":
            return True
    return False


def _creates_owner_foreign_key(function: ast.FunctionDef) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    for call in _calls(function):
        if not _is_op_call(call, "create_foreign_key"):
            continue
        if _const_str(_arg(call, 0)) != "tags_owner_id_fkey":
            continue
        if _const_str(_arg(call, 1)) != "tags":
            continue
        if _const_str(_arg(call, 2)) != "users":
            continue
        return True
    return False


def _sets_owner_id_not_null(function: ast.FunctionDef) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    for call in _calls(function):
        if not _is_op_call(call, "alter_column"):
            continue
        if _const_str(_arg(call, 0)) != "tags":
            continue
        if _const_str(_arg(call, 1)) != "owner_id":
            continue
        nullable = next(
            (keyword.value for keyword in call.keywords if keyword.arg == "nullable"),
            None,
        )
        if isinstance(nullable, ast.Constant) and nullable.value is False:
            return True
    return False


def _drops_foreign_key(function: ast.FunctionDef, name: str) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    return _dropped_constraint(function, "foreignkey") == name


def _drops_owner_id_column(function: ast.FunctionDef) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    for call in _calls(function):
        if not _is_op_call(call, "drop_column"):
            continue
        if _const_str(_arg(call, 0)) != "tags":
            continue
        if _const_str(_arg(call, 1)) == "owner_id":
            return True
    return False


def _column_name(node: ast.expr) -> str | None:
    if not isinstance(node, ast.Call) or not node.args:
        return None
    return _const_str(node.args[0])


def _calls(function: ast.FunctionDef) -> list[ast.Call]:
    return [node for node in ast.walk(function) if isinstance(node, ast.Call)]


def _is_op_call(call: ast.Call, name: str) -> bool:
    function = call.func
    return (
        isinstance(function, ast.Attribute)
        and function.attr == name
        and isinstance(function.value, ast.Name)
        and function.value.id == "op"
    )


def _arg(call: ast.Call, index: int) -> ast.expr:
    return call.args[index]


def _const_str(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None
