-- ABI-Shopify Control Plane — Migration 0002: Proposals, Review Notes & Append-Only WAL (PostgreSQL 16)
-- Policy: Expand-and-Contract, idempotent, fail-closed multi-tenant + store RLS.
-- Precondition: Migration 0001 (0001_core_control_plane.sql) has already been applied.
-- Guarantee: trg_ledger_mutations_immutable remains untouched and active on ledger_mutations.

BEGIN;

-- ---------------------------------------------------------------------------
-- 1. Expand ledger_mutations for proposal linkage, state hashes, and WAL phases
-- ---------------------------------------------------------------------------

ALTER TABLE ledger_mutations
    ADD COLUMN IF NOT EXISTS proposal_id TEXT NULL,
    ADD COLUMN IF NOT EXISTS before_state_hash TEXT NULL,
    ADD COLUMN IF NOT EXISTS after_state_hash TEXT NULL;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_ledger_mutations_proposal_id_nonblank'
          AND conrelid = 'ledger_mutations'::regclass
    ) THEN
        ALTER TABLE ledger_mutations
            ADD CONSTRAINT chk_ledger_mutations_proposal_id_nonblank
            CHECK (proposal_id IS NULL OR btrim(proposal_id) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_ledger_mutations_before_hash_nonblank'
          AND conrelid = 'ledger_mutations'::regclass
    ) THEN
        ALTER TABLE ledger_mutations
            ADD CONSTRAINT chk_ledger_mutations_before_hash_nonblank
            CHECK (before_state_hash IS NULL OR btrim(before_state_hash) <> '');
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_ledger_mutations_after_hash_nonblank'
          AND conrelid = 'ledger_mutations'::regclass
    ) THEN
        ALTER TABLE ledger_mutations
            ADD CONSTRAINT chk_ledger_mutations_after_hash_nonblank
            CHECK (after_state_hash IS NULL OR btrim(after_state_hash) <> '');
    END IF;
END;
$$;

ALTER TABLE ledger_mutations
    DROP CONSTRAINT IF EXISTS chk_ledger_mutations_verify_status;

ALTER TABLE ledger_mutations
    ADD CONSTRAINT chk_ledger_mutations_verify_status
    CHECK (
        verify_status IN (
            'PENDING',
            'PRE_COMMIT',
            'READBACK_PASSED',
            'VERIFIED',
            'FAILED',
            'ROLLED_BACK'
        )
    );

CREATE INDEX IF NOT EXISTS idx_ledger_mutations_tenant_store_proposal
    ON ledger_mutations (tenant_id, store_id, proposal_id, created_at DESC)
    WHERE proposal_id IS NOT NULL;

-- ---------------------------------------------------------------------------
-- 2. proposals (tenant + store scoped change proposals)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS proposals (
    tenant_id               TEXT        NOT NULL,
    store_id                TEXT        NOT NULL,
    proposal_id             TEXT        NOT NULL,
    entity_gid              TEXT        NOT NULL,
    title                   TEXT        NOT NULL,
    autonomy_level          TEXT        NOT NULL,
    status                  TEXT        NOT NULL DEFAULT 'WAITING_APPROVAL',
    dry_run_diff_json       JSONB       NOT NULL,
    gate_results_json       JSONB       NOT NULL,
    evidences_json          JSONB       NOT NULL,
    exception_rule_ref      TEXT        NULL,
    cm3_impact_json         JSONB       NOT NULL DEFAULT '{}'::jsonb,
    affected_sku_count      INTEGER     NOT NULL DEFAULT 1,
    waitpoint_timeout_label TEXT        NOT NULL DEFAULT '24h',
    before_snapshot_json    JSONB       NOT NULL DEFAULT '{}'::jsonb,
    after_snapshot_json     JSONB       NOT NULL DEFAULT '{}'::jsonb,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, store_id, proposal_id),
    CONSTRAINT fk_proposals_tenant_store
        FOREIGN KEY (tenant_id, store_id)
        REFERENCES stores (tenant_id, store_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_proposals_id_nonblank
        CHECK (btrim(proposal_id) <> ''),
    CONSTRAINT chk_proposals_entity_gid
        CHECK (entity_gid LIKE 'gid://shopify/%' AND length(entity_gid) > length('gid://shopify/')),
    CONSTRAINT chk_proposals_title_nonblank
        CHECK (btrim(title) <> ''),
    CONSTRAINT chk_proposals_autonomy_level
        CHECK (autonomy_level IN ('L0', 'L1', 'L2', 'L3')),
    CONSTRAINT chk_proposals_status
        CHECK (
            status IN (
                'WAITING_APPROVAL',
                'APPROVED_COMMITTED',
                'REJECTED',
                'RETURNED_FOR_REWRITE',
                'ROLLED_BACK'
            )
        ),
    CONSTRAINT chk_proposals_diff_nonempty_object
        CHECK (jsonb_typeof(dry_run_diff_json) = 'object' AND dry_run_diff_json <> '{}'::jsonb),
    CONSTRAINT chk_proposals_gate_results_array
        CHECK (jsonb_typeof(gate_results_json) = 'array'),
    CONSTRAINT chk_proposals_evidences_array
        CHECK (jsonb_typeof(evidences_json) = 'array'),
    CONSTRAINT chk_proposals_exception_ref_nonblank
        CHECK (exception_rule_ref IS NULL OR btrim(exception_rule_ref) <> ''),
    CONSTRAINT chk_proposals_cm3_impact_object
        CHECK (jsonb_typeof(cm3_impact_json) = 'object'),
    CONSTRAINT chk_proposals_affected_sku_nonnegative
        CHECK (affected_sku_count >= 0),
    CONSTRAINT chk_proposals_timeout_label_nonblank
        CHECK (btrim(waitpoint_timeout_label) <> ''),
    CONSTRAINT chk_proposals_before_snapshot_object
        CHECK (jsonb_typeof(before_snapshot_json) = 'object'),
    CONSTRAINT chk_proposals_after_snapshot_object
        CHECK (jsonb_typeof(after_snapshot_json) = 'object')
);

CREATE INDEX IF NOT EXISTS idx_proposals_tenant_store_status
    ON proposals (tenant_id, store_id, status, updated_at DESC);

CREATE INDEX IF NOT EXISTS idx_proposals_tenant_store_entity
    ON proposals (tenant_id, store_id, entity_gid);

-- ---------------------------------------------------------------------------
-- 3. proposal_review_notes (append-only review audit trail; tenant + store scoped)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION forbid_proposal_review_notes_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'proposal_review_notes is immutable: % is prohibited', TG_OP
        USING ERRCODE = '55000';
END;
$$;

COMMENT ON FUNCTION forbid_proposal_review_notes_mutation() IS
    'Unconditionally blocks UPDATE/DELETE mutations against the append-only proposal_review_notes table.';

CREATE TABLE IF NOT EXISTS proposal_review_notes (
    note_id         UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id       TEXT        NOT NULL,
    store_id        TEXT        NOT NULL,
    proposal_id     TEXT        NOT NULL,
    action          TEXT        NOT NULL,
    actor_id        TEXT        NOT NULL,
    comment         TEXT        NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_proposal_review_notes_proposal
        FOREIGN KEY (tenant_id, store_id, proposal_id)
        REFERENCES proposals (tenant_id, store_id, proposal_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_proposal_review_notes_action
        CHECK (action IN ('APPROVE', 'REJECT', 'RETURN_FOR_REWRITE')),
    CONSTRAINT chk_proposal_review_notes_actor_nonblank
        CHECK (btrim(actor_id) <> ''),
    CONSTRAINT chk_proposal_review_notes_rewrite_comment
        CHECK (action <> 'RETURN_FOR_REWRITE' OR btrim(comment) <> '')
);

CREATE INDEX IF NOT EXISTS idx_proposal_review_notes_lookup
    ON proposal_review_notes (tenant_id, store_id, proposal_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- 4. Triggers (updated_at on proposals + immutability on proposal_review_notes)
-- ---------------------------------------------------------------------------

DROP TRIGGER IF EXISTS trg_proposals_set_updated_at ON proposals;
CREATE TRIGGER trg_proposals_set_updated_at
    BEFORE UPDATE ON proposals
    FOR EACH ROW
    EXECUTE FUNCTION set_row_updated_at();

DROP TRIGGER IF EXISTS trg_proposal_review_notes_immutable ON proposal_review_notes;
CREATE TRIGGER trg_proposal_review_notes_immutable
    BEFORE UPDATE OR DELETE ON proposal_review_notes
    FOR EACH STATEMENT
    EXECUTE FUNCTION forbid_proposal_review_notes_mutation();

-- ---------------------------------------------------------------------------
-- 5. Row-Level Security (ENABLE + FORCE + fail-closed dual-key policy)
-- ---------------------------------------------------------------------------

ALTER TABLE proposals ENABLE ROW LEVEL SECURITY;
ALTER TABLE proposals FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_proposals_isolation ON proposals;
CREATE POLICY p_proposals_isolation ON proposals
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    );

ALTER TABLE proposal_review_notes ENABLE ROW LEVEL SECURITY;
ALTER TABLE proposal_review_notes FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_proposal_review_notes_isolation ON proposal_review_notes;
CREATE POLICY p_proposal_review_notes_isolation ON proposal_review_notes
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    );

COMMIT;
