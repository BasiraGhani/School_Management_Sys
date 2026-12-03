"""Command-line tasks: `uv run python -m app.cli <command>` (CLAUDE.md §5).

Commands:
    export-openapi [--output PATH]   write the API's OpenAPI schema as JSON (default: stdout)

Later tasks add create-admin, seed-reference, seed-demo and backup.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.main import create_app


def openapi_schema() -> dict[str, Any]:
    """The schema of the API as built by `create_app()`.

    Built from development settings so the result does not depend on the local environment
    (`ENV=production` disables the docs routes but not the schema itself).
    """
    app = create_app(Settings(_env_file=None, ENV="development"))
    return app.openapi()


def render_openapi() -> str:
    """Stable JSON text: sorted keys and a trailing newline, so regenerating gives no diff."""
    return json.dumps(openapi_schema(), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def _export_openapi(args: argparse.Namespace) -> int:
    text = render_openapi()
    if args.output is None:
        sys.stdout.write(text)
    else:
        path = Path(args.output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        sys.stderr.write(f"OpenAPI schema written to {path}\n")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True, metavar="command")

    export = commands.add_parser("export-openapi", help="write the OpenAPI schema as JSON")
    export.add_argument("--output", "-o", help="file to write (default: standard output)")
    export.set_defaults(handler=_export_openapi)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result: int = args.handler(args)
    return result


if __name__ == "__main__":
    raise SystemExit(main())
