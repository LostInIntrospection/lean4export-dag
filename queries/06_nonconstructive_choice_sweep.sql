-- 06_nonconstructive_choice_sweep.sql
-- Sweep the semantic statement cone of project/challenge theorems for non-constructive
-- choice primitives (`Classical.epsilon`, `Classical.choose`,
-- `Classical.indefiniteDescription`, `Nonempty.some`, `Quot.out`) called directly
-- by project/challenge definitions (excluding internal Mathlib library calls).

WITH RECURSIVE project_nodes(decl_id) AS (
    SELECT DISTINCT dst_decl_id AS decl_id
    FROM dep_edges
    WHERE edge_source = 'stage2_kernel_ndjson'
      AND target_scope IN ('challenge', 'project', 'gln')
),
roots(decl_id) AS (
    -- Project/challenge theorems (roots whose type touches at least one project/challenge def
    -- or which are themselves in project_nodes, and are not library theorems)
    SELECT DISTINCT d.decl_id
    FROM declarations d
    WHERE d.ingest_stage = 2
      AND d.kind = 'theorem'
      AND NOT d.is_compiler_generated
      AND (
          d.decl_id IN (SELECT decl_id FROM project_nodes)
          OR EXISTS (
              SELECT 1 FROM dep_edges e
              WHERE e.src_decl_id = d.decl_id
                AND e.edge_source = 'stage2_kernel_ndjson'
                AND e.edge_role = 'type'
                AND e.target_scope IN ('challenge', 'project', 'gln')
          )
      )
),
cone(root_id, decl_id, depth) AS (
    SELECT decl_id AS root_id, decl_id, 0 AS depth FROM roots
    UNION
    SELECT c.root_id, e.dst_decl_id, c.depth + 1
    FROM cone c
    JOIN declarations ds ON ds.decl_id = c.decl_id
    JOIN dep_edges e
      ON e.src_decl_id = c.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
    WHERE c.depth < 32
      AND e.target_scope IN ('challenge', 'project', 'gln')
      AND (
          (ds.kind = 'theorem' AND e.edge_role = 'type')
          OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
      )
)
SELECT
    e.dst_decl_id AS choice_primitive,
    e.src_decl_id AS direct_caller,
    ds.kind AS caller_kind,
    COUNT(DISTINCT c.root_id) AS affected_roots,
    MIN(c.depth) + 1 AS min_hop_from_root
FROM cone c
JOIN declarations ds ON ds.decl_id = c.decl_id
JOIN dep_edges e
  ON e.src_decl_id = c.decl_id
 AND e.edge_source = 'stage2_kernel_ndjson'
WHERE e.dst_decl_id IN (
    'Classical.epsilon',
    'Classical.choose',
    'Exists.choose',
    'Classical.indefiniteDescription',
    'Nonempty.some',
    'Quot.out'
)
  AND (
      (ds.kind = 'theorem' AND e.edge_role = 'type')
      OR ds.kind IN ('def', 'inductive', 'ctor', 'opaque', 'axiom', 'quot')
  )
GROUP BY e.dst_decl_id, e.src_decl_id, ds.kind
ORDER BY affected_roots DESC, min_hop_from_root ASC, direct_caller ASC;
