"""Run the ```python blocks of Markdown files in order, one namespace per file.

Usage: python scripts/check-doc-snippets.py docs/mesa-migration.md [...]
"""
import re
import sys
from pathlib import Path

FENCE = re.compile(r"^```python\n(.*?)^```", re.MULTILINE | re.DOTALL)


def main(paths):
    for path in map(Path, paths):
        text = path.read_text(encoding="utf-8")
        blocks = FENCE.findall(text)
        if not blocks:
            raise SystemExit(f"{path}: no python blocks found")
        namespace = {"__name__": "__doc_snippets__"}
        for number, source in enumerate(blocks, 1):
            line = text[:text.index(source)].count("\n") + 1
            try:
                exec(compile(source, f"{path}:{line}", "exec"), namespace)
            except Exception:
                print(f"{path}: block {number} (line {line}) failed", file=sys.stderr)
                raise
        print(f"{path}: {len(blocks)} blocks ran")


if __name__ == "__main__":
    main(sys.argv[1:])
