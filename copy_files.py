import json
import os
from pathlib import Path

ROOT_DIR = Path(".")
OUTPUT_FILE = Path("content/all_code.md")

EXCLUDED_DIRS = {
    "data",        # Skips app.sqlite and demo_jobs.json
    "__pycache__", # Skips compiled .pyc files
    ".git",
    ".venv",
    "content",     # Prevents reading the generated output file
}

EXCLUDED_FILES = {
    ".env",            # Important: prevents leaking secrets/API keys
    ".ds_store",
    "project_tree.md",
    "copy files.py",   # Update if you name this script differently
}

EXCLUDED_EXTENSIONS = {
    ".pyc",
    ".sqlite",
    ".db",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".csv",
    ".xlsx",
    ".xls",
    ".pdf",
    ".zip",
}

LANG_MAP = {
    ".py": "python",
    ".md": "markdown",
    ".json": "json",
    ".txt": "text",
    ".yaml": "yaml",
    ".yml": "yaml",
    ".toml": "toml",
    ".sh": "bash",
}


def should_exclude(file_path: Path) -> bool:
    return (
        file_path.name.lower() in EXCLUDED_FILES
        or file_path.suffix.lower() in EXCLUDED_EXTENSIONS
    )


def format_notebook(file_path: Path) -> str:
    """Extracts markdown and code cells from a .ipynb file into clean Markdown."""
    data = json.loads(file_path.read_text(encoding="utf-8"))
    parts = []
    for i, cell in enumerate(data.get("cells", []), start=1):
        cell_type = cell.get("cell_type")
        source = "".join(cell.get("source", []))
        if not source.strip():
            continue
        if cell_type == "markdown":
            parts.append(source.rstrip())
        elif cell_type == "code":
            parts.append(f"```python\n# Cell {i}\n{source.rstrip()}\n```")
    return "\n\n".join(parts)


def main():
    OUTPUT_FILE.parent.mkdir(parents=True, exist_ok=True)

    with open(OUTPUT_FILE, "w", encoding="utf-8") as out:
        for root, dirs, files in os.walk(ROOT_DIR):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDED_DIRS)
            files.sort()

            root_path = Path(root)

            for file in files:
                file_path = root_path / file
                if should_exclude(file_path):
                    continue

                relative_path = file_path.relative_to(ROOT_DIR)
                suffix = file_path.suffix.lower()

                try:
                    out.write(f"## FILE: `{relative_path}`\n\n")

                    if suffix == ".ipynb":
                        out.write(format_notebook(file_path))
                    else:
                        try:
                            content = file_path.read_text(encoding="utf-8")
                        except UnicodeDecodeError:
                            content = file_path.read_text(encoding="latin-1")

                        if suffix == ".md":
                            out.write(content.rstrip())
                        else:
                            lang = LANG_MAP.get(suffix, "")
                            out.write(f"```{lang}\n{content.rstrip()}\n```")

                    out.write("\n\n---\n\n")

                except Exception as e:
                    out.write(f"> **ERROR reading `{relative_path}`:** {e}\n\n---\n\n")

    print(f"✅ Done → {OUTPUT_FILE}")


if __name__ == "__main__":
    main()