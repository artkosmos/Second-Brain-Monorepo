# openspec: persist-note-tags 2.1
import ast
from pathlib import Path

from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Table, UniqueConstraint

from app.modules.notes.models import TagsORM

_BACKEND = Path(__file__).resolve().parents[1]
_PARENT_REVISION = "8f86063b4746"


def test_tags_name_has_a_unique_constraint() -> None:
    # openspec: persist-note-tags 2.1
    # openspec: persist-note-tags 3.1
    table = TagsORM.__table__
    assert isinstance(table, Table)
    name_uniques = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, UniqueConstraint)
        and [column.name for column in constraint.columns] == ["name"]
    ]

    assert len(name_uniques) == 1
    assert name_uniques[0].name == "tags_name_key"


def test_alembic_head_creates_and_drops_unique_index_on_tags_name() -> None:
    # openspec: persist-note-tags 2.1
    script = ScriptDirectory.from_config(Config(str(_BACKEND / "alembic.ini")))
    heads = script.get_heads()

    assert len(heads) == 1
    head = script.get_revision(heads[0])
    assert head is not None
    assert head.down_revision == _PARENT_REVISION
    assert head.path is not None

    module = ast.parse(Path(head.path).read_text(encoding="utf-8"))
    upgrade = _function(module, "upgrade")
    downgrade = _function(module, "downgrade")
    created = _unique_constraint_on_tags_name(upgrade)
    dropped = _dropped_unique_constraint(downgrade)

    assert created is not None
    assert dropped == created


def _function(module: ast.Module, name: str) -> ast.FunctionDef:
    for node in module.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"missing {name}")


def _unique_constraint_on_tags_name(function: ast.FunctionDef) -> str | None:
    for call in _calls(function):
        if not _is_op_call(call, "create_unique_constraint"):
            continue
        if _const_str(_arg(call, 1)) != "tags":
            continue
        columns = _arg(call, 2)
        if not isinstance(columns, ast.List):
            continue
        if "name" not in {_const_str(item) for item in columns.elts}:
            continue
        return _const_str(_arg(call, 0))
    return None


def _dropped_unique_constraint(function: ast.FunctionDef) -> str | None:
    for call in _calls(function):
        if not _is_op_call(call, "drop_constraint"):
            continue
        if _const_str(_arg(call, 1)) != "tags":
            continue
        constraint_type = next(
            (
                _const_str(keyword.value)
                for keyword in call.keywords
                if keyword.arg == "type_"
            ),
            None,
        )
        if constraint_type != "unique":
            continue
        return _const_str(_arg(call, 0))
    return None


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
