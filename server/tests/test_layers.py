"""Which folder may use which. Planning and making share the engine, and don't know each other."""

import ast
from pathlib import Path

import pytest

APP = Path(__file__).parents[1] / "app"


@pytest.mark.parametrize(
    ("folder", "others"),
    [
        ("common", {"engine", "planning", "making", "contents"}),
        ("engine", {"planning", "making", "contents"}),
        ("planning", {"making", "contents"}),
        ("making", {"planning"}),
    ],
)
def test_a_folder_does_not_use_the_ones_above_or_beside_it(folder, others):
    used = {
        (str(file.relative_to(APP)), module)
        for file in (APP / folder).rglob("*.py")
        for module in imported(file)
        if module.split(".")[1] in others
    }
    assert not used


def imported(file: Path) -> set[str]:
    """The modules of the app that a file imports, such as "app.engine.llm.client"."""
    modules = set()
    for node in ast.walk(ast.parse(file.read_text())):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules |= {f"{node.module}.{name.name}" for name in node.names}
        elif isinstance(node, ast.Import):
            modules |= {name.name for name in node.names}
    return {module for module in modules if module.startswith("app.")}
