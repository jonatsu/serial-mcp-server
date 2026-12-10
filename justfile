ruff := 'uv run ruff'

# Lint the repository, or only the given paths.
[positional-arguments]
lint *paths='.':
    {{ ruff }} check "$@"

# Format the repository in place, or only the given paths.
[positional-arguments]
format *paths='.':
    {{ ruff }} format "$@"

# Check formatting without rewriting anything, for the repository or only the given paths.
[positional-arguments]
format-check *paths='.':
    {{ ruff }} format --check "$@"

# Check that imports follow the package layers (contracts in pyproject.toml).
lint-imports:
    uv run lint-imports

# Type-check the package, tests, tools, and examples (settings in pyproject.toml, [tool.basedpyright]).
typecheck:
    uv run --extra test basedpyright

# Run the repository's lint, formatting, import-layer, and type checks.
check: lint format-check lint-imports typecheck

# Run the test suite, or pass pytest the given paths and options instead of `tests -q`.
[positional-arguments]
test *args:
    if [ "$#" -eq 0 ]; then set -- tests -q; fi; uv run --extra test python -m pytest "$@"

# Run every pre-commit hook on every file, as CI does; a commit runs them on its staged files only.
pre-commit:
    uv run pre-commit run --all-files

# Check the locked runtime dependencies for known vulnerabilities, as CI does before a release.
audit:
    #!/usr/bin/env bash
    set -euo pipefail
    requirements="$(mktemp)"
    trap 'rm -f "$requirements"' EXIT
    uv export --locked --no-default-groups --no-emit-project --format requirements-txt -o "$requirements" >/dev/null
    uv run pip-audit --strict --desc --disable-pip --require-hashes -r "$requirements"

# Run the slow end-to-end harness against the demo device (about 90 s).
integration:
    uv run python tests/integration/run.py
