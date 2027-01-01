#!/usr/bin/env python3
"""Fail-closed sanitization, schema, and checksum gate for clean-room release artifacts."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import pathlib
import re
import sys

import zstandard as zstd

FORBIDDEN_DATA_PATTERNS = [
    re.compile(rb"[A-Za-z]:\\"),                          # Windows drive letters (single backslash)
    re.compile(rb"/Users/"),                              # macOS user homes
    re.compile(rb"/home/"),                               # Linux user homes
    re.compile(rb"@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"),        # Email / account strings
    re.compile(rb"https?://"),                            # URLs inside CSV data columns
    re.compile(rb"\.duckdb"),                             # Local DB filenames
    re.compile(rb"\.py\b"),                               # Local script filenames
]

SCHEMA_ALLOWLIST = {
    "declarations_stmt.csv.zst": {
        "header": ["decl_id", "kind", "safety", "is_compiler_generated"],
        "cols": 4,
    },
    "dep_edges_stmt.csv.zst": {
        "header": ["src_decl_id", "dst_decl_id", "edge_role", "target_scope"],
        "cols": 4,
    },
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_blocklist(blocklist_path: pathlib.Path | None) -> list[re.Pattern[bytes]]:
    if not blocklist_path or not blocklist_path.is_file():
        return []
    pats: list[re.Pattern[bytes]] = []
    for line in blocklist_path.read_text(encoding="utf-8").splitlines():
        term = line.strip()
        if term and not term.startswith("#"):
            pats.append(re.compile(re.escape(term.encode("utf-8")), re.I))
    return pats


def scan_blocklist(name: str, data: bytes, extra_patterns: list[re.Pattern[bytes]]) -> None:
    for pat in extra_patterns:
        m = pat.search(data)
        if m:
            print(f"FAIL [{name}]: Operator blocklist term matched.")
            sys.exit(1)


def verify_csv_archive(archive_path: pathlib.Path, extra_patterns: list[re.Pattern[bytes]]) -> tuple[int, str]:
    raw_compressed = archive_path.read_bytes()
    archive_sha = sha256_bytes(raw_compressed)
    dctx = zstd.ZstdDecompressor()
    raw_decompressed = dctx.decompress(raw_compressed, max_output_size=500_000_000)

    if b"\r" in raw_decompressed:
        print(f"FAIL [{archive_path.name}]: Found CR (0x0D) byte; must be pure LF.")
        sys.exit(1)

    try:
        decoded_text = raw_decompressed.decode("utf-8")
    except UnicodeDecodeError as err:
        print(f"FAIL [{archive_path.name}]: Invalid UTF-8: {err}")
        sys.exit(1)

    for pat in FORBIDDEN_DATA_PATTERNS:
        if pat.search(raw_decompressed):
            print(f"FAIL [{archive_path.name}]: Forbidden data pattern matched: {pat.pattern!r}")
            sys.exit(1)
    scan_blocklist(archive_path.name, raw_decompressed, extra_patterns)

    expected = SCHEMA_ALLOWLIST[archive_path.name]
    reader = csv.reader(io.StringIO(decoded_text))
    header = next(reader, None)
    if header != expected["header"]:
        print(f"FAIL [{archive_path.name}]: Header mismatch {header} != {expected['header']}")
        sys.exit(1)

    row_count = 0
    seen_edge_scopes: dict[str, str] = {}
    protected_library_prefixes = (
        "Nat", "Int", "Rat", "Real", "Complex", "Classical.choice", "Quot.sound", "propext",
        "Max", "IsField", "multiplicity", "Rep",
        "AlgebraicGeometry.Scheme", "AlgebraicGeometry.IsProper", "AlgebraicGeometry.IsAffine",
    )
    for line_idx, row in enumerate(reader, start=2):
        row_count += 1
        if len(row) != expected["cols"]:
            print(f"FAIL [{archive_path.name}]: Malformed row at line {line_idx}: {row}")
            sys.exit(1)
        if archive_path.name == "dep_edges_stmt.csv.zst":
            dst, scope = row[1], row[3]
            if dst in seen_edge_scopes and seen_edge_scopes[dst] != scope:
                print(f"FAIL [{archive_path.name}]: Contradictory target_scope for {dst}: {seen_edge_scopes[dst]} vs {scope}")
                sys.exit(1)
            seen_edge_scopes[dst] = scope
            if scope in ("challenge", "project", "gln"):
                for pref in protected_library_prefixes:
                    if dst == pref or dst.startswith(pref + "."):
                        print(f"FAIL [{archive_path.name}]: Library symbol {dst} misclassified as {scope} on line {line_idx}")
                        sys.exit(1)

    print(f"PASS [{archive_path.name}]: {row_count:,} rows, {len(raw_compressed):,} B compressed, sha256={archive_sha[:16]}...")
    return row_count, archive_sha


def main() -> int:
    parser = argparse.ArgumentParser(description="Fail-closed clean-room release verification gate.")
    parser.add_argument("--out-dir", type=pathlib.Path, default=None)
    parser.add_argument("--blocklist", type=pathlib.Path, default=None, help="Optional external operator blocklist file.")
    args = parser.parse_args()

    release_dir = pathlib.Path(__file__).resolve().parent
    out_dir = args.out_dir or (release_dir / "out")
    extra_patterns = load_blocklist(args.blocklist)
    manifest_path = out_dir / "MANIFEST.json"
    sums_path = out_dir / "SHA256SUMS"

    for req in (manifest_path, sums_path):
        if not req.is_file():
            print(f"FAIL: Missing required file {req}")
            return 1

    # Scan plain text release files for leaks & CR bytes
    for txt_path in (manifest_path, sums_path, release_dir / "export_cleanroom.sql"):
        if not txt_path.is_file():
            continue
        raw = txt_path.read_bytes()
        if b"\r" in raw:
            print(f"FAIL [{txt_path.name}]: Found CR byte.")
            return 1
        scan_blocklist(txt_path.name, raw, extra_patterns)
        if re.search(rb"[A-Za-z]:\\|/Users/|/home/", raw):
            print(f"FAIL [{txt_path.name}]: Found host filesystem path.")
            return 1

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    actual_meta: dict[str, tuple[int, str]] = {}
    for fname in SCHEMA_ALLOWLIST:
        fpath = out_dir / fname
        if not fpath.is_file():
            print(f"FAIL: Missing required archive {fpath}")
            return 1
        actual_meta[fname] = verify_csv_archive(fpath, extra_patterns)

    # Verify MANIFEST.json row_count and sha256 parity
    for art in manifest.get("artifacts", []):
        fn = art["filename"]
        if fn not in actual_meta:
            print(f"FAIL [MANIFEST.json]: Unexpected artifact {fn}")
            return 1
        rc, sha = actual_meta[fn]
        if art["row_count"] != rc or art["sha256"] != sha:
            print(f"FAIL [MANIFEST.json]: Metadata mismatch for {fn}: manifest=({art['row_count']}, {art['sha256']}) vs actual=({rc}, {sha})")
            return 1

    # Verify SHA256SUMS parity
    sum_lines = [ln.strip() for ln in sums_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    expected_files = {"declarations_stmt.csv.zst", "dep_edges_stmt.csv.zst", "MANIFEST.json"}
    seen_files = set()
    for ln in sum_lines:
        parts = ln.split()
        if len(parts) != 2:
            print(f"FAIL [SHA256SUMS]: Malformed line: {ln}")
            return 1
        exp_sha, fname = parts
        seen_files.add(fname)
        act_sha = sha256_bytes((out_dir / fname).read_bytes())
        if exp_sha != act_sha:
            print(f"FAIL [SHA256SUMS]: Checksum mismatch for {fname}")
            return 1
    if seen_files != expected_files:
        print(f"FAIL [SHA256SUMS]: File set mismatch {seen_files} != {expected_files}")
        return 1

    print("SUCCESS: All clean-room release assets passed schema, checksum, and zero-leak verification.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
