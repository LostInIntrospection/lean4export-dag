-- 02_graph_only_axioms.sql
-- Part A: Global check across all Stage 2 declarations for axioms and non-safe (unsafe/partial) defs.
-- Note: `unsafe`/`partial` status is stored in `declarations.safety` (NOT `kind`).

SELECT
    decl_id,
    kind,
    safety
FROM declarations
WHERE ingest_stage = 2
  AND (kind = 'axiom' OR safety != 'safe')
ORDER BY kind, safety, decl_id;

-- Part B: Per-theorem transitive graph-only axiom & safety check (type + value edges).
-- Replace 'Results.ramanujan' with any declaration ID.

WITH RECURSIVE proof_cone(decl_id, depth) AS (
    SELECT 'Results.ramanujan' AS decl_id, 0 AS depth
    UNION
    SELECT e.dst_decl_id, c.depth + 1
    FROM proof_cone c
    JOIN dep_edges e
      ON e.src_decl_id = c.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE c.depth < 64
)
SELECT DISTINCT
    d.decl_id,
    d.kind,
    d.safety
FROM proof_cone c
JOIN declarations d ON d.decl_id = c.decl_id
WHERE d.kind = 'axiom' OR d.safety != 'safe'
ORDER BY d.kind, d.safety, d.decl_id;
