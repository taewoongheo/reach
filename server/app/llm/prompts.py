from pathlib import Path
from string import Template


def load_prompt(path: Path, **values: str) -> str:
    """Read a prompt file and fill in its $names.

    It is read on every call, so an edited prompt takes effect without a restart.
    """
    return Template(path.read_text()).substitute(values)
