"""Lossless 9-Byte/Node lean4export 3.1.0 NDJSON -> Parquet/DuckDB DAG Extractor.

Streams multi-gigabyte zstd-compressed lean4export 3.1.0 NDJSON archives under a strict RAM cap:
  - Pass 1 (Single-pass zstd stream + optional SHA-256 verification, <6 GB peak RSS):
      * Populates compact CompactNameTable (parents: array('I') + segs).
      * Writes every hash-consed `ie` node to flat binary arrays (9 bytes/node: u8 tag + u32 a + u32 b).
      * Records all 6 lean4export kinds (axiom, def, thm, opaque, quot, inductive.{types,ctors,recs})
        with exact root `ie` IDs, safety, and hints into `decls_meta.parquet`.
  - Pass 2 (mmap iterative DFS with `edge_role` + `target_scope` separation):
      * Walks each declaration's exact root `ie` IDs iteratively over shared read-only OS mmap.
      * Emits every reachable `Expr.const.name` and `Expr.proj.typeName` (matching Lean's
        `getUsedConstantsAsSet`) into partitioned Zstd Parquet.
  - DuckDB Load & Graph-Only Transitive Axiom Calculation:
      * Computes per-declaration `axiom_set` strictly by transitive traversal over `dep_edges`
        until hitting `kind = 'axiom'` nodes.
"""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import mmap
import os
import re
import struct
import sys
import time
from array import array
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import duckdb
import orjson
import pyarrow as pa
import pyarrow.parquet as pq
import zstandard as zstd

ALLOWED_AXIOMS: frozenset[str] = frozenset({"propext", "Classical.choice", "Quot.sound"})

_COMPILER_GEN_RE = re.compile(
    r"(_proof_\d+$|\._proof_|\._match_|\._simp_|\._closed_|\._cstage|\._sunfold|_private\.|match_\d+$|eq_\d+$|\.noConfusionType|\.noConfusion|\.recOn|\.casesOn|\.below|\.brecOn|\.binductionOn|\.ctorIdx)"
)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS declarations (
    decl_id               VARCHAR PRIMARY KEY,
    module_path           VARCHAR NOT NULL,
    wing_folder           VARCHAR NOT NULL,
    kind                  VARCHAR NOT NULL,
    signature_text        VARCHAR NOT NULL,
    verbatim_code         VARCHAR,
    content_sha256        VARCHAR,
    is_challenge_def      BOOLEAN NOT NULL DEFAULT FALSE,
    is_headline_result    BOOLEAN NOT NULL DEFAULT FALSE,
    is_compiler_generated BOOLEAN NOT NULL DEFAULT FALSE,
    axiom_set             VARCHAR[],
    vacuity_risk_score    DOUBLE NOT NULL DEFAULT 0.0,
    source_file           VARCHAR NOT NULL,
    line_start            INTEGER NOT NULL,
    line_end              INTEGER NOT NULL,
    ingest_stage          TINYINT NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS dep_edges (
    src_decl_id           VARCHAR NOT NULL,
    dst_decl_id           VARCHAR NOT NULL,
    edge_type             VARCHAR NOT NULL,
    crosses_wing          BOOLEAN NOT NULL DEFAULT FALSE,
    edge_source           VARCHAR NOT NULL
);
"""


TCB_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tcb_manifest (
    decl_id          VARCHAR PRIMARY KEY,
    tcb_category     VARCHAR NOT NULL,
    target_arch      VARCHAR NOT NULL DEFAULT 'ALL',
    justification    VARCHAR NOT NULL,
    reviewer_signoff VARCHAR NOT NULL,
    pinned_commit    VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS entrypoint_map (
    entrypoint_id    VARCHAR PRIMARY KEY,
    fips_algorithm   VARCHAR NOT NULL,
    rust_symbol      VARCHAR NOT NULL,
    lean_decl_id     VARCHAR NOT NULL,
    spec_theorem_id  VARCHAR NOT NULL,
    target_arch      VARCHAR NOT NULL DEFAULT 'ALL'
);

CREATE TABLE IF NOT EXISTS audit_verdicts (
    verdict_id       VARCHAR PRIMARY KEY,
    entrypoint_id    VARCHAR NOT NULL,
    verdict_status   VARCHAR NOT NULL,
    details          VARCHAR NOT NULL,
    recorded_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
"""


def init_schema(conn: duckdb.DuckDBPyConnection) -> None:
    conn.execute(SCHEMA_SQL)


def init_tcb_schema(conn: duckdb.DuckDBPyConnection) -> None:
    """Initialize optional Verification-Facade / TCB governance tables."""
    conn.execute(TCB_SCHEMA_SQL)


def is_compiler_generated_name(decl_id: str, rel_path: str = "") -> bool:
    return bool(_COMPILER_GEN_RE.search(decl_id))


def map_path_to_wing(rel_path: str, decl_name: str = "") -> str:
    if decl_name and "." in decl_name:
        return decl_name.split(".", 1)[0]
    return decl_name or "Root"


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


REPO_ROOT = Path.cwd()
DEFAULT_DB_PATH = REPO_ROOT / "lean4export.duckdb"
DEFAULT_PARQUET_DIR = REPO_ROOT / "parquet"
DEFAULT_LEDGER_DIR = REPO_ROOT / "data"

EXPECTED_COMPRESSED_SHA256 = "257599ce1ff67123c6f83d8e811325f8a4a8e78fc0b979e37ea6f631adcb9594"
EXPECTED_UNCOMPRESSED_SHA256 = "c3072ccce91fe4e6e9cd4019a5508ec39d721cca6058f24f0f20f2fb586dc5c7"

DEFAULT_DAG_DIR = REPO_ROOT / "warehouse" / "stage2_dag"

# ie_tag.bin values (9 bytes/node total: u8 tag + u32 a + u32 b)
TAG_LEAF = 0
TAG_CONST = 1
TAG_PROJ = 2
TAG_UNARY = 3
TAG_BINARY = 4
TAG_TERNARY = 5

LEAN_CORE_ROOTS = frozenset({
    "Init", "Std", "Lean", "Lake",
    "propext", "Classical", "Quot", "Eq", "HEq", "And", "Or", "Not", "Iff",
    "True", "False", "Exists", "Nonempty", "Inhabited", "Subsingleton",
    "Nat", "Int", "Bool", "Char", "String", "ByteArray", "Float", "Float32",
    "UInt8", "UInt16", "UInt32", "UInt64", "USize", "Int8", "Int16", "Int32", "Int64", "ISize",
    "List", "Array", "Option", "Sum", "Prod", "Sigma", "PSigma", "PSum",
    "Subtype", "Unit", "PUnit", "Empty", "PEmpty", "PLift", "ULift",
    "Decidable", "DecidableEq", "DecidablePred", "DecidableRel",
    "WellFounded", "Acc", "Fin", "BitVec", "Vector", "Thunk", "Task",
    "Functor", "Applicative", "Monad", "Pure", "Bind", "Seq", "SeqLeft", "SeqRight",
    "Coe", "CoeT", "CoeTC", "CoeHTCT", "CoeHead", "CoeTail", "CoeDep", "CoeOut", "CoeSort", "CoeFun",
    "Add", "Sub", "Mul", "Div", "Mod", "Pow", "Neg",
    "HAdd", "HSub", "HMul", "HDiv", "HMod", "HPow", "HAppend", "HAnd", "HOr", "HXor",
    "LT", "LE", "GT", "GE", "BEq", "Ord", "Ordering", "Ne",
    "Membership", "GetElem", "OfNat", "ToString", "Repr", "Hashable", "LawfulBEq", "LawfulMonad",
    "id", "Function", "congrArg", "congrFun", "congr", "funext", "EqvGen", "Setoid",
})

# Default fallback top-level namespaces when --project-root is not supplied.
# Prefer passing --project-root <repo> (or --challenge-file Challenge.lean) so namespaces
# are discovered dynamically from actual .lean files instead of relying on a static list.
GLN_KNOWN_TOP_MODULES = frozenset({
    "AbcConjecture", "AbcFoundations", "AbcNumberFields", "AbelianMotives", "AbelianVarieties",
    "AdelicSymplecticBasics", "AnabelianGeometry", "Arakelov", "ArchimedeanLanglandsParameter",
    "ArchimedeanWeilGroup", "ArthurParameters", "ArtinAllFields", "ArtinAllFieldsLemmas",
    "ArtinAllFieldsProofs", "ArtinConjecture", "ArtinGalois", "ArtinGaloisProofs",
    "ArtinSatoTate", "ArtinSoluble", "AutomorphicForms", "AutomorphicRepComparison",
    "AutomorphicRepresentation", "AutomorphicRepresentationsGL", "AutomorphicTensorProduct",
    "Challenge", "CharactersWithLocalConditions", "Collection", "CompletedLFunctionComparison",
    "CompletedLFunctionResults", "FiniteCoverTheory", "FontaineMazurTheory", "ForMathlib",
    "FormsAsCovers", "FormsOfAllRanks", "Functoriality", "GaussianFoundations", "GaussianModel",
    "GaussianVarieties", "GeneralLinearForms", "GlobalDeRham", "Grand", "GrothendieckKatz",
    "Hironaka", "LanglandsGroupTheory", "LanglandsGroupUniqueness", "LocalCorrespondence",
    "LocalLanglandsTheory", "MainClauses", "Motives", "NearbyCycles", "PCurvature",
    "PCurvatureTheory", "PadicHodge", "PadicHodgeTheory", "PadicSections", "PeriodRingTheory",
    "Quarter", "RamanujanSelberg", "RankTwoForms", "Reciprocity", "ReciprocityAllWeights",
    "Results", "SectionsAndComplements", "ShtukaTheory", "SiegelEffective", "SiegelZilberPink",
    "SymmetricPowerDeduction", "SymplecticTransfer", "UniformisedCompactification",
    "UnitarySimilitudeShimura", "Weights", "WeilDeligneDictionary", "WeilDeligneTheory",
    "WittGaussValuation", "ZilberPink",
})


_MATHLIB_COLLISION_ROOTS = frozenset({
    "Mathlib", "Lean", "Std", "Init", "Lake", "Batteries",
    "AlgebraicGeometry", "IsDedekindDomain", "CategoryTheory", "MeasureTheory",
    "NumberTheory", "LinearAlgebra", "Topology", "Analysis", "Data",
    "RingTheory", "FieldTheory", "GroupTheory", "Order", "Set", "Finset", "Multiset",
    "Matrix", "Complex", "Real", "Rat", "ENNReal", "NNReal", "EReal", "ZMod",
    "Polynomial", "Ideal", "FractionalIdeal", "IntermediateField", "NumberField",
    "LinearMap", "ContinuousLinearMap", "LinearEquiv", "Metric", "PMF", "Measure",
    "ProbabilityTheory", "Filter", "UniformSpace", "NormedSpace", "InnerProductSpace",
    "EuclideanSpace", "Module", "Submodule", "Algebra", "Subalgebra", "Ring", "Field",
    "Group", "Subgroup", "AddSubgroup", "Submonoid", "AddSubmonoid", "Fintype",
    "Equiv", "RingEquiv", "AlgEquiv", "MulEquiv", "AddEquiv", "RingHom", "MonoidHom",
    "ContinuousMap", "Homeomorph", "OpenPartialHomeomorph", "PartialHomeomorph",
    "AEMeasurable", "AEStronglyMeasurable", "Measurable", "QuotientGroup", "ZSpan",
    "Besicovitch", "Rep", "Max", "IsField", "multiplicity",
}) | LEAN_CORE_ROOTS


def load_decl_list(path: Path) -> set[str]:
    """Load an exact declaration-ID allowlist from a newline-delimited .txt or JSON file (e.g. comparator.json)."""
    if not path.exists():
        raise FileNotFoundError(f"Declaration list file not found: {path}")
    raw = path.read_text(encoding="utf-8").strip()
    if not raw:
        return set()
    if path.suffix.lower() == ".json":
        obj = json.loads(raw)
        if isinstance(obj, list):
            return {str(x).strip() for x in obj if str(x).strip()}
        if isinstance(obj, dict) and ("theorem_names" in obj or "definition_names" in obj):
            out = {str(x).strip() for x in obj.get("theorem_names", []) if str(x).strip()}
            out |= {str(x).strip() for x in obj.get("definition_names", []) if str(x).strip()}
            return out
        raise ValueError(f"Unsupported JSON declaration list format in {path}")
    return {ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.strip().startswith("#")}


VALID_MODULE_SCOPES = frozenset({"project", "challenge", "gln", "mathlib", "lean_core"})


def load_module_map(path: Path, project_scope: str = "project") -> dict[str, tuple[str, str]]:
    """Load exact constant -> (scope, defining_module) provenance exported by scripts/export_module_map.lean."""
    if not path.exists():
        raise FileNotFoundError(f"Module provenance map file not found: {path}")
    out: dict[str, tuple[str, str]] = {}
    if path.suffix.lower() == ".json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj, dict):
            raise ValueError(f"JSON module map must be an object mapping decl_id -> {{scope, module}}: {path}")
        for did, meta in obj.items():
            raw_scope = str(meta.get("scope", "")).strip()
            mod_name = str(meta.get("module", "")).strip() or "_unknown"
            if raw_scope not in VALID_MODULE_SCOPES:
                raise ValueError(f"Invalid scope {raw_scope!r} for {did} in {path}")
            norm_scope = project_scope if raw_scope == "project" else raw_scope
            out[str(did).strip()] = (norm_scope, mod_name)
        return out

    with path.open("r", encoding="utf-8") as fh:
        for line_no, line in enumerate(fh, start=1):
            ln = line.rstrip("\r\n")
            if not ln or ln.startswith("#"):
                continue
            if line_no == 1 and ln.startswith("decl_id\t"):
                continue
            parts = ln.split("\t")
            if len(parts) < 2:
                raise ValueError(f"Malformed TSV line {line_no} in {path}: {ln!r}")
            did = parts[0].strip()
            raw_scope = parts[1].strip()
            mod_name = parts[2].strip() if len(parts) >= 3 and parts[2].strip() else did.split(".", 1)[0]
            if raw_scope not in VALID_MODULE_SCOPES:
                raise ValueError(f"Invalid scope {raw_scope!r} on line {line_no} in {path}")
            norm_scope = project_scope if raw_scope == "project" else raw_scope
            out[did] = (norm_scope, mod_name)
    return out


def discover_project_namespaces(
    project_root: Path | None = None,
    challenge_file: Path | None = None,
    extra_namespaces: set[str] | None = None,
) -> tuple[set[str], set[str]]:
    """Dynamically discover project top-level namespaces from source (excluding known Mathlib/Core collisions).

    Raises FileNotFoundError if an explicitly supplied path does not exist.
    """
    if project_root is not None and not project_root.exists():
        raise FileNotFoundError(f"Project root directory not found: {project_root}")
    if challenge_file is not None and not challenge_file.exists():
        raise FileNotFoundError(f"Challenge file not found: {challenge_file}")

    project_ns: set[str] = set()
    challenge_ns: set[str] = set()
    ns_re = re.compile(r"^[ \t]*namespace\s+([^\s.]+)")
    skip_dirs = {".git", ".lake", "lake-packages", "build", ".venv", "__pycache__"}

    if extra_namespaces:
        for ns in extra_namespaces:
            top = ns.split(".")[0].strip()
            if top and top not in _MATHLIB_COLLISION_ROOTS:
                project_ns.add(top)

    if project_root is not None:
        for entry in project_root.iterdir():
            name = entry.name
            if name.startswith(".") or name in skip_dirs:
                continue
            if entry.is_dir() and name[0].isupper() and name not in _MATHLIB_COLLISION_ROOTS:
                project_ns.add(name)
            elif entry.is_file() and name.endswith(".lean") and name[0].isupper():
                stem = name[:-5]
                if stem not in _MATHLIB_COLLISION_ROOTS:
                    project_ns.add(stem)

        # Also scan namespace declarations across project .lean files (excluding .lake/build)
        for root_dir, dirnames, filenames in os.walk(project_root):
            dirnames[:] = [d for d in dirnames if d not in skip_dirs and not d.startswith(".")]
            for fn in filenames:
                if not fn.endswith(".lean"):
                    continue
                fpath = Path(root_dir) / fn
                try:
                    for line in fpath.read_text(encoding="utf-8", errors="replace").splitlines():
                        m = ns_re.match(line)
                        if m:
                            top = m.group(1)
                            if top not in _MATHLIB_COLLISION_ROOTS:
                                project_ns.add(top)
                except OSError:
                    continue
        ch = challenge_file or (project_root / "Challenge.lean")
    else:
        ch = challenge_file

    if ch and ch.exists():
        for line in ch.read_text(encoding="utf-8", errors="replace").splitlines():
            m = ns_re.match(line)
            if m:
                top = m.group(1)
                if top not in _MATHLIB_COLLISION_ROOTS:
                    project_ns.add(top)
                    challenge_ns.add(top)

    return project_ns, challenge_ns

S2_DECL_META_SCHEMA = pa.schema([
    ("decl_id", pa.string()),
    ("kind", pa.string()),
    ("safety", pa.string()),
    ("hints", pa.string()),
    ("root_roles", pa.list_(pa.string())),
    ("root_ies", pa.list_(pa.uint32())),
    ("extra_const_nids", pa.list_(pa.uint32())),
])

S2_DECL_SCHEMA = pa.schema([
    ("decl_id", pa.string()),
    ("module_path", pa.string()),
    ("wing_folder", pa.string()),
    ("kind", pa.string()),
    ("safety", pa.string()),
    ("hints", pa.string()),
    ("signature_text", pa.string()),
    ("content_sha256", pa.string()),
    ("is_compiler_generated", pa.bool_()),
    ("is_axiom", pa.bool_()),
    ("source_file", pa.string()),
    ("ingest_stage", pa.int8()),
])

S2_EDGE_SCHEMA = pa.schema([
    ("src_decl_id", pa.string()),
    ("dst_decl_id", pa.string()),
    ("edge_type", pa.string()),
    ("edge_role", pa.string()),
    ("target_scope", pa.string()),
    ("edge_source", pa.string()),
])


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("cb", ctypes.c_ulong),
        ("PageFaultCount", ctypes.c_ulong),
        ("PeakWorkingSetSize", ctypes.c_size_t),
        ("WorkingSetSize", ctypes.c_size_t),
        ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPagedPoolUsage", ctypes.c_size_t),
        ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
        ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
        ("PagefileUsage", ctypes.c_size_t),
        ("PeakPagefileUsage", ctypes.c_size_t),
    ]


def get_memory_gb() -> tuple[float, float]:
    """Return (current_rss_gb, peak_rss_gb) via Windows GetProcessMemoryInfo (64-bit safe)."""
    if os.name == "nt":
        pmc = _PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        kernel32 = ctypes.windll.kernel32
        psapi = ctypes.windll.psapi
        kernel32.GetCurrentProcess.restype = ctypes.c_void_p
        psapi.GetProcessMemoryInfo.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        psapi.GetProcessMemoryInfo.restype = ctypes.c_int
        handle = kernel32.GetCurrentProcess()
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pmc), pmc.cb):
            return (
                round(pmc.WorkingSetSize / (1024 ** 3), 4),
                round(pmc.PeakWorkingSetSize / (1024 ** 3), 4),
            )
    else:
        try:
            import resource
            ru = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            # macOS reports bytes; Linux reports kilobytes
            gb = ru / (1024 ** 3) if sys.platform == "darwin" else ru / (1024 ** 2)
            return round(gb, 4), round(gb, 4)
        except Exception:
            pass
    return 0.0, 0.0


def classify_target_scope(
    decl_name: str,
    challenge_ids: set[str] | None = None,
    project_namespaces: set[str] | None = None,
    project_scope: str = "gln",
) -> str:
    """Classify a declaration into 'challenge' | <project_scope> | 'mathlib' | 'lean_core'."""
    if challenge_ids and decl_name in challenge_ids:
        return "challenge"
    top = decl_name.split(".")[0]
    if top == "Mathlib":
        return "mathlib"
    if top in LEAN_CORE_ROOTS:
        return "lean_core"
    if top in _MATHLIB_COLLISION_ROOTS:
        return "mathlib"
    ns_set = project_namespaces if project_namespaces is not None else GLN_KNOWN_TOP_MODULES
    if top in ns_set:
        return project_scope
    return "mathlib"


def _normalize_hints(hints_obj: Any) -> str:
    if hints_obj is None:
        return ""
    if isinstance(hints_obj, str):
        return hints_obj
    if isinstance(hints_obj, dict):
        if "regular" in hints_obj:
            return f"regular:{hints_obj['regular']}"
        return next(iter(hints_obj.keys()), "")
    return str(hints_obj)


class CompactNameTable:
    """Memory-compact lean4export Name table persisted cleanly to disk for Pass 2 workers."""

    def __init__(self) -> None:
        self._parent: array = array("I", [0])
        self._seg: list[str] = [""]
        self._cache: dict[int, str] = {0: ""}

    def add(self, nid: int, pre: int, seg: str) -> None:
        cur_len = len(self._seg)
        if nid >= cur_len:
            grow = nid - cur_len + 1
            self._parent.extend([0] * grow)
            self._seg.extend([""] * grow)
        self._parent[nid] = pre
        self._seg[nid] = seg

    def resolve(self, nid: int) -> str:
        if nid <= 0 or nid >= len(self._seg):
            return ""
        cached = self._cache.get(nid)
        if cached is not None:
            return cached
        parts: list[str] = []
        cur = nid
        depth = 0
        while cur > 0 and cur < len(self._seg) and depth < 64:
            seg = self._seg[cur]
            if seg:
                parts.append(seg)
            nxt = self._parent[cur]
            if nxt == cur:
                break
            cur = nxt
            depth += 1
        parts.reverse()
        full = ".".join(parts)
        if len(self._cache) < 500_000:
            self._cache[nid] = full
        return full

    def save(self, dag_dir: Path) -> None:
        """Persist parent array + UTF-8 segment table for Pass 2 fast reload."""
        with (dag_dir / "name_parent.bin").open("wb") as f:
            self._parent.tofile(f)
        with (dag_dir / "name_segs.bin").open("wb") as f:
            f.write("\n".join(self._seg).encode("utf-8"))

    @classmethod
    def load(cls, dag_dir: Path) -> "CompactNameTable":
        inst = cls()
        p_path = dag_dir / "name_parent.bin"
        s_path = dag_dir / "name_segs.bin"
        raw_p = p_path.read_bytes()
        arr = array("I")
        arr.frombytes(raw_p)
        inst._parent = arr
        inst._seg = s_path.read_bytes().decode("utf-8").split("\n")
        inst._cache = {0: ""}
        return inst

    def __len__(self) -> int:
        return len(self._seg)


def pass1_build_flat_dag(
    zst_path: Path,
    dag_dir: Path = DEFAULT_DAG_DIR,
    max_ram_gb: float = 32.0,
    expected_compressed_sha256: str | None = EXPECTED_COMPRESSED_SHA256,
    expected_uncompressed_sha256: str = EXPECTED_UNCOMPRESSED_SHA256,
    max_uncompressed_bytes: int = 0,
    chunk_mb: int = 16,
    ie_flush_nodes: int = 2_000_000,
    allowed_axioms: frozenset[str] = ALLOWED_AXIOMS,
) -> dict[str, Any]:
    """Pass 1: Stream zst or plain ndjson -> verify SHA-256 -> write 9-byte/node ie arrays + decls_meta.parquet."""
    t0 = time.perf_counter()
    if not zst_path.exists():
        raise FileNotFoundError(f"Stage 2 archive not found: {zst_path}")

    dag_dir.mkdir(parents=True, exist_ok=True)
    for old_name in ("ie_tag.bin", "ie_a.bin", "ie_b.bin", "let_overflow.bin", "name_parent.bin", "name_segs.bin", "decls_meta.parquet"):
        p = dag_dir / old_name
        if p.exists():
            p.unlink()

    compressed_sha256: str | None = None
    compressed_sha_ok: bool | None = None
    if expected_compressed_sha256 and max_uncompressed_bytes == 0:
        compressed_sha256 = sha256_file(zst_path)
        compressed_sha_ok = compressed_sha256.lower() == expected_compressed_sha256.lower()

    names = CompactNameTable()
    uncompressed_hasher = hashlib.sha256()

    tag_buf = bytearray()
    a_buf = array("I")
    b_buf = array("I")
    let_buf = array("I")
    let_idx = 0
    next_ie = 0
    non_monotonic_ies = 0

    decl_rows: list[dict[str, Any]] = []
    axioms_in_export: set[str] = set()
    unsafe_or_partial_decls: list[str] = []
    counts_by_kind: dict[str, int] = {}

    f_tag = (dag_dir / "ie_tag.bin").open("wb")
    f_a = (dag_dir / "ie_a.bin").open("wb")
    f_b = (dag_dir / "ie_b.bin").open("wb")
    f_let = (dag_dir / "let_overflow.bin").open("wb")

    def _flush_ie_buffers() -> None:
        if tag_buf:
            f_tag.write(tag_buf)
            tag_buf.clear()
        if a_buf:
            a_buf.tofile(f_a)
            del a_buf[:]
        if b_buf:
            b_buf.tofile(f_b)
            del b_buf[:]
        if let_buf:
            let_buf.tofile(f_let)
            del let_buf[:]

    def _add_ie_record(ie_id: int, tag: int, a_val: int, b_val: int) -> None:
        nonlocal next_ie, non_monotonic_ies
        if ie_id != next_ie:
            non_monotonic_ies += 1
            if ie_id > next_ie:
                pad = ie_id - next_ie
                tag_buf.extend(b"\x00" * pad)
                a_buf.extend([0] * pad)
                b_buf.extend([0] * pad)
                next_ie = ie_id
            else:
                # Rare out-of-order case: flush and patch directly on disk
                _flush_ie_buffers()
                f_tag.flush()
                f_a.flush()
                f_b.flush()
                with (dag_dir / "ie_tag.bin").open("r+b") as rt:
                    rt.seek(ie_id)
                    rt.write(bytes([tag]))
                with (dag_dir / "ie_a.bin").open("r+b") as ra:
                    ra.seek(ie_id * 4)
                    ra.write(struct.pack("<I", a_val))
                with (dag_dir / "ie_b.bin").open("r+b") as rb:
                    rb.seek(ie_id * 4)
                    rb.write(struct.pack("<I", b_val))
                return
        tag_buf.append(tag)
        a_buf.append(a_val)
        b_buf.append(b_val)
        next_ie += 1
        if len(tag_buf) >= ie_flush_nodes:
            _flush_ie_buffers()

    def _record_decl(
        decl_name: str,
        kind: str,
        safety: str,
        hints: str,
        root_roles: list[str],
        root_ies: list[int],
        extra_const_nids: list[int] | None = None,
    ) -> None:
        if not decl_name:
            return
        counts_by_kind[kind] = counts_by_kind.get(kind, 0) + 1
        if kind == "axiom":
            axioms_in_export.add(decl_name)
        if safety in ("unsafe", "partial"):
            unsafe_or_partial_decls.append(decl_name)
        decl_rows.append({
            "decl_id": decl_name,
            "kind": kind,
            "safety": safety,
            "hints": hints,
            "root_roles": root_roles,
            "root_ies": root_ies,
            "extra_const_nids": extra_const_nids or [],
        })

    read_size = chunk_mb * 1024 * 1024
    total_bytes = 0
    total_lines = 0
    peak_rss_gb = 0.0
    ram_gate_passed = True
    next_mem_check = 512 * 1024 * 1024

    try:
        with zst_path.open("rb") as fh:
            magic = fh.read(4)
            fh.seek(0)
            is_zst = zst_path.suffix.lower() == ".zst" or magic == b"\x28\xb5\x2f\xfd"
            dctx = zstd.ZstdDecompressor() if is_zst else None
            dobj = dctx.decompressobj() if dctx is not None else None
            tail = b""
            eof_reached = False
            while True:
                raw_chunk = fh.read(read_size)
                if not raw_chunk:
                    if dobj is not None and not dobj.eof:
                        raise zstd.ZstdError("Truncated zstd stream: unexpected EOF before end of frame")
                    eof_reached = True
                    if not tail or max_uncompressed_bytes > 0:
                        break
                    chunks = [b""]
                elif dobj is None:
                    chunks = [raw_chunk]
                else:
                    chunks = []
                    buf_in = raw_chunk
                    while buf_in:
                        out_chunk = dobj.decompress(buf_in)
                        if out_chunk:
                            chunks.append(out_chunk)
                        if dobj.eof:
                            buf_in = dobj.unused_data
                            if buf_in:
                                dobj = dctx.decompressobj()
                        else:
                            buf_in = b""

                for chunk in chunks:
                    if eof_reached:
                        lines = [tail]
                        tail = b""
                    else:
                        uncompressed_hasher.update(chunk)
                        total_bytes += len(chunk)

                        buf = tail + chunk
                        last_nl = buf.rfind(b"\n")
                        if last_nl == -1:
                            tail = buf
                            continue
                        lines = buf[:last_nl].split(b"\n")
                        tail = buf[last_nl + 1 :]
                    total_lines += len(lines)

                    for ln in lines:
                        if not ln:
                            continue
                        obj = orjson.loads(ln)

                        # 1. Expression DAG nodes (`ie`) — ~92%+ of all lines
                        ie_id = obj.get("ie")
                        if ie_id is not None:
                            if "app" in obj:
                                p = obj["app"]
                                _add_ie_record(ie_id, TAG_BINARY, p["fn"], p["arg"])
                            elif "forallE" in obj:
                                p = obj["forallE"]
                                _add_ie_record(ie_id, TAG_BINARY, p["type"], p["body"])
                            elif "lam" in obj:
                                p = obj["lam"]
                                _add_ie_record(ie_id, TAG_BINARY, p["type"], p["body"])
                            elif "const" in obj:
                                _add_ie_record(ie_id, TAG_CONST, obj["const"]["name"], 0)
                            elif "proj" in obj:
                                p = obj["proj"]
                                _add_ie_record(ie_id, TAG_PROJ, p["typeName"], p["struct"])
                            elif "letE" in obj:
                                p = obj["letE"]
                                let_buf.append(p["value"])
                                let_buf.append(p["body"])
                                _add_ie_record(ie_id, TAG_TERNARY, p["type"], let_idx)
                                let_idx += 1
                            elif "mdata" in obj:
                                _add_ie_record(ie_id, TAG_UNARY, obj["mdata"]["expr"], 0)
                            else:
                                _add_ie_record(ie_id, TAG_LEAF, 0, 0)
                            continue

                        # 2. Name table definitions (`in`)
                        nid = obj.get("in")
                        if nid is not None:
                            if "str" in obj:
                                st = obj["str"]
                                names.add(nid, st["pre"], st["str"])
                            elif "num" in obj:
                                nm = obj["num"]
                                names.add(nid, nm["pre"], str(nm["i"]))
                            continue

                        # 3. Universe levels (`il`) & metadata (`meta`) — not needed for constant DAG
                        if "il" in obj or "meta" in obj:
                            continue

                        # 4. All 6 lean4export 3.1.0 declaration kinds (spec)
                        if "thm" in obj:
                            p = obj["thm"]
                            _record_decl(
                                names.resolve(p["name"]), "theorem", "safe", "",
                                ["type", "value"], [p["type"], p["value"]],
                            )
                        elif "def" in obj:
                            p = obj["def"]
                            _record_decl(
                                names.resolve(p["name"]), "def",
                                str(p.get("safety") or "safe"),
                                _normalize_hints(p.get("hints")),
                                ["type", "value"], [p["type"], p["value"]],
                            )
                        elif "axiom" in obj:
                            p = obj["axiom"]
                            safety = "unsafe" if p.get("isUnsafe") else "safe"
                            _record_decl(
                                names.resolve(p["name"]), "axiom", safety, "",
                                ["type"], [p["type"]],
                            )
                        elif "opaque" in obj:
                            p = obj["opaque"]
                            safety = "unsafe" if p.get("isUnsafe") else "safe"
                            roles = ["type"]
                            ies = [p["type"]]
                            if "value" in p and p["value"] is not None:
                                roles.append("value")
                                ies.append(p["value"])
                            _record_decl(names.resolve(p["name"]), "opaque", safety, "opaque", roles, ies)
                        elif "quot" in obj:
                            p = obj["quot"]
                            _record_decl(
                                names.resolve(p["name"]), "quot", "safe", str(p.get("kind") or ""),
                                ["quot"], [p["type"]],
                            )
                        elif "inductive" in obj:
                            ind = obj["inductive"]
                            ctors_by_induct: dict[int, list[int]] = {}
                            for ct in ind.get("ctors", []):
                                ctors_by_induct.setdefault(int(ct["induct"]), []).append(int(ct["name"]))
                            for tp in ind.get("types", []):
                                safety = "unsafe" if tp.get("isUnsafe") else "safe"
                                tp_nid = int(tp["name"])
                                _record_decl(
                                    names.resolve(tp_nid), "inductive", safety, "",
                                    ["inductive_type"], [tp["type"]],
                                    ctors_by_induct.get(tp_nid),
                                )
                            for ct in ind.get("ctors", []):
                                safety = "unsafe" if ct.get("isUnsafe") else "safe"
                                _record_decl(
                                    names.resolve(ct["name"]), "ctor", safety, "",
                                    ["ctor"], [ct["type"]], [int(ct["induct"])],
                                )
                            for rc in ind.get("recs", []):
                                safety = "unsafe" if rc.get("isUnsafe") else "safe"
                                r_roles = ["rec_rule"]
                                r_ies = [rc["type"]]
                                for rule in rc.get("rules", []):
                                    if "rhs" in rule and rule["rhs"] is not None:
                                        r_roles.append("rec_rule")
                                        r_ies.append(rule["rhs"])
                                _record_decl(
                                    names.resolve(rc["name"]), "rec", safety, "",
                                    r_roles, r_ies,
                                )

                    if total_bytes >= next_mem_check:
                        cur_gb, pk_gb = get_memory_gb()
                        peak_rss_gb = max(peak_rss_gb, cur_gb, pk_gb)
                        next_mem_check += 512 * 1024 * 1024
                        if cur_gb > max_ram_gb:
                            ram_gate_passed = False
                            raise MemoryError(
                                f"Pass 1 RAM gate breached: {cur_gb:.2f} GB > {max_ram_gb:.2f} GB cap"
                            )

                    if eof_reached or (max_uncompressed_bytes > 0 and total_bytes >= max_uncompressed_bytes):
                        break
                if eof_reached or (max_uncompressed_bytes > 0 and total_bytes >= max_uncompressed_bytes):
                    break
    finally:
        _flush_ie_buffers()
        f_tag.close()
        f_a.close()
        f_b.close()
        f_let.close()

    # Persist name table & declaration metadata Parquet
    names.save(dag_dir)
    pq.write_table(
        pa.Table.from_pylist(decl_rows, schema=S2_DECL_META_SCHEMA),
        dag_dir / "decls_meta.parquet",
        compression="zstd",
    )

    cur_gb, pk_gb = get_memory_gb()
    peak_rss_gb = max(peak_rss_gb, cur_gb, pk_gb)
    ram_gate_passed = ram_gate_passed and (peak_rss_gb <= max_ram_gb)

    uncomp_sha = uncompressed_hasher.hexdigest()
    if max_uncompressed_bytes > 0 or not expected_uncompressed_sha256:
        uncomp_ok = None
    else:
        uncomp_ok = uncomp_sha.lower() == expected_uncompressed_sha256.lower()
    elapsed = round(time.perf_counter() - t0, 2)

    return {
        "pass": 1,
        "partial_sample_mode": max_uncompressed_bytes > 0,
        "uncompressed_bytes_streamed": total_bytes,
        "uncompressed_gb_streamed": round(total_bytes / (1024 ** 3), 3),
        "lines_parsed": total_lines,
        "ie_nodes_stored": next_ie,
        "let_overflow_nodes": let_idx,
        "non_monotonic_ies": non_monotonic_ies,
        "names_indexed": len(names),
        "declarations_extracted": len(decl_rows),
        "counts_by_kind": counts_by_kind,
        "axioms_in_export": sorted(axioms_in_export),
        "axioms_strictly_allowed": axioms_in_export.issubset(allowed_axioms),
        "unsafe_or_partial_count": len(unsafe_or_partial_decls),
        "compressed_sha256": compressed_sha256,
        "compressed_sha256_verified": compressed_sha_ok,
        "uncompressed_sha256": uncomp_sha,
        "uncompressed_sha256_expected": expected_uncompressed_sha256,
        "uncompressed_sha256_verified": uncomp_ok,
        "peak_rss_gb": peak_rss_gb,
        "elapsed_seconds": elapsed,
        "throughput_mb_per_sec": round((total_bytes / (1024 * 1024)) / max(elapsed, 0.01), 1),
        "ram_gate_passed": ram_gate_passed,
    }


def _collect_reachable_const_nids(
    root_ie: int,
    mv_tag: memoryview,
    mv_a: memoryview,
    mv_b: memoryview,
    mv_let: memoryview,
    n_ie: int,
    n_let: int,
    max_visit_per_root: int = 0,
) -> tuple[set[int], int]:
    """Iterative zero-eviction DFS over flat mmap ie arrays collecting const.name & proj.typeName."""
    consts: set[int] = set()
    if root_ie >= n_ie:
        return consts, 1
    visited: set[int] = set()
    stack: list[int] = [root_ie]
    misses = 0

    while stack:
        ie = stack.pop()
        if ie >= n_ie:
            misses += 1
            continue
        if ie in visited:
            continue
        visited.add(ie)
        if max_visit_per_root > 0 and len(visited) >= max_visit_per_root:
            break

        tag = mv_tag[ie]
        if tag == TAG_LEAF:
            continue
        if tag == TAG_CONST:
            consts.add(mv_a[ie])
        elif tag == TAG_PROJ:
            # spec: capture Expr.proj.typeName AND recurse into Expr.proj.struct
            consts.add(mv_a[ie])
            s_ie = mv_b[ie]
            if s_ie not in visited:
                stack.append(s_ie)
        elif tag == TAG_UNARY:
            c1 = mv_a[ie]
            if c1 not in visited:
                stack.append(c1)
        elif tag == TAG_BINARY:
            c1 = mv_a[ie]
            c2 = mv_b[ie]
            if c1 not in visited:
                stack.append(c1)
            if c2 not in visited:
                stack.append(c2)
        elif tag == TAG_TERNARY:
            t_ie = mv_a[ie]
            lidx = mv_b[ie]
            if t_ie not in visited:
                stack.append(t_ie)
            if lidx < n_let:
                base = lidx * 2
                v_ie = mv_let[base]
                b_ie = mv_let[base + 1]
                if v_ie not in visited:
                    stack.append(v_ie)
                if b_ie not in visited:
                    stack.append(b_ie)
            else:
                misses += 1

    return consts, misses


def _resolve_decl_chunk_worker(
    args: tuple[Any, ...],
) -> dict[str, Any]:
    """Worker process mapping shared read-only OS mmap arrays and resolving one declaration batch."""
    (
        dag_dir_str, parquet_dir_str, part_idx,
        decl_ids, kinds, safeties, hints_list,
        root_roles_list, root_ies_list, extra_nids_list,
        challenge_ids_list, project_ns_list, project_scope,
        module_map_str,
    ) = args
    dag_dir = Path(dag_dir_str)
    parquet_dir = Path(parquet_dir_str)
    challenge_ids = set(challenge_ids_list)
    project_ns = set(project_ns_list) if project_ns_list is not None else None
    mod_map = load_module_map(Path(module_map_str), project_scope=project_scope) if module_map_str else None

    names = CompactNameTable.load(dag_dir)

    f_tag = (dag_dir / "ie_tag.bin").open("rb")
    f_a = (dag_dir / "ie_a.bin").open("rb")
    f_b = (dag_dir / "ie_b.bin").open("rb")
    f_let = (dag_dir / "let_overflow.bin").open("rb")

    mm_tag = mmap.mmap(f_tag.fileno(), 0, access=mmap.ACCESS_READ)
    mm_a = mmap.mmap(f_a.fileno(), 0, access=mmap.ACCESS_READ)
    mm_b = mmap.mmap(f_b.fileno(), 0, access=mmap.ACCESS_READ)
    let_size = (dag_dir / "let_overflow.bin").stat().st_size
    mm_let = mmap.mmap(f_let.fileno(), 0, access=mmap.ACCESS_READ) if let_size > 0 else None

    mv_tag = memoryview(mm_tag)
    mv_a = memoryview(mm_a).cast("I")
    mv_b = memoryview(mm_b).cast("I")
    mv_let = memoryview(mm_let).cast("I") if mm_let is not None else memoryview(b"").cast("I")
    n_ie = len(mv_tag)
    n_let = len(mv_let) // 2

    decl_out: list[dict[str, Any]] = []
    edge_out: list[dict[str, Any]] = []
    total_misses = 0

    try:
        for i in range(len(decl_ids)):
            did = decl_ids[i]
            kind = kinds[i]
            safety = safeties[i]
            hints = hints_list[i]
            roles = root_roles_list[i]
            ies = root_ies_list[i]
            extra_nids = extra_nids_list[i]

            if mod_map is not None and did in mod_map:
                d_scope, def_mod = mod_map[did]
                top_mod = def_mod
                wing = def_mod.split(".")[0] if def_mod else map_path_to_wing("", did)
                if d_scope in ("project", "challenge", "gln") and def_mod and def_mod != "_kernel":
                    src_file = f"{def_mod.replace('.', '/')}.lean"
                else:
                    src_file = f"{wing}.lean"
            else:
                top_mod = did.split(".")[0]
                src_file = f"{top_mod}.lean"
                wing = map_path_to_wing(src_file, did)
            is_comp = is_compiler_generated_name(did, src_file)

            decl_out.append({
                "decl_id": did,
                "module_path": top_mod,
                "wing_folder": wing,
                "kind": kind,
                "safety": safety,
                "hints": hints,
                "signature_text": f"{kind} {did}",
                "content_sha256": None,
                "is_compiler_generated": is_comp,
                "is_axiom": kind == "axiom",
                "source_file": src_file,
                "ingest_stage": 2,
            })

            # Group reachable constants per edge_role so type vs value edges stay strictly separated
            role_nids: dict[str, set[int]] = {}
            for role, r_ie in zip(roles, ies):
                found, misses = _collect_reachable_const_nids(
                    int(r_ie), mv_tag, mv_a, mv_b, mv_let, n_ie, n_let
                )
                total_misses += misses
                if role not in role_nids:
                    role_nids[role] = found
                else:
                    role_nids[role].update(found)

            if extra_nids:
                primary_role = roles[0] if roles else "ctor"
                role_nids.setdefault(primary_role, set()).update(int(x) for x in extra_nids)

            for role, nid_set in role_nids.items():
                for cnid in nid_set:
                    cname = names.resolve(cnid)
                    if not cname or cname == did:
                        continue
                    if mod_map is not None and cname in mod_map:
                        scope = mod_map[cname][0]
                    else:
                        scope = classify_target_scope(cname, challenge_ids, project_ns, project_scope=project_scope)
                    edge_out.append({
                        "src_decl_id": did,
                        "dst_decl_id": cname,
                        "edge_type": f"kernel_{role}",
                        "edge_role": role,
                        "target_scope": scope,
                        "edge_source": "stage2_kernel_ndjson",
                    })
    finally:
        mv_tag.release()
        mv_a.release()
        mv_b.release()
        mv_let.release()
        mm_tag.close()
        mm_a.close()
        mm_b.close()
        if mm_let is not None:
            mm_let.close()
        f_tag.close()
        f_a.close()
        f_b.close()
        f_let.close()

    decl_dir = parquet_dir / "declarations_stage2"
    edge_dir = parquet_dir / "dep_edges_stage2"
    pq.write_table(
        pa.Table.from_pylist(decl_out, schema=S2_DECL_SCHEMA),
        decl_dir / f"part_{part_idx:05d}.parquet",
        compression="zstd",
    )
    if edge_out:
        pq.write_table(
            pa.Table.from_pylist(edge_out, schema=S2_EDGE_SCHEMA),
            edge_dir / f"part_{part_idx:05d}.parquet",
            compression="zstd",
        )

    cur_gb, pk_gb = get_memory_gb()
    return {
        "part_idx": part_idx,
        "decls": len(decl_out),
        "edges": len(edge_out),
        "ie_lookup_misses": total_misses,
        "worker_peak_rss_gb": max(cur_gb, pk_gb),
    }


def pass2_resolve_mmap_dag(
    dag_dir: Path = DEFAULT_DAG_DIR,
    parquet_dir: Path = DEFAULT_PARQUET_DIR,
    db_path: Path = DEFAULT_DB_PATH,
    workers: int = 4,
    batch_size: int = 50_000,
    project_root: Path | None = None,
    challenge_file: Path | None = None,
    decl_list_file: Path | None = None,
    comparator_json_files: list[Path] | None = None,
    extra_project_namespaces: set[str] | None = None,
    project_scope: str | None = None,
    module_map_file: Path | None = None,
) -> dict[str, Any]:
    """Pass 2: Resolve exact type/value/ctor/rec constant dependencies from flat mmap ie arrays."""
    t0 = time.perf_counter()
    decl_dir = parquet_dir / "declarations_stage2"
    edge_dir = parquet_dir / "dep_edges_stage2"
    decl_dir.mkdir(parents=True, exist_ok=True)
    edge_dir.mkdir(parents=True, exist_ok=True)
    for d in (decl_dir, edge_dir):
        for old in d.glob("*.parquet"):
            old.unlink()

    # Load exact declaration IDs from --comparator-json / --decl-list and/or existing DuckDB Stage 1
    challenge_id_set: set[str] = set()
    inferred_ns: set[str] = set(extra_project_namespaces or set())
    if comparator_json_files:
        from lean4export_dag.cleanroom import load_comparator_manifests
        cm = load_comparator_manifests(comparator_json_files)
        challenge_id_set |= set(cm["all_roots"])
        for root_id in cm["all_roots"]:
            if "." in root_id:
                inferred_ns.add(root_id.split(".", 1)[0])
        for meta_item in cm["manifests"]:
            for key in ("challenge_module", "solution_module"):
                mod = meta_item.get(key)
                if isinstance(mod, str) and mod:
                    inferred_ns.add(mod.split(".", 1)[0])
    if decl_list_file is not None:
        challenge_id_set |= load_decl_list(decl_list_file)

    has_explicit_project = any(
        x is not None and bool(x)
        for x in (project_root, challenge_file, comparator_json_files, extra_project_namespaces, module_map_file)
    )
    if module_map_file is not None and not module_map_file.exists():
        raise FileNotFoundError(f"Module provenance map file not found: {module_map_file}")
    discovered_ns, _ = discover_project_namespaces(
        project_root=project_root,
        challenge_file=challenge_file,
        extra_namespaces=inferred_ns if inferred_ns else None,
    )
    if has_explicit_project:
        project_ns_list: list[str] | None = sorted(discovered_ns)
        effective_scope = project_scope or ("project" if (comparator_json_files or module_map_file) else "gln")
    else:
        project_ns_list = None
        effective_scope = project_scope or "gln"

    if db_path.exists():
        c = duckdb.connect(str(db_path), read_only=True)
        try:
            challenge_id_set.update(
                r[0] for r in c.execute("SELECT decl_id FROM declarations WHERE is_challenge_def OR is_headline_result;").fetchall()
            )
        except Exception:
            pass
        finally:
            c.close()
    challenge_ids = sorted(challenge_id_set)

    meta = pq.read_table(dag_dir / "decls_meta.parquet")
    n_rows = meta.num_rows
    col_d = meta.column("decl_id").to_pylist()
    col_k = meta.column("kind").to_pylist()
    col_s = meta.column("safety").to_pylist()
    col_h = meta.column("hints").to_pylist()
    col_rr = meta.column("root_roles").to_pylist()
    col_ri = meta.column("root_ies").to_pylist()
    col_ex = meta.column("extra_const_nids").to_pylist()

    module_map_str = str(module_map_file) if module_map_file is not None else None
    tasks = []
    part_idx = 0
    for start in range(0, n_rows, batch_size):
        end = min(n_rows, start + batch_size)
        tasks.append((
            str(dag_dir), str(parquet_dir), part_idx,
            col_d[start:end], col_k[start:end], col_s[start:end], col_h[start:end],
            col_rr[start:end], col_ri[start:end], col_ex[start:end],
            challenge_ids, project_ns_list, effective_scope,
            module_map_str,
        ))
        part_idx += 1

    # Free parent copy before spawning workers
    del meta, col_d, col_k, col_s, col_h, col_rr, col_ri, col_ex

    total_decls = 0
    total_edges = 0
    total_misses = 0
    max_worker_rss_gb = 0.0

    if workers <= 1 or len(tasks) <= 1:
        for t in tasks:
            r = _resolve_decl_chunk_worker(t)
            total_decls += r["decls"]
            total_edges += r["edges"]
            total_misses += r["ie_lookup_misses"]
            max_worker_rss_gb = max(max_worker_rss_gb, r["worker_peak_rss_gb"])
    else:
        max_w = min(workers, len(tasks))
        with ProcessPoolExecutor(max_workers=max_w) as pool:
            futs = [pool.submit(_resolve_decl_chunk_worker, t) for t in tasks]
            for fut in as_completed(futs):
                r = fut.result()
                total_decls += r["decls"]
                total_edges += r["edges"]
                total_misses += r["ie_lookup_misses"]
                max_worker_rss_gb = max(max_worker_rss_gb, r["worker_peak_rss_gb"])

    cur_gb, pk_gb = get_memory_gb()
    return {
        "pass": 2,
        "parquet_parts": part_idx,
        "declarations_resolved": total_decls,
        "kernel_edges_emitted": total_edges,
        "avg_edges_per_decl": round(total_edges / max(total_decls, 1), 2),
        "ie_lookup_misses": total_misses,
        "parent_peak_rss_gb": max(cur_gb, pk_gb),
        "max_worker_peak_rss_gb": max_worker_rss_gb,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
    }


def _ensure_stage2_columns(conn: duckdb.DuckDBPyConnection) -> None:
    """Safely evolve DuckDB schema to add edge_role, target_scope, safety, hints columns."""
    decl_cols = {r[1] for r in conn.execute("PRAGMA table_info('declarations');").fetchall()}
    if "safety" not in decl_cols:
        conn.execute("ALTER TABLE declarations ADD COLUMN safety VARCHAR DEFAULT 'safe';")
    if "hints" not in decl_cols:
        conn.execute("ALTER TABLE declarations ADD COLUMN hints VARCHAR DEFAULT '';")

    edge_cols = {r[1] for r in conn.execute("PRAGMA table_info('dep_edges');").fetchall()}
    if "edge_role" not in edge_cols:
        conn.execute("ALTER TABLE dep_edges ADD COLUMN edge_role VARCHAR DEFAULT 'static';")
    if "target_scope" not in edge_cols:
        conn.execute("ALTER TABLE dep_edges ADD COLUMN target_scope VARCHAR DEFAULT 'gln';")


def load_stage2_parquet_into_duckdb(
    db_path: Path = DEFAULT_DB_PATH,
    parquet_dir: Path = DEFAULT_PARQUET_DIR,
    init_tcb_tables: bool = False,
    scope_classification: str = "namespace_heuristic",
) -> dict[str, Any]:
    """Load lossless Stage 2 Parquet into DuckDB with NO hardcoded global axiom stamping (spec)."""
    t0 = time.perf_counter()
    decl_glob = (parquet_dir / "declarations_stage2" / "*.parquet").as_posix()
    edge_glob = (parquet_dir / "dep_edges_stage2" / "*.parquet").as_posix()

    conn = duckdb.connect(str(db_path))
    try:
        conn.execute("PRAGMA memory_limit='16GB';")
        conn.execute("PRAGMA threads=8;")
        init_schema(conn)
        _ensure_stage2_columns(conn)
        if init_tcb_tables:
            init_tcb_schema(conn)
        conn.execute("CREATE TABLE IF NOT EXISTS warehouse_meta (key VARCHAR PRIMARY KEY, value VARCHAR);")
        conn.execute(
            "INSERT INTO warehouse_meta (key, value) VALUES ('scope_classification', ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value;",
            [scope_classification],
        )

        # Upsert declarations with EMPTY axiom_set for non-axioms (spec: graph traversal ONLY!)
        conn.execute(f"""
            INSERT INTO declarations (
                decl_id, module_path, wing_folder, kind, signature_text, verbatim_code,
                content_sha256, is_challenge_def, is_headline_result, is_compiler_generated,
                axiom_set, vacuity_risk_score, source_file, line_start, line_end,
                ingest_stage, safety, hints
            )
            SELECT
                s.decl_id,
                s.module_path,
                s.wing_folder,
                s.kind,
                s.signature_text,
                NULL AS verbatim_code,
                s.content_sha256,
                FALSE AS is_challenge_def,
                FALSE AS is_headline_result,
                s.is_compiler_generated,
                CASE WHEN s.is_axiom THEN [s.decl_id] ELSE NULL END AS axiom_set,
                0.0 AS vacuity_risk_score,
                s.source_file,
                0 AS line_start,
                0 AS line_end,
                2 AS ingest_stage,
                s.safety,
                s.hints
            FROM (
                SELECT *, ROW_NUMBER() OVER (PARTITION BY decl_id ORDER BY is_axiom DESC) AS rn
                FROM read_parquet('{decl_glob}')
            ) s
            WHERE s.rn = 1
            ON CONFLICT (decl_id) DO UPDATE SET
                kind = excluded.kind,
                safety = excluded.safety,
                hints = excluded.hints,
                axiom_set = CASE WHEN excluded.kind = 'axiom' THEN [excluded.decl_id] ELSE NULL END,
                source_file = CASE
                    WHEN declarations.is_challenge_def OR declarations.source_file = 'Challenge.lean'
                    THEN declarations.source_file
                    ELSE excluded.source_file
                END,
                ingest_stage = 2;
        """)

        conn.execute("DELETE FROM dep_edges WHERE edge_source = 'stage2_kernel_ndjson';")
        edge_files = list((parquet_dir / "dep_edges_stage2").glob("*.parquet"))
        if edge_files:
            conn.execute(f"""
                INSERT INTO dep_edges (src_decl_id, dst_decl_id, edge_type, crosses_wing, edge_source, edge_role, target_scope)
                SELECT DISTINCT
                    e.src_decl_id,
                    e.dst_decl_id,
                    e.edge_type,
                    COALESCE(ds.wing_folder <> dd.wing_folder, FALSE) AS crosses_wing,
                    e.edge_source,
                    e.edge_role,
                    e.target_scope
                FROM read_parquet('{edge_glob}') e
                LEFT JOIN declarations ds ON ds.decl_id = e.src_decl_id
                LEFT JOIN declarations dd ON dd.decl_id = e.dst_decl_id;
            """)

        # Compute realistic kernel out-degree diagnostics across theorem/def
        outdeg = conn.execute("""
            WITH deg AS (
                SELECT d.decl_id, COUNT(e.dst_decl_id) AS out_deg
                FROM declarations d
                LEFT JOIN dep_edges e
                  ON e.src_decl_id = d.decl_id
                 AND e.edge_source = 'stage2_kernel_ndjson'
                WHERE d.ingest_stage = 2 AND d.kind IN ('theorem', 'def')
                GROUP BY d.decl_id
            )
            SELECT
                MIN(out_deg),
                MEDIAN(out_deg),
                QUANTILE_CONT(out_deg, 0.95),
                MAX(out_deg),
                AVG(CASE WHEN out_deg = 0 THEN 1.0 ELSE 0.0 END)
            FROM deg;
        """).fetchone()

        total_decls = conn.execute("SELECT COUNT(*) FROM declarations;").fetchone()[0]
        s2_decls = conn.execute("SELECT COUNT(*) FROM declarations WHERE ingest_stage = 2;").fetchone()[0]
        s2_edges = conn.execute("SELECT COUNT(*) FROM dep_edges WHERE edge_source = 'stage2_kernel_ndjson';").fetchone()[0]
        scope_counts = dict(conn.execute("""
            SELECT target_scope, COUNT(*) FROM dep_edges
            WHERE edge_source = 'stage2_kernel_ndjson'
            GROUP BY target_scope;
        """).fetchall())
        role_counts = dict(conn.execute("""
            SELECT edge_role, COUNT(*) FROM dep_edges
            WHERE edge_source = 'stage2_kernel_ndjson'
            GROUP BY edge_role;
        """).fetchall())
    finally:
        conn.close()

    cur_gb, pk_gb = get_memory_gb()
    return {
        "total_declarations": total_decls,
        "stage2_declarations": s2_decls,
        "stage2_kernel_edges": s2_edges,
        "out_degree_thm_def": {
            "min": int(outdeg[0] or 0),
            "median": float(outdeg[1] or 0.0),
            "p95": float(outdeg[2] or 0.0),
            "max": int(outdeg[3] or 0),
            "zero_out_degree_frac": round(float(outdeg[4] or 0.0), 4),
        },
        "edges_by_target_scope": scope_counts,
        "edges_by_edge_role": role_counts,
        "duckdb_load_seconds": round(time.perf_counter() - t0, 2),
        "peak_rss_gb": max(cur_gb, pk_gb),
    }


def compute_graph_only_axioms(
    conn: duckdb.DuckDBPyConnection,
    decl_id: str,
    max_depth: int = 64,
    allowed_axioms: frozenset[str] = ALLOWED_AXIOMS,
) -> dict[str, Any]:
    """Compute TRUE transitive axiom set strictly via Stage 2 `dep_edges` graph traversal (fail-closed)."""
    t0 = time.perf_counter()
    exists = conn.execute("SELECT 1 FROM declarations WHERE decl_id = ? LIMIT 1;", [decl_id]).fetchone()
    if exists is None:
        return {
            "decl_id": decl_id,
            "found": False,
            "status": "failed",
            "axioms": [],
            "missing_dependencies": [],
            "axioms_verified_via_graph_traversal": False,
            "axioms_strictly_allowed": False,
            "unsafe_or_partial": [],
            "error": "declaration_not_found",
            "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        }
    rows = conn.execute(
        """
        WITH RECURSIVE reach(decl_id) AS (
            SELECT ?
            UNION
            SELECT e.dst_decl_id
            FROM reach r
            JOIN dep_edges e
              ON e.src_decl_id = r.decl_id
             AND e.edge_source = 'stage2_kernel_ndjson'
        )
        SELECT r.decl_id, d.kind, d.safety
        FROM reach r
        LEFT JOIN declarations d ON d.decl_id = r.decl_id
        WHERE d.decl_id IS NULL OR d.kind = 'axiom' OR d.safety IN ('unsafe', 'partial');
        """,
        [decl_id],
    ).fetchall()
    missing_deps = sorted({r[0] for r in rows if r[1] is None})
    axioms = sorted({r[0] for r in rows if r[1] == "axiom"})
    unsafe_or_partial = sorted({r[0] for r in rows if r[2] in ("unsafe", "partial")})
    strictly_allowed = (
        len(missing_deps) == 0
        and len(unsafe_or_partial) == 0
        and set(axioms).issubset(allowed_axioms)
    )
    if missing_deps:
        status = "incomplete"
    elif strictly_allowed:
        status = "passed"
    else:
        status = "failed"
    return {
        "decl_id": decl_id,
        "found": True,
        "status": status,
        "axioms": axioms,
        "missing_dependencies": missing_deps,
        "axioms_verified_via_graph_traversal": len(missing_deps) == 0,
        "axioms_strictly_allowed": strictly_allowed,
        "unsafe_or_partial": unsafe_or_partial,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
    }


def compute_statement_cone_checked(
    conn: duckdb.DuckDBPyConnection,
    decl_id: str,
    max_depth: int = 64,
    limit: int = 5000,
) -> dict[str, Any]:
    """Follow `type` edges out of theorems and `type`/`value`/`inductive_type`/`ctor` through defs, reporting truncation and unfiltered `_simp_` leaks."""
    exists = conn.execute("SELECT 1 FROM declarations WHERE decl_id = ? LIMIT 1;", [decl_id]).fetchone()
    if exists is None:
        return {
            "decl_id": decl_id,
            "found": False,
            "nodes": [],
            "count": 0,
            "raw_count": 0,
            "unfiltered_simp_leaks": 0,
            "truncated": False,
            "error": "declaration_not_found",
        }

    cte_sql = """
        WITH RECURSIVE stmt(decl_id, hop) AS (
            SELECT ?, 0
            UNION
            SELECT e.dst_decl_id, s.hop + 1
            FROM stmt s
            JOIN declarations ds ON ds.decl_id = s.decl_id
            JOIN dep_edges e
              ON e.src_decl_id = s.decl_id
             AND e.edge_source = 'stage2_kernel_ndjson'
            WHERE s.hop < ?
              AND (
                  (ds.kind = 'theorem' AND e.edge_role = 'type')
                  OR (ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
                      AND e.edge_role IN ('type', 'value', 'inductive_type', 'ctor', 'quot'))
              )
              AND e.target_scope IN ('challenge', 'project', 'gln')
        ),
        dedup AS (
            SELECT decl_id, MIN(hop) AS min_hop FROM stmt GROUP BY decl_id
        )
    """
    raw_stats = conn.execute(
        cte_sql + """
        SELECT
            COUNT(DISTINCT dedup.decl_id) AS raw_count,
            COUNT(DISTINCT CASE WHEN dedup.decl_id LIKE '%\\_simp\\_%' ESCAPE '\\' THEN dedup.decl_id END) AS unfiltered_simp_leaks
        FROM dedup;
        """,
        [decl_id, max_depth],
    ).fetchone()
    raw_count = int(raw_stats[0] or 0)
    unfiltered_simp_leaks = int(raw_stats[1] or 0)

    limit_clause = f"LIMIT {int(limit) + 1}" if limit and limit > 0 else ""
    sql = cte_sql + f"""
        SELECT d.decl_id, dedup.min_hop, d.wing_folder, d.kind, d.is_compiler_generated
        FROM dedup
        JOIN declarations d ON d.decl_id = dedup.decl_id
        WHERE NOT d.is_compiler_generated
        ORDER BY dedup.min_hop ASC, d.decl_id ASC
        {limit_clause};
    """
    rows = conn.execute(sql, [decl_id, max_depth]).fetchall()
    truncated = bool(limit and limit > 0 and len(rows) > limit)
    if truncated:
        rows = rows[:limit]
    nodes = [{"decl_id": r[0], "hop": r[1], "wing_folder": r[2], "kind": r[3]} for r in rows]
    return {
        "decl_id": decl_id,
        "found": True,
        "nodes": nodes,
        "count": len(nodes),
        "raw_count": raw_count,
        "unfiltered_simp_leaks": unfiltered_simp_leaks,
        "truncated": truncated,
    }


def compute_statement_cone(
    conn: duckdb.DuckDBPyConnection,
    decl_id: str,
    max_depth: int = 64,
    limit: int = 5000,
) -> list[dict[str, Any]]:
    """Follow ONLY `type` edges out of theorems, and `type`/`value`/`inductive_type`/`ctor` through defs."""
    return compute_statement_cone_checked(conn, decl_id, max_depth=max_depth, limit=limit)["nodes"]


def compute_stage1_vs_stage2_cone_diff(
    db_path: Path = DEFAULT_DB_PATH,
    baseline_path: Path = REPO_ROOT / "warehouse" / "stage1_cone_baseline.json",
    targets: tuple[str, ...] = ("Results.grandRiemann", "Results.shtukas_definition"),
    allowed_axioms: frozenset[str] = ALLOWED_AXIOMS,
) -> dict[str, Any]:
    """Compare Stage 1 baseline cones vs. lossless Stage 2 statement cones + graph-only axioms.

    When checking many targets (> 8), loads the compact Stage 2 adjacency map once in Python
    for O(|V|+|E|) sub-second batch verification with exact parity against the per-target SQL CTE.
    """
    baseline = json.loads(baseline_path.read_text(encoding="utf-8")) if baseline_path.exists() else {}
    conn = duckdb.connect(str(db_path), read_only=True)
    report: dict[str, Any] = {}
    try:
        if len(targets) <= 8:
            for target in targets:
                t0 = time.perf_counter()
                cone_res = compute_statement_cone_checked(conn, target, max_depth=64, limit=5000)
                stmt_nodes = cone_res["nodes"]
                stmt_ms = round((time.perf_counter() - t0) * 1000, 1)
                ax_info = compute_graph_only_axioms(conn, target, allowed_axioms=allowed_axioms)

                s2_ids = [n["decl_id"] for n in stmt_nodes]
                s2_wings = sorted({n["wing_folder"] for n in stmt_nodes})

                b = baseline.get(target, {})
                s1_set = set(b.get("cone_ids", []))
                s2_set = set(s2_ids)
                report[target] = {
                    "stage1": {
                        "cone_count": len(s1_set),
                        "cone_ms": b.get("cone_ms"),
                        "wings": b.get("cone_wings", []),
                    },
                    "stage2_statement_cone": {
                        "found": cone_res["found"],
                        "raw_cone_count": cone_res["raw_count"],
                        "cone_count": len(s2_set),
                        "truncated": cone_res["truncated"],
                        "cone_ms": stmt_ms,
                        "wings": s2_wings,
                        "unfiltered_simp_leaks": cone_res["unfiltered_simp_leaks"],
                    },
                    "stage2_graph_axioms": ax_info,
                    "diff": {
                        "shared_count": len(s1_set & s2_set),
                        "only_in_stage1_count": len(s1_set - s2_set),
                        "only_in_stage2_count": len(s2_set - s1_set),
                        "shared_sample": sorted(s1_set & s2_set)[:15],
                        "only_in_stage1_sample": sorted(s1_set - s2_set)[:15],
                        "only_in_stage2_sample": sorted(s2_set - s1_set)[:15],
                    },
                }
            return report

        # Fast batched in-memory graph traversal for large comparator suites (e.g. 385+ targets)
        decl_meta: dict[str, tuple[str, str, str, bool]] = {}
        for did, kind, safety, wing, is_comp in conn.execute(
            "SELECT decl_id, kind, safety, wing_folder, is_compiler_generated FROM declarations WHERE ingest_stage = 2;"
        ).fetchall():
            decl_meta[did] = (kind, safety, wing, bool(is_comp))

        all_adj: dict[str, list[str]] = {}
        stmt_adj: dict[str, list[str]] = {}
        stmt_def_kinds = {"def", "inductive", "ctor", "opaque", "axiom", "quot"}
        stmt_def_roles = {"type", "value", "inductive_type", "ctor", "quot"}
        proj_scopes = {"challenge", "project", "gln"}
        for src, dst, role, scope in conn.execute(
            "SELECT src_decl_id, dst_decl_id, edge_role, target_scope FROM dep_edges WHERE edge_source = 'stage2_kernel_ndjson';"
        ).fetchall():
            all_adj.setdefault(src, []).append(dst)
            if scope in proj_scopes:
                smeta = decl_meta.get(src)
                if smeta is not None:
                    skind = smeta[0]
                    if (skind == "theorem" and role == "type") or (skind in stmt_def_kinds and role in stmt_def_roles):
                        stmt_adj.setdefault(src, []).append(dst)

        for target in targets:
            t0 = time.perf_counter()
            if target not in decl_meta:
                ax_info = {
                    "decl_id": target, "found": False, "status": "failed", "axioms": [],
                    "missing_dependencies": [], "axioms_verified_via_graph_traversal": False,
                    "axioms_strictly_allowed": False, "unsafe_or_partial": [],
                    "error": "declaration_not_found", "elapsed_ms": 0.0,
                }
                report[target] = {
                    "stage1": {"cone_count": 0, "cone_ms": None, "wings": []},
                    "stage2_statement_cone": {
                        "found": False, "raw_cone_count": 0, "cone_count": 0,
                        "truncated": False, "cone_ms": 0.0, "wings": [], "unfiltered_simp_leaks": 0,
                    },
                    "stage2_graph_axioms": ax_info,
                    "diff": {"shared_count": 0, "only_in_stage1_count": 0, "only_in_stage2_count": 0,
                             "shared_sample": [], "only_in_stage1_sample": [], "only_in_stage2_sample": []},
                }
                continue

            # 1. Statement cone BFS (depth < 64, shortest-path exact parity with SQL CTE)
            from collections import deque
            stmt_seen: set[str] = {target}
            frontier: deque[tuple[str, int]] = deque([(target, 0)])
            while frontier:
                cur, depth = frontier.popleft()
                if depth >= 64:
                    continue
                for nxt in stmt_adj.get(cur, ()):
                    if nxt not in stmt_seen:
                        stmt_seen.add(nxt)
                        frontier.append((nxt, depth + 1))

            unfiltered_simp = sum(1 for d in stmt_seen if "_simp_" in d)
            non_comp = [d for d in stmt_seen if d in decl_meta and not decl_meta[d][3]]
            s2_wings = sorted({decl_meta[d][2] for d in non_comp})
            stmt_ms = round((time.perf_counter() - t0) * 1000, 1)

            # 2. Full transitive axiom + safety + missing-dep DFS (unlimited depth!)
            t_ax = time.perf_counter()
            reach: set[str] = {target}
            stack = [target]
            while stack:
                cur = stack.pop()
                for nxt in all_adj.get(cur, ()):
                    if nxt not in reach:
                        reach.add(nxt)
                        stack.append(nxt)
            missing_deps = sorted(d for d in reach if d not in decl_meta)
            axioms = sorted(d for d in reach if d in decl_meta and decl_meta[d][0] == "axiom")
            unsafe_or_partial = sorted(d for d in reach if d in decl_meta and decl_meta[d][1] in ("unsafe", "partial"))
            strictly_allowed = (not missing_deps) and (not unsafe_or_partial) and set(axioms).issubset(allowed_axioms)
            status = "incomplete" if missing_deps else ("passed" if strictly_allowed else "failed")
            ax_info = {
                "decl_id": target, "found": True, "status": status, "axioms": axioms,
                "missing_dependencies": missing_deps,
                "axioms_verified_via_graph_traversal": not missing_deps,
                "axioms_strictly_allowed": strictly_allowed,
                "unsafe_or_partial": unsafe_or_partial,
                "elapsed_ms": round((time.perf_counter() - t_ax) * 1000, 1),
            }

            b = baseline.get(target, {})
            s1_set = set(b.get("cone_ids", []))
            s2_set = set(non_comp)
            report[target] = {
                "stage1": {"cone_count": len(s1_set), "cone_ms": b.get("cone_ms"), "wings": b.get("cone_wings", [])},
                "stage2_statement_cone": {
                    "found": True, "raw_cone_count": len(stmt_seen), "cone_count": len(s2_set),
                    "truncated": False, "cone_ms": stmt_ms, "wings": s2_wings,
                    "unfiltered_simp_leaks": unfiltered_simp,
                },
                "stage2_graph_axioms": ax_info,
                "diff": {
                    "shared_count": len(s1_set & s2_set),
                    "only_in_stage1_count": len(s1_set - s2_set),
                    "only_in_stage2_count": len(s2_set - s1_set),
                    "shared_sample": sorted(s1_set & s2_set)[:15],
                    "only_in_stage1_sample": sorted(s1_set - s2_set)[:15],
                    "only_in_stage2_sample": sorted(s2_set - s1_set)[:15],
                },
            }
    finally:
        conn.close()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Lossless 9-byte/node lean4export 3.1.0 DAG extractor.")
    parser.add_argument("--zst-path", type=Path, default=DEFAULT_LEDGER_DIR / "Results-solution.ndjson.zst", help="Input .ndjson.zst or plain .ndjson file.")
    parser.add_argument("--dag-dir", type=Path, default=DEFAULT_DAG_DIR)
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--parquet-dir", type=Path, default=DEFAULT_PARQUET_DIR)
    parser.add_argument("--report-path", type=Path, default=None, help="Optional JSON report output path.")
    parser.add_argument("--max-ram-gb", type=float, default=32.0)
    parser.add_argument("--max-uncompressed-mb", type=int, default=0)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--project-root", type=Path, default=None, help="Lean project root to discover project namespaces dynamically.")
    parser.add_argument("--challenge-file", type=Path, default=None, help="Optional Challenge.lean file to include in namespace discovery.")
    parser.add_argument("--decl-list", type=Path, default=None, help="Exact declaration-ID allowlist (.txt or JSON list) for target_scope='challenge'.")
    parser.add_argument("--module-map", type=Path, default=None, help="Exact TSV/JSON constant->(scope,defining_module) provenance map from scripts/export_module_map.lean.")
    parser.add_argument("--comparator-json", type=Path, action="append", default=[], help="Lean 4 comparator manifest JSON (repeatable; auto-loads roots, permitted_axioms, and targets).")
    parser.add_argument("--project-namespaces", type=str, default="", help="Optional comma-separated top-level project namespaces.")
    parser.add_argument("--project-scope", type=str, default=None, help="Target scope label for project declarations (default: 'project' with --comparator-json, else 'gln').")
    parser.add_argument("--targets", nargs="*", default=None, help="Specific theorem declaration IDs to verify; fails if any target is missing or uses disallowed axioms.")
    parser.add_argument("--expected-sha256", type=str, default=None, help="Optional expected uncompressed SHA-256 hex digest.")
    parser.add_argument("--skip-pass1", action="store_true")
    parser.add_argument("--skip-duckdb", action="store_true")
    parser.add_argument("--init-tcb-tables", action="store_true", help="Initialize optional tcb_manifest, entrypoint_map, and audit_verdicts tables in DuckDB.")
    args = parser.parse_args(argv)

    comparator_meta = None
    effective_allowed_axioms = ALLOWED_AXIOMS
    effective_targets = list(args.targets) if args.targets is not None else None
    if args.comparator_json:
        from lean4export_dag.cleanroom import load_comparator_manifests
        comparator_meta = load_comparator_manifests(args.comparator_json)
        effective_allowed_axioms = frozenset(comparator_meta["permitted_axioms"])
        if effective_targets is None:
            effective_targets = list(comparator_meta["theorem_names"])

    extra_ns = {s.strip() for s in args.project_namespaces.split(",") if s.strip()} if args.project_namespaces else None

    p1_report = None
    if not args.skip_pass1:
        p1_report = pass1_build_flat_dag(
            zst_path=args.zst_path,
            dag_dir=args.dag_dir,
            max_ram_gb=args.max_ram_gb,
            max_uncompressed_bytes=args.max_uncompressed_mb * 1024 * 1024 if args.max_uncompressed_mb > 0 else 0,
            expected_uncompressed_sha256=args.expected_sha256 or "",
            expected_compressed_sha256="",
            allowed_axioms=effective_allowed_axioms,
        )

    p2_report = pass2_resolve_mmap_dag(
        dag_dir=args.dag_dir,
        parquet_dir=args.parquet_dir,
        db_path=args.db_path,
        workers=args.workers,
        project_root=args.project_root,
        challenge_file=args.challenge_file,
        decl_list_file=args.decl_list,
        comparator_json_files=args.comparator_json or None,
        extra_project_namespaces=extra_ns,
        project_scope=args.project_scope,
        module_map_file=args.module_map,
    )

    duck_report = None
    cone_diff = None
    target_check_status = "not_checked"
    scope_mode = "lean_olean_provenance" if args.module_map is not None else "namespace_heuristic"
    if not args.skip_duckdb and args.max_uncompressed_mb == 0:
        duck_report = load_stage2_parquet_into_duckdb(
            db_path=args.db_path,
            parquet_dir=args.parquet_dir,
            init_tcb_tables=args.init_tcb_tables,
            scope_classification=scope_mode,
        )
        if effective_targets:
            cone_diff = compute_stage1_vs_stage2_cone_diff(
                db_path=args.db_path,
                targets=tuple(effective_targets),
                allowed_axioms=effective_allowed_axioms,
            )
            statuses = [cone_diff[t]["stage2_graph_axioms"]["status"] for t in effective_targets]
            if any(s == "failed" for s in statuses):
                target_check_status = "failed"
            elif any(s == "incomplete" for s in statuses):
                target_check_status = "incomplete"
            else:
                target_check_status = "passed"

    # Whole-file axiom & safety gate (always enforced when Pass 1 ran!)
    whole_file_ok = True
    if p1_report is not None:
        whole_file_ok = (
            p1_report["ram_gate_passed"] is True
            and p1_report["uncompressed_sha256_verified"] is not False
            and p1_report["axioms_strictly_allowed"] is True
            and p1_report["unsafe_or_partial_count"] == 0
        )

    if not whole_file_ok or p2_report["ie_lookup_misses"] != 0 or target_check_status in ("failed", "incomplete"):
        overall_status = "failed" if (not whole_file_ok or p2_report["ie_lookup_misses"] != 0 or target_check_status == "failed") else "incomplete"
    elif target_check_status == "passed":
        overall_status = "passed"
    else:
        overall_status = "not_checked"

    full = {
        "overall_status": overall_status,
        "target_check_status": target_check_status,
        "whole_file_axioms_ok": whole_file_ok,
        "comparator_manifests": comparator_meta["manifests"] if comparator_meta else None,
        "allowed_axioms": sorted(effective_allowed_axioms),
        "pass1_flat_dag": p1_report,
        "pass2_mmap_dfs": p2_report,
        "duckdb_load": duck_report,
        "target_checks": cone_diff,
    }
    out_file = args.report_path or (
        REPO_ROOT / "warehouse" / (
            "stage2_v2_sample_benchmark.json" if args.max_uncompressed_mb > 0 else "stage2_benchmark_report.json"
        )
    )
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(full, indent=2), encoding="utf-8")
    print(json.dumps(full, indent=2))

    return 0 if overall_status in ("passed", "not_checked") else 1


if __name__ == "__main__":
    raise SystemExit(main())
