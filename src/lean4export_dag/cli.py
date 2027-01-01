"""CLI entry point for lean4export-dag.

Supports both subcommands and legacy flat invocation:
  - `lean4export-dag extract --zst-path ...` (or legacy `lean4export-dag --zst-path ...`)
  - `lean4export-dag cleanroom --db-path ... --comparator-json ... --out-dir ...`
  - `lean4export-dag verify-cleanroom --out-dir ... [--blocklist ...]`
"""

from __future__ import annotations

import sys

from lean4export_dag import cleanroom, stream


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0] == "cleanroom":
        return cleanroom.main(args[1:])
    if args and args[0] == "verify-cleanroom":
        return cleanroom.verify_main(args[1:])
    if args and args[0] == "extract":
        return stream.main(args[1:])
    return stream.main(args)


if __name__ == "__main__":
    raise SystemExit(main())
