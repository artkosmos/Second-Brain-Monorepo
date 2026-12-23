# openspec: persist-note-tags 2.1
# openspec: owner-scoped-note-tags final-review
import ast
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Table, UniqueConstraint

from app.modules.notes.models import TagsORM

_BACKEND = Path(__file__).resolve().parents[1]
_PARENT_REVISION = "c4e91a7b2d08"


def test_tags_are_unique_per_owner() -> None:
    # openspec: persist-note-tags 2.1
    # openspec: persist-note-tags 3.1
    # openspec: owner-scoped-note-tags 1.1
    # openspec: owner-scoped-note-tags final-review
    table = TagsORM.__table__
    assert isinstance(table, Table)

    name_only_uniques = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
        and [column.name for column in constraint.columns] == ["name"]
    ]
    name_only_unique_indexes = [
        index
        for index in table.indexes
        if index.unique and [column.name for column in index.columns] == ["name"]
    ]
    owner_name_uniques = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
        and [column.name for column in constraint.columns] == ["owner_id", "name"]
    ]
    owner_id = table.c.owner_id
    owner_foreign_keys = list(owner_id.foreign_keys)

    assert name_only_uniques == []
    assert name_only_unique_indexes == []
    assert table.c.name.unique is not True
    assert len(owner_name_uniques) == 1
    assert owner_name_uniques[0].name == "tags_owner_id_name_key"
    assert owner_id.nullable is False
    assert len(owner_foreign_keys) == 1
    owner_foreign_key = owner_foreign_keys[0]
    assert owner_foreign_key.column.table.name == "users"
    assert owner_foreign_key.column.name == "id"
    assert owner_foreign_key.ondelete == "CASCADE"


def test_alembic_head_scopes_tag_uniqueness_to_owner() -> None:
    # openspec: persist-note-tags 2.1
    # openspec: owner-scoped-note-tags 1.2
    # openspec: owner-scoped-note-tags final-review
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

    assert _upgrade_steps(upgrade) == [
        "drop_tags_name_key",
        "add_nullable_owner_id",
        "insert_owned_tags",
        "rewire_tag_links",
        "delete_unowned_tags",
        "set_owner_id_not_null",
        "create_owner_foreign_key",
        "create_owner_name_unique",
    ]
    assert _drops_unique_constraint(upgrade, "tags_name_key")
    assert _adds_nullable_owner_id_column(upgrade)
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

    assert _downgrade_steps(downgrade) == [
        "drop_owner_name_unique",
        "drop_owner_foreign_key",
        "drop_owner_id",
    ]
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
    # openspec: owner-scoped-note-tags final-review
    return _dropped_constraint(function, "unique")


def _drops_unique_constraint(function: ast.FunctionDef, name: str) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    return _dropped_constraint(function, "unique") == name


def _dropped_constraint(function: ast.FunctionDef, constraint_type: str) -> str | None:
    # openspec: owner-scoped-note-tags final-review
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


def _adds_nullable_owner_id_column(function: ast.FunctionDef) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    # openspec: owner-scoped-note-tags final-review
    for call in _calls(function):
        if not _is_op_call(call, "add_column"):
            continue
        if _const_str(_arg(call, 0)) != "tags":
            continue
        column = _arg(call, 1)
        if _column_name(column) != "owner_id":
            continue
        if not isinstance(column, ast.Call):
            continue
        nullable = next(
            (keyword.value for keyword in column.keywords if keyword.arg == "nullable"),
            None,
        )
        if isinstance(nullable, ast.Constant) and nullable.value is True:
            return True
    return False


def _creates_owner_foreign_key(function: ast.FunctionDef) -> bool:
    # openspec: owner-scoped-note-tags 1.2
    # openspec: owner-scoped-note-tags final-review
    for call in _calls(function):
        if not _is_op_call(call, "create_foreign_key"):
            continue
        if _const_str(_arg(call, 0)) != "tags_owner_id_fkey":
            continue
        if _const_str(_arg(call, 1)) != "tags":
            continue
        if _const_str(_arg(call, 2)) != "users":
            continue
        if _const_str_list(_arg(call, 3)) != ["owner_id"]:
            continue
        if _const_str_list(_arg(call, 4)) != ["id"]:
            continue
        ondelete = next(
            (
                _const_str(keyword.value)
                for keyword in call.keywords
                if keyword.arg == "ondelete"
            ),
            None,
        )
        if ondelete == "CASCADE":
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


def _upgrade_steps(function: ast.FunctionDef) -> list[str]:
    # openspec: owner-scoped-note-tags final-review
    return _schema_steps(function, upgrade=True)


def _downgrade_steps(function: ast.FunctionDef) -> list[str]:
    # openspec: owner-scoped-note-tags final-review
    return _schema_steps(function, upgrade=False)


def _schema_steps(function: ast.FunctionDef, *, upgrade: bool) -> list[str]:
    # openspec: owner-scoped-note-tags final-review
    steps: list[tuple[int, str]] = []
    for node in ast.walk(function):
        if not isinstance(node, ast.Call):
            continue
        step = _upgrade_step(node) if upgrade else _downgrade_step(node)
        if step is not None:
            steps.append((node.lineno, step))
    steps.sort()
    return [step for _, step in steps]


def _upgrade_step(call: ast.Call) -> str | None:
    # openspec: owner-scoped-note-tags final-review
    if _is_op_call(call, "drop_constraint") and _const_str(_arg(call, 0)) == (
        "tags_name_key"
    ):
        return "drop_tags_name_key"
    if _is_op_call(call, "add_column") and _column_name(_arg(call, 1)) == "owner_id":
        return "add_nullable_owner_id"
    sql = _sql_text(call)
    if sql is not None:
        if "INSERT INTO tags" in sql:
            return "insert_owned_tags"
        if "UPDATE tags_notes" in sql:
            return "rewire_tag_links"
        if "DELETE FROM tags" in sql and "owner_id IS NULL" in sql:
            return "delete_unowned_tags"
    if _is_op_call(call, "alter_column") and _const_str(_arg(call, 1)) == "owner_id":
        return "set_owner_id_not_null"
    if (
        _is_op_call(call, "create_foreign_key")
        and _const_str(_arg(call, 0)) == "tags_owner_id_fkey"
    ):
        return "create_owner_foreign_key"
    if (
        _is_op_call(call, "create_unique_constraint")
        and _const_str(_arg(call, 0)) == "tags_owner_id_name_key"
    ):
        return "create_owner_name_unique"
    return None


def _downgrade_step(call: ast.Call) -> str | None:
    # openspec: owner-scoped-note-tags final-review
    if _is_op_call(call, "drop_constraint") and _const_str(_arg(call, 0)) == (
        "tags_owner_id_name_key"
    ):
        return "drop_owner_name_unique"
    if _is_op_call(call, "drop_constraint") and _const_str(_arg(call, 0)) == (
        "tags_owner_id_fkey"
    ):
        return "drop_owner_foreign_key"
    if _is_op_call(call, "drop_column") and _const_str(_arg(call, 1)) == "owner_id":
        return "drop_owner_id"
    return None


def _sql_text(call: ast.Call) -> str | None:
    # openspec: owner-scoped-note-tags final-review
    function = call.func
    if not (
        isinstance(function, ast.Attribute)
        and function.attr == "text"
        and isinstance(function.value, ast.Name)
        and function.value.id == "sa"
    ):
        return None
    if not call.args:
        return None
    return _const_str(call.args[0])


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


def _const_str_list(node: ast.expr) -> list[str] | None:
    # openspec: owner-scoped-note-tags final-review
    if not isinstance(node, ast.List):
        return None
    values: list[str] = []
    for item in node.elts:
        value = _const_str(item)
        if value is None:
            return None
        values.append(value)
    return values
