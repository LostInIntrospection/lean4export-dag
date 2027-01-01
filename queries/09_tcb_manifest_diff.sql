-- 09_tcb_manifest_diff.sql
-- Cryptographic Trust Boundary (TCB) manifest diff for production Lean 4 / Aeneas proofs.
-- Traverses the full transitive kernel dependency cone of every registered entrypoint
-- (using lean4export-dag's canonical schema: `declarations`, `dep_edges`, `entrypoint_map`, `tcb_manifest`)
-- and flags every `sorryAx`, compiler-trust axiom (`Lean.ofReduceBool`, `Lean.trustCompiler`),
-- non-standard axiom, opaque declaration, or `unsafe`/`partial` definition missing TCB sign-off.

WITH RECURSIVE ProductionCone(entrypoint_id, fips_algorithm, target_arch, decl_id) AS (
    SELECT
        em.entrypoint_id,
        em.fips_algorithm,
        em.target_arch,
        em.spec_theorem_id AS decl_id
    FROM entrypoint_map em
    UNION
    SELECT
        pc.entrypoint_id,
        pc.fips_algorithm,
        pc.target_arch,
        e.dst_decl_id AS decl_id
    FROM ProductionCone pc
    JOIN dep_edges e
      ON e.src_decl_id = pc.decl_id
     AND e.edge_source = 'stage2_kernel_ndjson'
),
FlaggedTCBItems AS (
    SELECT DISTINCT
        pc.entrypoint_id,
        pc.fips_algorithm,
        pc.target_arch,
        d.decl_id,
        d.kind,
        d.safety,
        CASE
            WHEN d.decl_id = 'sorryAx' THEN 'UNSOUND_SORRY_ESCAPE'
            WHEN d.decl_id IN ('Lean.ofReduceBool', 'Lean.trustCompiler')
              OR d.decl_id LIKE '%._native.native_decide.%'
              OR d.decl_id LIKE '%._native.bv_decide.%'
              OR d.decl_id LIKE '%._native.decide.%'
            THEN 'NATIVE_DECIDE_OR_BV_DECIDE_COMPILER_TRUST'
            WHEN d.kind = 'axiom' AND d.decl_id NOT IN ('propext', 'Quot.sound', 'Classical.choice') THEN 'UNAUTHORIZED_AXIOM'
            WHEN d.kind = 'opaque' THEN 'UNAUTHORIZED_OPAQUE'
            WHEN d.safety = 'unsafe' THEN 'UNSAFE_PRIMITIVE'
            WHEN d.safety = 'partial' THEN 'PARTIAL_FUNCTION'
            ELSE 'CLEAN'
        END AS violation_reason
    FROM ProductionCone pc
    JOIN declarations d
      ON d.decl_id = pc.decl_id
     AND d.ingest_stage = 2
    WHERE d.decl_id = 'sorryAx'
       OR (d.kind = 'axiom' AND d.decl_id NOT IN ('propext', 'Quot.sound', 'Classical.choice'))
       OR d.kind = 'opaque'
       OR d.safety IN ('unsafe', 'partial')
)
SELECT
    f.entrypoint_id,
    f.fips_algorithm,
    f.target_arch,
    f.decl_id,
    f.kind,
    f.safety,
    f.violation_reason,
    COALESCE(tm.tcb_category, 'UNREGISTERED') AS tcb_category,
    COALESCE(tm.justification, 'MISSING_TCB_SIGNOFF') AS audit_status
FROM FlaggedTCBItems f
LEFT JOIN tcb_manifest tm
  ON tm.decl_id = f.decl_id
 AND (tm.target_arch = 'ALL' OR tm.target_arch = f.target_arch)
WHERE tm.decl_id IS NULL
   OR f.violation_reason = 'UNSOUND_SORRY_ESCAPE'
ORDER BY f.fips_algorithm, f.entrypoint_id, f.violation_reason, f.decl_id;
