"""Export or verify the FastAPI OpenAPI schema at docs/openapi.json."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def render_openapi_json() -> str:
    """Build deterministic formatted OpenAPI JSON from the FastAPI application."""
    repo_root = Path(__file__).resolve().parent.parent
    server_dir = repo_root / "server"
    if str(server_dir) not in sys.path:
        sys.path.insert(0, str(server_dir))

    from app.main import create_app

    schema = create_app().openapi()
    return json.dumps(schema, indent=2, sort_keys=True) + "\n"


def main(argv: list[str] | None = None) -> int:
    """Export OpenAPI JSON or verify docs/openapi.json matches the app schema."""
    parser = argparse.ArgumentParser(description="Export or verify docs/openapi.json.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify docs/openapi.json is present and matches current FastAPI schema.",
    )
    args = parser.parse_args(argv)

    repo_root = Path(__file__).resolve().parent.parent
    out_path = repo_root / "docs" / "openapi.json"
    expected = render_openapi_json()

    if args.check:
        if not out_path.is_file():
            print("OPENAPI CHECK FAILED: docs/openapi.json is missing.", file=sys.stderr)
            return 1
        actual = out_path.read_text(encoding="utf-8")
        if actual != expected:
            print(
                "OPENAPI CHECK FAILED: docs/openapi.json is out of date. "
                "Run: cd server && uv run python ../scripts/export_openapi.py",
                file=sys.stderr,
            )
            return 1
        print("OpenAPI schema check passed (docs/openapi.json is up to date).")
        return 0

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(expected, encoding="utf-8")
    print(f"Wrote {out_path} ({len(expected):,} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
