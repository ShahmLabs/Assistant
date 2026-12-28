"""Local Markdown access for the owner's Obsidian vault."""
import os
import re
from pathlib import Path
import secrets
import time

from mcp.server.fastmcp import FastMCP

vault = Path(os.environ.get("OBSIDIAN_VAULT", "O:/Vault"))
host = os.getenv("ASSISTANT_HOST")
settings = Path(__file__).resolve().parents[1] / ".env"
if not host and settings.exists():
    host = next((line.split("=", 1)[1] for line in settings.read_text().splitlines()
                 if line.startswith("ASSISTANT_HOST=")), None)
if not host or not re.fullmatch(r"[A-Za-z0-9.-]+", host):
    raise ValueError("Set ASSISTANT_HOST to a DNS name")
links = Path(os.getenv("ASSISTANT_ROOT", "D:/AI/Assistant")) / "state/note-links"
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
def link_note(path: str) -> str:
    """Get a clickable Markdown link to an existing Obsidian note by vault-relative path. Return it unchanged. Private read-only link expires in 30 minutes."""
    file = note_path(path)
    if not file.is_file() and len(Path(path).parts) == 1:
        matches = []
        for candidate in vault.rglob("*.md", case_sensitive=False):
            if candidate.name.casefold() != file.name.casefold():
                continue
            try:
                match = note_path(candidate.relative_to(vault).as_posix())
                if match.is_file():
                    matches.append(match)
            except (OSError, ValueError):
                continue
            if len(matches) > 1:
                raise ValueError("Multiple notes have that name. Search and ask which folder to use.")
        if matches:
            file = matches[0]
    if not file.is_file():
        raise ValueError("Search notes for the exact path first")
    file = file.resolve(strict=True)
    links.mkdir(exist_ok=True)
    for old in links.glob("*.link"):
        try:
            if old.stat().st_mtime < time.time() - 1800:
                old.unlink(missing_ok=True)
        except FileNotFoundError:
            continue
    token = secrets.token_urlsafe(18)
    with (links / f"{token}.link").open("x", encoding="utf-8") as target:
        target.write(str(file))
    label = re.sub(r"([\\[\]*_<>])", r"\\\1", file.stem)
    # A URL fragment keeps this short-lived capability out of HTTP access logs and link previews.
    return f"[{label}](https://{host}:9446/plugins/awac-voice/note#{token})"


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
