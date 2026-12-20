#!/bin/sh
# Run the linter, the type checker and the tests. Nothing here contacts a printer.
set -eu
cd "$(dirname "$0")"

with_deps() {
    uv run --no-project --with-requirements label.py --with pytest==9.2.0 --with pyright==1.1.414 "$@"
}

uvx ruff@0.17.8 check .
uvx ruff@0.17.8 format --check .
with_deps pyright
with_deps pytest -q "$@"
