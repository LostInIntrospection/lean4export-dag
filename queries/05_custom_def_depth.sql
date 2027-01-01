-- 05_custom_def_depth.sql
-- Measure how many transitive custom/Challenge definitions sit beneath a Results.* theorem
-- before reaching Mathlib/Lean core leaves.
-- Replace 'Results.p_curvature_theorem' with any declaration ID.

WITH RECURSIVE cone(decl_id, depth) AS (
    SELECT 'Results.p_curvature_theorem' AS decl_id, 0 AS depth
    UNION
    SELECT e.dst_decl_id, c.depth + 1
    FROM cone c
    JOIN declarations ds ON ds.decl_id = c.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = c.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE c.depth < 64
      AND e.target_scope IN ('challenge', 'project', 'gln')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
)
SELECT
    d.kind,
    COUNT(DISTINCT c.decl_id) AS custom_decl_count,
    MAX(c.depth) AS max_hop_depth
FROM cone c
JOIN declarations d ON d.decl_id = c.decl_id
WHERE c.depth > 0
GROUP BY d.kind
ORDER BY custom_decl_count DESC;
