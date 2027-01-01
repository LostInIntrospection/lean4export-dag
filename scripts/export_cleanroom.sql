-- export_cleanroom.sql
-- Deterministic read-only extraction of the compiled statement-layer dependency subgraph
-- for constantterm/gln@2e2c0bfdd88e seeded from all 3,858 comparator.json roots
-- (covering all 29 Results.* headlines plus the 19 extra proof-side comparator targets).
--
-- Usage:
--   1. Create temp table `comparator_roots(decl_id VARCHAR)` populated from comparator.json.
--   2. Execute this script against a read-only DuckDB built by lean4export-dag.

.bail on

-- 1. Transitive Statement-Layer Traversal
--    From theorems: follow `edge_role = 'type'` ONLY.
--    From defs/inductives/ctors/opaques/axioms/quots: follow all statement-defining roles
--    (`type`, `value`, `ctor`, `inductive_type`, `rec_rule`, `quot`) across project/challenge scope.
CREATE TEMP TABLE stmt_walk AS
WITH RECURSIVE walk(decl_id, depth) AS (
    SELECT DISTINCT decl_id, 0 AS depth
    FROM comparator_roots
    UNION
    SELECT e.dst_decl_id, w.depth + 1
    FROM walk w
    JOIN declarations ds ON ds.decl_id = w.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = w.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE w.depth < 64
      AND e.target_scope IN ('challenge', 'project', 'gln')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
)
SELECT DISTINCT decl_id FROM walk;

-- 2. Materialize Statement-Layer Edges (including immediate Mathlib / Lean core boundary edges)
CREATE TEMP TABLE dep_edges_stmt AS
SELECT DISTINCT
    e.src_decl_id,
    e.dst_decl_id,
    e.edge_role,
    e.target_scope
FROM stmt_walk w
JOIN declarations ds ON ds.decl_id = w.decl_id
JOIN dep_edges e
  ON e.src_decl_id = w.decl_id
 AND e.edge_source = 'stage2_kernel_ndjson'
WHERE (
    (ds.kind = 'theorem' AND e.edge_role = 'type')
    OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
);

-- 3. Materialize Distinct Statement-Layer Declarations (including Mathlib / Lean core leaves)
CREATE TEMP TABLE declarations_stmt AS
SELECT DISTINCT
    d.decl_id,
    d.kind,
    d.safety,
    d.is_compiler_generated
FROM declarations d
WHERE d.ingest_stage = 2
  AND d.decl_id IN (
      SELECT decl_id FROM stmt_walk
      UNION
      SELECT src_decl_id FROM dep_edges_stmt
      UNION
      SELECT dst_decl_id FROM dep_edges_stmt
  );

-- 4. Deterministic Ordered CSV Exports (explicit allowlisted columns only)
COPY (
    SELECT decl_id, kind, safety, is_compiler_generated
    FROM declarations_stmt
    ORDER BY decl_id ASC
) TO 'out/declarations_stmt.csv' (HEADER, DELIMITER ',');

COPY (
    SELECT src_decl_id, dst_decl_id, edge_role, target_scope
    FROM dep_edges_stmt
    ORDER BY src_decl_id ASC, dst_decl_id ASC, edge_role ASC, target_scope ASC
) TO 'out/dep_edges_stmt.csv' (HEADER, DELIMITER ',');
