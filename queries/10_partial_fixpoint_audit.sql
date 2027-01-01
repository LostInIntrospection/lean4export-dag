-- 10_partial_fixpoint_audit.sql
-- Identify every partial fixpoint / divergence construct (`partial_fixpoint`, `Lean.Order.fix`,
-- `Aeneas.Diverge`, `loop_fix`, or `safety = 'partial'`) transitively reachable from production
-- entrypoints, and check whether a `sorryAx`-free specification/progress/termination theorem
-- references that loop node.

WITH RECURSIVE ProductionCallGraph(entrypoint_id, fips_algorithm, decl_id) AS (
    SELECT
        em.entrypoint_id,
        em.fips_algorithm,
        em.lean_decl_id AS decl_id
    FROM entrypoint_map em
    UNION
    SELECT
        cg.entrypoint_id,
        cg.fips_algorithm,
        e.dst_decl_id AS decl_id
    FROM ProductionCallGraph cg
    JOIN dep_edges e
      ON e.src_decl_id = cg.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
),
ReachableLoops AS (
    SELECT DISTINCT
        pcg.entrypoint_id,
        pcg.fips_algorithm,
        d.decl_id AS loop_node_id,
        d.kind,
        d.safety
    FROM ProductionCallGraph pcg
    JOIN declarations d
      ON d.decl_id = pcg.decl_id
     AND d.ingest_stage = 2
    WHERE d.safety = 'partial'
       OR d.decl_id LIKE '%partial_fixpoint%'
       OR d.decl_id LIKE '%Diverge%'
       OR d.decl_id LIKE '%loop_fix%'
       OR EXISTS (
           SELECT 1 FROM dep_edges e2
           WHERE e2.src_decl_id = d.decl_id
             AND e2.edge_source = 'stage2_kernel_ndjson'
             AND e2.dst_decl_id IN ('Lean.Order.fix', 'Lean.Order.PartialOrder.fix', 'Aeneas.Diverge.fix')
       )
),
SorryDecls AS (
    SELECT DISTINCT src_decl_id AS decl_id
    FROM dep_edges
    WHERE edge_source = 'stage2_kernel_ndjson'
      AND dst_decl_id = 'sorryAx'
),
LoopSpecCoverage AS (
    SELECT
        rl.entrypoint_id,
        rl.fips_algorithm,
        rl.loop_node_id,
        rl.safety,
        th.decl_id AS spec_theorem_id,
        (sd.decl_id IS NOT NULL) AS direct_sorry
    FROM ReachableLoops rl
    LEFT JOIN dep_edges rev
      ON rev.dst_decl_id = rl.loop_node_id
     AND rev.edge_source = 'stage2_kernel_ndjson'
     AND rev.edge_role = 'type'
    LEFT JOIN declarations th
      ON th.decl_id = rev.src_decl_id
     AND th.kind = 'theorem'
     AND (
         th.decl_id LIKE '%.spec'
         OR th.decl_id LIKE '%termination%'
         OR th.decl_id LIKE '%progress%'
     )
    LEFT JOIN SorryDecls sd ON sd.decl_id = th.decl_id
)
SELECT
    entrypoint_id,
    fips_algorithm,
    loop_node_id,
    safety,
    COUNT(DISTINCT spec_theorem_id) FILTER (WHERE NOT direct_sorry) AS clean_spec_theorems,
    CASE
        WHEN COUNT(DISTINCT spec_theorem_id) = 0 THEN 'FAIL_UNSPECIFIED_LOOP'
        WHEN COUNT(DISTINCT spec_theorem_id) FILTER (WHERE NOT direct_sorry) = 0 THEN 'FAIL_VACUOUS_SORRY_PROOF'
        ELSE 'PASS_SPEC_LINKED'
    END AS loop_audit_status
FROM LoopSpecCoverage
GROUP BY entrypoint_id, fips_algorithm, loop_node_id, safety
ORDER BY loop_audit_status ASC, fips_algorithm, entrypoint_id, loop_node_id;
