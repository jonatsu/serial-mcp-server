"""Protocol spec management for serial devices.

Stores and indexes device protocol specs in a `.serial_mcp/` directory.
No serial imports — pure filesystem + YAML.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from serial_mcp_server.specs.frontmatter import compute_spec_id, parse_frontmatter, validate_spec_meta

INDEX_FILE = "index.json"
SPECS_SUBDIR = "specs"
# Snippets that spec search returns when the caller gives no k. A larger k is honored, so this is a default, not
# a limit.
DEFAULT_SEARCH_K = 10


def _ensure_spec_dir(spec_root: Path) -> None:
    """Create the spec directory structure lazily."""
    spec_root.mkdir(parents=True, exist_ok=True)
    (spec_root / SPECS_SUBDIR).mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# Index management
# ---------------------------------------------------------------------------


class SpecIndexError(Exception):
    """The spec index exists but cannot be read, so no operation may trust or replace it."""


def _load_index(spec_root: Path) -> dict[str, Any]:
    """Load the index.json; a missing index is empty.

    Raises ``SpecIndexError`` when the file cannot be read or is not a JSON object. Treating it as empty would let
    the next registration overwrite it and drop every other entry without a word.
    """
    index_path = spec_root / INDEX_FILE
    if not index_path.exists():
        return {}
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as exc:
        raise SpecIndexError(_index_error_message(index_path, str(exc))) from exc
    if not isinstance(index, dict):
        raise SpecIndexError(_index_error_message(index_path, "it does not hold a JSON object"))
    return index


def _index_error_message(index_path: Path, reason: str) -> str:
    return (
        f"The spec index {index_path} cannot be used: {reason}. Fix the file, or delete it to start a new index; "
        "deleting it forgets every registration, and serial.spec.register adds specs back."
    )


def _save_index(spec_root: Path, index: dict[str, Any]) -> None:
    """Write the index.json."""
    index_path = spec_root / INDEX_FILE
    index_path.write_text(
        json.dumps(index, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# Core operations
# ---------------------------------------------------------------------------


def _project_root(spec_root: Path) -> Path:
    """Return the project root (parent of ``.serial_mcp/``)."""
    return spec_root.resolve().parent


def register_spec(spec_root: Path, path: str | Path) -> dict[str, Any]:
    """Register a spec file in the index.

    Validates front-matter, computes spec_id, and updates the index.
    Returns the indexed metadata dict.

    Raises ``FileNotFoundError`` if the file doesn't exist.
    Raises ``ValueError`` if the path is outside the project or front-matter is invalid.
    """
    file_path = Path(path).resolve()

    project = _project_root(spec_root)
    if project not in file_path.parents and file_path != project:
        raise ValueError(f"Spec path must be inside the project directory ({project}) — got {path}")

    if not file_path.exists():
        raise FileNotFoundError(f"Spec file not found: {file_path}")

    content = file_path.read_text(encoding="utf-8")
    meta, _body = parse_frontmatter(content)

    errors = validate_spec_meta(meta)
    if errors:
        raise ValueError(f"Invalid spec front-matter: {'; '.join(errors)}")

    spec_id = compute_spec_id(file_path)
    _ensure_spec_dir(spec_root)

    index = _load_index(spec_root)
    entry: dict[str, Any] = {
        "spec_id": spec_id,
        "path": str(file_path),
        "name": meta["name"],
        "kind": meta["kind"],
    }
    index[spec_id] = entry
    _save_index(spec_root, index)

    return entry


def list_specs(spec_root: Path) -> list[dict[str, Any]]:
    """Return all indexed specs with their metadata."""
    index = _load_index(spec_root)
    return list(index.values())


def read_spec(spec_root: Path, spec_id: str) -> dict[str, Any]:
    """Read full spec content + path + metadata.

    ``content`` is the whole file once, front matter included, so its line numbers match ``search_spec``'s.

    Raises ``KeyError`` if the spec_id is not in the index.
    Raises ``FileNotFoundError`` if the file no longer exists.
    """
    index = _load_index(spec_root)

    if spec_id not in index:
        raise KeyError(f"Unknown spec_id: {spec_id}")

    entry = index[spec_id]
    file_path = Path(entry["path"]).resolve()

    project = _project_root(spec_root)
    if project not in file_path.parents and file_path != project:
        raise ValueError(f"Spec path in index points outside the project directory: {file_path}")

    if not file_path.exists():
        raise FileNotFoundError(f"Spec file missing: {file_path}")

    content = file_path.read_text(encoding="utf-8")
    meta, _body = parse_frontmatter(content)

    return {
        "spec_id": spec_id,
        "path": str(file_path),
        "meta": meta,
        "content": content,
    }


def search_spec(spec_root: Path, spec_id: str, query: str, k: int = DEFAULT_SEARCH_K) -> list[dict[str, Any]]:
    """Search a spec's content line-by-line for query terms.

    Returns up to *k* snippets with line numbers and context.
    Scoring: count of query terms found per line (case-insensitive).

    The query splits on whitespace, and a term matches as a substring, not a whole word. Only the best *k*
    lines come back (``DEFAULT_SEARCH_K`` unless the caller passes another), highest score first and then in file order,
    so a broad query can leave later matches out.
    """
    spec_data = read_spec(spec_root, spec_id)
    content = spec_data["content"]
    lines = content.splitlines()

    terms = query.lower().split()
    if not terms:
        return []

    scored: list[tuple[int, int, str]] = []  # (score, line_num, line)
    for i, line in enumerate(lines):
        line_lower = line.lower()
        score = sum(1 for term in terms if term in line_lower)
        if score > 0:
            scored.append((score, i + 1, line))

    # Sort by score descending, then by line number ascending
    scored.sort(key=lambda x: (-x[0], x[1]))
    scored = scored[:k]

    results: list[dict[str, Any]] = []
    for score, line_num, line in scored:
        # Gather context (1 line before and after)
        context_lines: list[str] = []
        for offset in range(-1, 2):
            idx = line_num - 1 + offset  # 0-based
            if 0 <= idx < len(lines):
                context_lines.append(f"{idx + 1}: {lines[idx]}")

        results.append(
            {
                "line": line_num,
                "text": line,
                "score": score,
                "context": "\n".join(context_lines),
            }
        )

    return results


def suggest_spec_path(spec_root: Path, device_name: str | None = None) -> Path:
    """Return a suggested file path for a new spec inside .serial_mcp/specs/."""
    slug = "my-device"
    if device_name:
        slug = re.sub(r"[^a-z0-9]+", "-", device_name.lower()).strip("-")
    return spec_root / SPECS_SUBDIR / f"{slug}.md"


# ---------------------------------------------------------------------------
# Template
# ---------------------------------------------------------------------------


def get_template(device_name: str | None = None) -> str:
    """Return a pre-filled markdown template for a new spec."""
    name_line = f'name: "{device_name} Protocol"' if device_name else 'name: "My Device Protocol"'

    return f"""---
kind: serial-protocol
{name_line}
---

# {device_name or "My Device"} Serial Protocol

## Overview

Brief description of the device and its serial protocol.

## Connection Settings

- **Port**: `/dev/ttyUSB0` or `COM3` (how to identify the correct port)
- **Baud rate**: 115200
- **Data bits**: 8
- **Parity**: None
- **Stop bits**: 1
- **Encoding**: UTF-8
- **Line terminator**: `\\r\\n`

## Message Format

How messages are structured (text lines, binary frames, etc.).

### Incoming (device → host)

- **Format**: one line per message, newline-terminated
- **Example**: `OK\\r\\n`

### Outgoing (host → device)

- **Format**: command string followed by newline
- **Example**: `AT+VERSION\\n`

## Commands

### Command Name

- **Send**: `COMMAND_STRING`
- **Response**: Description of expected response
- **Example**:
  ```
  > AT+VERSION
  < v1.0.0
  ```

## Flows

Multi-step sequences that may involve multiple commands or timing requirements.

### Flow Name

1. Send `INIT` — initialize device
2. Wait for `READY` response
3. Send `START` — begin operation

<!-- Example reset flow:
### Reset Device
1. Pulse DTR low for 100ms — triggers hardware reset
2. Wait 500ms for boot
3. Read until `READY` — device sends banner on boot
-->

## Notes

Additional protocol notes, quirks, or implementation details.
"""
