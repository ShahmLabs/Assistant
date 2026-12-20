"""Local Markdown access for the owner's Obsidian vault."""
import os
import re
from pathlib import Path

from mcp.server.fastmcp import FastMCP

vault = Path("O:/Vault")
server = FastMCP("obsidian")


def note_path(relative: str) -> Path:
    path = Path(relative)
    if path.anchor or ":" in relative or path.suffix.lower() != ".md":
        raise ValueError("Use a relative Markdown path")
    current = vault
    for part in path.parts:
        current /= part
        if part.startswith(".") or part.endswith((" ", ".")) or current.is_symlink() or current.is_junction():
            raise ValueError("Hidden or linked paths are unavailable")
    if not current.resolve().is_relative_to(vault.resolve(strict=True)):
        raise ValueError("Outside the vault")
    return current


@server.tool()
def search_notes(query: str = "") -> list[dict]:
    """Search note names and Markdown text, or list notes with an empty query."""
    matches = []
    term = query.casefold()
    root = vault.resolve(strict=True)
    for file in root.rglob("*.md", case_sensitive=False):
        relative = file.relative_to(root).as_posix()
        try:
            path = note_path(relative)
            if not path.is_file():
                continue
            if term in relative.casefold():
                snippet = ""
            else:
                with path.open(encoding="utf-8-sig") as source:
                    snippet = next((line.strip()[:200] for line in source if term in line.casefold()), None)
                if snippet is None:
                    continue
        except (OSError, ValueError):
            continue
        matches.append({"path": relative, "snippet": snippet})
        if len(matches) == 50:
            break
    return matches


@server.tool()
def read_note(path: str, offset: int = 0) -> str:
    """Read up to 12000 characters of a vault note from a character offset."""
    if offset < 0:
        raise ValueError("Invalid offset")
    return note_path(path).read_text(encoding="utf-8-sig")[offset:offset + 12000]


@server.tool()
def create_note(title: str, markdown: str) -> str:
    """Create a new Markdown note under Assistant. Existing notes cannot be overwritten."""
    name = title.strip().removesuffix(".md")
    if not re.fullmatch(r"[\w ()'-]{1,120}", name) or os.path.isreserved(name):
        raise ValueError("Use a short plain note title")
    path = note_path(f"Assistant/{name}.md")
    path.parent.mkdir(exist_ok=True)
    with path.open("x", encoding="utf-8") as output:
        output.write(markdown)
    return path.relative_to(vault).as_posix()


if __name__ == "__main__":
    server.run(transport="stdio")
