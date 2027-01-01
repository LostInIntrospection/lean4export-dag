-- 08_namespace_leaf_breakdown.sql
-- Generic library-leaf breakdown by top-level namespace for any Lean 4 target theorem.
-- Replace 'REPLACE_WITH_DECL_ID' with any declaration ID.

WITH RECURSIVE walk(decl_id, hop) AS (
    SELECT 'REPLACE_WITH_DECL_ID' AS decl_id, 0 AS hop
    UNION
    SELECT e.dst_decl_id, w.hop + 1
    FROM walk w
    JOIN declarations ds ON ds.decl_id = w.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = w.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE w.hop < 64
      AND e.target_scope IN ('challenge', 'project', 'gln')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
),
boundary AS (
    SELECT DISTINCT
        e.dst_decl_id AS leaf_id,
        e.target_scope AS scope,
        split_part(e.dst_decl_id, '.', 1) AS top_namespace
    FROM walk w
    JOIN declarations ds ON ds.decl_id = w.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = w.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE e.target_scope IN ('mathlib', 'lean_core')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
)
SELECT
    scope,
    top_namespace,
    COUNT(*) AS distinct_leaf_count
FROM boundary
GROUP BY scope, top_namespace
ORDER BY distinct_leaf_count DESC, top_namespace ASC;
