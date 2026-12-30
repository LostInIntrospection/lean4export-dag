-- 03_mathlib_leaves.sql
-- Walk backward from a target theorem through custom/project definitions until hitting
-- Mathlib / Lean core leaves, and summarize leaf counts by top-level module prefix.
-- Replace 'Results.ramanujan_selberg' with any declaration ID.

WITH RECURSIVE walk(decl_id, hop) AS (
    SELECT 'Results.ramanujan_selberg' AS decl_id, 0 AS hop
    UNION
    SELECT e.dst_decl_id, w.hop + 1
    FROM walk w
    JOIN declarations ds ON ds.decl_id = w.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = w.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE w.hop < 64
      AND e.target_scope IN ('challenge', 'gln')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
),
boundary AS (
    SELECT DISTINCT e.dst_decl_id AS leaf_id, e.target_scope AS scope
    FROM walk w
    JOIN dep_edges e
      ON e.src_decl_id = w.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE e.target_scope IN ('mathlib', 'lean_core')
)
SELECT
    scope,
    split_part(leaf_id, '.', 1) AS top_namespace,
    COUNT(*) AS leaf_count
FROM boundary
GROUP BY scope, top_namespace
ORDER BY leaf_count DESC
LIMIT 25;
