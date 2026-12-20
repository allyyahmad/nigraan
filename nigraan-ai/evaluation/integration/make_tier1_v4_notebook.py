"""Build the Tier-1 v4 training notebook from its source and the shared training modules.

    python evaluation/integration/make_tier1_v4_notebook.py      # from nigraan-ai/

`notebooks/src/tier1_v4.nb.txt` holds the cells (`# %%`, `# %% [markdown]`); a line
`# %% include: training/x.py` pastes that module in as a cell, so the notebook runs the same
code the tests check. Edit the source or the module, never the generated notebook.
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "notebooks" / "src" / "tier1_v4.nb.txt"
OUTPUT = ROOT / "notebooks" / "nigraan-tier1-training-v4.ipynb"


def module_cell(path: str) -> str:
    """A module's source as a notebook cell. `__future__` imports must lead a file, so drop them."""
    text = (ROOT / path).read_text(encoding="utf-8")
    lines = [line for line in text.splitlines() if not line.startswith("from __future__")]
    return f"# {path} (shared with the tests)\n" + "\n".join(lines).strip()


def cells() -> list[dict]:
    out: list[dict] = []
    kind, buffer = None, []

    def flush() -> None:
        if kind is None:
            return
        text = "\n".join(buffer).strip("\n")
        if kind == "markdown":
            out.append({"cell_type": "markdown", "metadata": {}, "source": text})
        else:
            ast.parse(text)
            out.append(
                {
                    "cell_type": "code",
                    "metadata": {},
                    "source": text,
                    "outputs": [],
                    "execution_count": None,
                }
            )

    for line in SOURCE.read_text(encoding="utf-8").splitlines():
        if line.startswith("# %%"):
            flush()
            buffer = []
            if line.startswith("# %% include: "):
                kind, buffer = "code", [module_cell(line.split(": ", 1)[1].strip())]
            else:
                kind = "markdown" if "[markdown]" in line else "code"
        else:
            buffer.append(line)
    flush()
    return out


def main() -> None:
    notebook = {
        "cells": cells(),
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    for n, cell in enumerate(notebook["cells"]):
        cell["id"] = f"cell-{n:02d}"
    OUTPUT.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(ROOT)}: {len(notebook['cells'])} cells")


if __name__ == "__main__":
    main()
