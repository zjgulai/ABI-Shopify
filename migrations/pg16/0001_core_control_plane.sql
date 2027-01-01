-- ABI-Shopify Control Plane — Migration 0001: Core Control Plane Schema (PostgreSQL 16)
-- Policy: Expand-and-Contract, idempotent, fail-closed multi-tenant + store RLS.
-- Context variables (set per transaction via SET LOCAL / set_config(..., true)):
--   app.tenant_id  -> active tenant identifier
--   app.store_id   -> active store identifier (required for all 5 store-scoped tables)
-- Safety: Missing or empty context resolves to NULL via NULLIF(current_setting(..., true), ''),
--         returning 0 rows on reads and rejecting writes with RLS violations.

BEGIN;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------------------------------------------------------------------------
-- Helper Functions
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION app_current_tenant_id()
RETURNS TEXT
LANGUAGE sql
STABLE
AS $$
    SELECT NULLIF(current_setting('app.tenant_id', true), '');
$$;

COMMENT ON FUNCTION app_current_tenant_id() IS
    'Returns the transaction-scoped app.tenant_id or NULL when unset/blank (fail-closed).';

CREATE OR REPLACE FUNCTION app_current_store_id()
RETURNS TEXT
LANGUAGE sql
STABLE
AS $$
    SELECT NULLIF(current_setting('app.store_id', true), '');
$$;

COMMENT ON FUNCTION app_current_store_id() IS
    'Returns the transaction-scoped app.store_id or NULL when unset/blank (fail-closed).';

CREATE OR REPLACE FUNCTION set_row_updated_at()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    NEW.updated_at := now();
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION forbid_ledger_mutations_mutation()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'ledger_mutations is immutable: % is prohibited', TG_OP
        USING ERRCODE = '55000';
END;
$$;

COMMENT ON FUNCTION forbid_ledger_mutations_mutation() IS
    'Unconditionally blocks UPDATE/DELETE mutations against the append-only ledger_mutations table.';

-- ---------------------------------------------------------------------------
-- 1. tenants (tenant-scoped)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS tenants (
    tenant_id       TEXT        PRIMARY KEY,
    tenant_slug     TEXT        NOT NULL UNIQUE,
    display_name    TEXT        NOT NULL,
    status          TEXT        NOT NULL DEFAULT 'ACTIVE',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT chk_tenants_id_nonblank
        CHECK (btrim(tenant_id) <> ''),
    CONSTRAINT chk_tenants_slug_format
        CHECK (btrim(tenant_slug) <> '' AND tenant_slug ~ '^[a-z0-9][a-z0-9_-]*$'),
    CONSTRAINT chk_tenants_display_name_nonblank
        CHECK (btrim(display_name) <> ''),
    CONSTRAINT chk_tenants_status
        CHECK (status IN ('ACTIVE', 'SUSPENDED', 'ARCHIVED'))
);

-- ---------------------------------------------------------------------------
-- 2. brands (tenant-scoped)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS brands (
    brand_id        TEXT        PRIMARY KEY,
    tenant_id       TEXT        NOT NULL REFERENCES tenants (tenant_id) ON DELETE RESTRICT,
    brand_code      TEXT        NOT NULL,
    display_name    TEXT        NOT NULL,
    is_flagship     BOOLEAN     NOT NULL DEFAULT FALSE,
    status          TEXT        NOT NULL DEFAULT 'ACTIVE',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_brands_tenant_brand UNIQUE (tenant_id, brand_id),
    CONSTRAINT uq_brands_tenant_code UNIQUE (tenant_id, brand_code),
    CONSTRAINT chk_brands_id_nonblank
        CHECK (btrim(brand_id) <> ''),
    CONSTRAINT chk_brands_code_nonblank
        CHECK (btrim(brand_code) <> ''),
    CONSTRAINT chk_brands_display_name_nonblank
        CHECK (btrim(display_name) <> ''),
    CONSTRAINT chk_brands_status
        CHECK (status IN ('ACTIVE', 'SUSPENDED', 'ARCHIVED'))
);

CREATE INDEX IF NOT EXISTS idx_brands_tenant_created
    ON brands (tenant_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- 3. stores (tenant + store scoped)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS stores (
    store_id                    TEXT        PRIMARY KEY,
    tenant_id                   TEXT        NOT NULL,
    brand_id                    TEXT        NOT NULL,
    myshopify_domain            TEXT        NOT NULL UNIQUE,
    display_name                TEXT        NOT NULL,
    encrypted_credentials_blob  BYTEA       NOT NULL,
    dek_key_id                  TEXT        NOT NULL,
    store_status                TEXT        NOT NULL DEFAULT 'PROVISIONING',
    timezone                    TEXT        NOT NULL DEFAULT 'UTC',
    currency_code               CHAR(3)     NOT NULL DEFAULT 'USD',
    is_benchmark_store          BOOLEAN     NOT NULL DEFAULT FALSE,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_stores_tenant_store UNIQUE (tenant_id, store_id),
    CONSTRAINT fk_stores_tenant_brand
        FOREIGN KEY (tenant_id, brand_id)
        REFERENCES brands (tenant_id, brand_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_stores_id_nonblank
        CHECK (btrim(store_id) <> ''),
    CONSTRAINT chk_stores_domain_format
        CHECK (myshopify_domain ~ '^[a-z0-9][a-z0-9-]*\.myshopify\.com$'),
    CONSTRAINT chk_stores_display_name_nonblank
        CHECK (btrim(display_name) <> ''),
    CONSTRAINT chk_stores_credentials_nonempty
        CHECK (octet_length(encrypted_credentials_blob) > 0),
    CONSTRAINT chk_stores_dek_key_id_nonblank
        CHECK (btrim(dek_key_id) <> ''),
    CONSTRAINT chk_stores_status
        CHECK (store_status IN ('PROVISIONING', 'ACTIVE', 'PAUSED', 'READ_ONLY', 'DECOMMISSIONED')),
    CONSTRAINT chk_stores_timezone_nonblank
        CHECK (btrim(timezone) <> ''),
    CONSTRAINT chk_stores_currency_code
        CHECK (currency_code ~ '^[A-Z]{3}$')
);

CREATE INDEX IF NOT EXISTS idx_stores_tenant_store_created
    ON stores (tenant_id, store_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_stores_tenant_brand
    ON stores (tenant_id, brand_id);

-- ---------------------------------------------------------------------------
-- 4. ledger_mutations (immutable write ledger; tenant + store scoped)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS ledger_mutations (
    mutation_id             UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    parent_mutation_id      UUID        NULL,
    tenant_id               TEXT        NOT NULL,
    store_id                TEXT        NOT NULL,
    actor_type              TEXT        NOT NULL,
    actor_id                TEXT        NOT NULL,
    autonomy_level          TEXT        NOT NULL,
    idempotency_key         TEXT        NOT NULL UNIQUE,
    entity_gid              TEXT        NOT NULL,
    before_snapshot_json    JSONB       NOT NULL,
    after_snapshot_json     JSONB       NOT NULL,
    diff_patch_json         JSONB       NOT NULL,
    e2e_evidence_ref        TEXT        NULL,
    verify_status           TEXT        NOT NULL DEFAULT 'PENDING',
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_ledger_mutations_tenant_store_id
        UNIQUE (tenant_id, store_id, mutation_id),
    CONSTRAINT fk_ledger_mutations_tenant_store
        FOREIGN KEY (tenant_id, store_id)
        REFERENCES stores (tenant_id, store_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_ledger_mutations_parent
        FOREIGN KEY (tenant_id, store_id, parent_mutation_id)
        REFERENCES ledger_mutations (tenant_id, store_id, mutation_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_ledger_mutations_actor_type
        CHECK (actor_type IN ('HUMAN', 'AGENT', 'ROUTINE')),
    CONSTRAINT chk_ledger_mutations_actor_id_nonblank
        CHECK (btrim(actor_id) <> ''),
    CONSTRAINT chk_ledger_mutations_autonomy_level
        CHECK (autonomy_level IN ('L0', 'L1', 'L2', 'L3')),
    CONSTRAINT chk_ledger_mutations_idempotency_key_nonblank
        CHECK (btrim(idempotency_key) <> ''),
    CONSTRAINT chk_ledger_mutations_entity_gid
        CHECK (entity_gid LIKE 'gid://shopify/%'),
    CONSTRAINT chk_ledger_mutations_e2e_ref_nonblank
        CHECK (e2e_evidence_ref IS NULL OR btrim(e2e_evidence_ref) <> ''),
    CONSTRAINT chk_ledger_mutations_verify_status
        CHECK (verify_status IN ('PENDING', 'VERIFIED', 'FAILED', 'ROLLED_BACK'))
);

CREATE INDEX IF NOT EXISTS idx_ledger_mutations_tenant_store_created
    ON ledger_mutations (tenant_id, store_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ledger_mutations_tenant_store_entity
    ON ledger_mutations (tenant_id, store_id, entity_gid, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ledger_mutations_parent
    ON ledger_mutations (parent_mutation_id)
    WHERE parent_mutation_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_ledger_mutations_diff_patch_gin
    ON ledger_mutations USING GIN (diff_patch_json);

-- ---------------------------------------------------------------------------
-- 5. waitpoints (HITL approval / delayed re-verification; tenant + store scoped)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS waitpoints (
    waitpoint_id                UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id                   TEXT        NOT NULL,
    store_id                    TEXT        NOT NULL,
    proposal_id                 TEXT        NOT NULL,
    mutation_id                 UUID        NULL,
    waitpoint_type              TEXT        NOT NULL,
    status                      TEXT        NOT NULL DEFAULT 'WAITING',
    resume_payload_json         JSONB       NULL,
    expires_at                  TIMESTAMPTZ NOT NULL,
    callback_race_buffer_json   JSONB       NULL,
    resolved_by                 TEXT        NULL,
    resumed_at                  TIMESTAMPTZ NULL,
    created_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_waitpoints_tenant_store
        FOREIGN KEY (tenant_id, store_id)
        REFERENCES stores (tenant_id, store_id)
        ON DELETE RESTRICT,
    CONSTRAINT fk_waitpoints_mutation
        FOREIGN KEY (tenant_id, store_id, mutation_id)
        REFERENCES ledger_mutations (tenant_id, store_id, mutation_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_waitpoints_proposal_id_nonblank
        CHECK (btrim(proposal_id) <> ''),
    CONSTRAINT chk_waitpoints_type
        CHECK (waitpoint_type IN ('APPROVAL', 'DELAY_REVERIFY')),
    CONSTRAINT chk_waitpoints_status
        CHECK (status IN ('WAITING', 'RESUMED', 'REJECTED', 'EXPIRED', 'CANCELLED')),
    CONSTRAINT chk_waitpoints_finite_expiry
        CHECK (isfinite(expires_at) AND expires_at > created_at),
    CONSTRAINT chk_waitpoints_resolved_by_nonblank
        CHECK (resolved_by IS NULL OR btrim(resolved_by) <> ''),
    CONSTRAINT chk_waitpoints_resumed_at_finite
        CHECK (resumed_at IS NULL OR isfinite(resumed_at))
);

CREATE INDEX IF NOT EXISTS idx_waitpoints_tenant_store_created
    ON waitpoints (tenant_id, store_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_waitpoints_active_lookup
    ON waitpoints (tenant_id, store_id, status, expires_at)
    WHERE status = 'WAITING';

CREATE INDEX IF NOT EXISTS idx_waitpoints_proposal_lookup
    ON waitpoints (tenant_id, store_id, proposal_id);

-- ---------------------------------------------------------------------------
-- 6. policy_field_exceptions (scoped field exceptions; tenant + store scoped)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS policy_field_exceptions (
    exception_id            UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               TEXT        NOT NULL,
    store_id                TEXT        NOT NULL,
    entity_selector_json    JSONB       NOT NULL,
    rule_code               TEXT        NOT NULL,
    target_field            TEXT        NOT NULL,
    reason_code             TEXT        NOT NULL,
    approved_by             TEXT        NOT NULL,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at              TIMESTAMPTZ NOT NULL,
    revoked_at              TIMESTAMPTZ NULL,
    CONSTRAINT fk_policy_field_exceptions_tenant_store
        FOREIGN KEY (tenant_id, store_id)
        REFERENCES stores (tenant_id, store_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_policy_exception_selector_nonempty_object
        CHECK (jsonb_typeof(entity_selector_json) = 'object' AND entity_selector_json <> '{}'::jsonb),
    CONSTRAINT chk_policy_exception_rule_code_nonblank
        CHECK (btrim(rule_code) <> ''),
    CONSTRAINT chk_policy_exception_target_field
        CHECK (
            btrim(target_field) <> ''
            AND btrim(target_field) <> '*'
            AND lower(btrim(target_field)) <> 'all'
        ),
    CONSTRAINT chk_policy_exception_reason_code_nonblank
        CHECK (btrim(reason_code) <> ''),
    CONSTRAINT chk_policy_exception_approved_by_nonblank
        CHECK (btrim(approved_by) <> ''),
    CONSTRAINT chk_policy_exception_finite_expiry
        CHECK (isfinite(expires_at) AND expires_at > created_at),
    CONSTRAINT chk_policy_exception_revoked_at_finite
        CHECK (revoked_at IS NULL OR isfinite(revoked_at))
);

CREATE INDEX IF NOT EXISTS idx_policy_field_exceptions_tenant_store_created
    ON policy_field_exceptions (tenant_id, store_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_policy_field_exceptions_active
    ON policy_field_exceptions (tenant_id, store_id, rule_code, expires_at)
    WHERE revoked_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_policy_field_exceptions_selector_gin
    ON policy_field_exceptions USING GIN (entity_selector_json);

-- ---------------------------------------------------------------------------
-- 7. audit_denominator_ledger (conservation equation; tenant + store scoped)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS audit_denominator_ledger (
    audit_id                UUID        PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id               TEXT        NOT NULL,
    store_id                TEXT        NOT NULL,
    audit_scope             TEXT        NOT NULL DEFAULT 'catalog_governance',
    baseline_count          BIGINT      NOT NULL CHECK (baseline_count >= 0),
    scope_excluded_count    BIGINT      NOT NULL CHECK (scope_excluded_count >= 0),
    true_remediated_count   BIGINT      NOT NULL CHECK (true_remediated_count >= 0),
    newly_introduced_count  BIGINT      NOT NULL CHECK (newly_introduced_count >= 0),
    current_open_count      BIGINT      NOT NULL CHECK (current_open_count >= 0),
    is_balanced             BOOLEAN     GENERATED ALWAYS AS (
        current_open_count = (baseline_count - scope_excluded_count - true_remediated_count + newly_introduced_count)
    ) STORED,
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_audit_denominator_ledger_tenant_store
        FOREIGN KEY (tenant_id, store_id)
        REFERENCES stores (tenant_id, store_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_audit_denominator_scope_nonblank
        CHECK (btrim(audit_scope) <> ''),
    CONSTRAINT chk_audit_denominator_balanced
        CHECK (
            current_open_count = baseline_count - scope_excluded_count - true_remediated_count + newly_introduced_count
        )
);

CREATE INDEX IF NOT EXISTS idx_audit_denominator_ledger_tenant_store_created
    ON audit_denominator_ledger (tenant_id, store_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_audit_denominator_ledger_scope
    ON audit_denominator_ledger (tenant_id, store_id, audit_scope, created_at DESC);

-- ---------------------------------------------------------------------------
-- Triggers (updated_at maintenance + immutable ledger enforcement)
-- ---------------------------------------------------------------------------

DROP TRIGGER IF EXISTS trg_tenants_set_updated_at ON tenants;
CREATE TRIGGER trg_tenants_set_updated_at
    BEFORE UPDATE ON tenants
    FOR EACH ROW
    EXECUTE FUNCTION set_row_updated_at();

DROP TRIGGER IF EXISTS trg_brands_set_updated_at ON brands;
CREATE TRIGGER trg_brands_set_updated_at
    BEFORE UPDATE ON brands
    FOR EACH ROW
    EXECUTE FUNCTION set_row_updated_at();

DROP TRIGGER IF EXISTS trg_stores_set_updated_at ON stores;
CREATE TRIGGER trg_stores_set_updated_at
    BEFORE UPDATE ON stores
    FOR EACH ROW
    EXECUTE FUNCTION set_row_updated_at();

DROP TRIGGER IF EXISTS trg_waitpoints_set_updated_at ON waitpoints;
CREATE TRIGGER trg_waitpoints_set_updated_at
    BEFORE UPDATE ON waitpoints
    FOR EACH ROW
    EXECUTE FUNCTION set_row_updated_at();

DROP TRIGGER IF EXISTS trg_ledger_mutations_immutable ON ledger_mutations;
CREATE TRIGGER trg_ledger_mutations_immutable
    BEFORE UPDATE OR DELETE ON ledger_mutations
    FOR EACH STATEMENT
    EXECUTE FUNCTION forbid_ledger_mutations_mutation();

-- ---------------------------------------------------------------------------
-- Row-Level Security (ENABLE + FORCE on all 7 tables; fail-closed FOR ALL)
-- ---------------------------------------------------------------------------

ALTER TABLE tenants ENABLE ROW LEVEL SECURITY;
ALTER TABLE tenants FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_tenants_isolation ON tenants;
CREATE POLICY p_tenants_isolation ON tenants
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

ALTER TABLE brands ENABLE ROW LEVEL SECURITY;
ALTER TABLE brands FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_brands_isolation ON brands;
CREATE POLICY p_brands_isolation ON brands
    FOR ALL
    USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
    WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

ALTER TABLE stores ENABLE ROW LEVEL SECURITY;
ALTER TABLE stores FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_stores_isolation ON stores;
CREATE POLICY p_stores_isolation ON stores
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    );

ALTER TABLE ledger_mutations ENABLE ROW LEVEL SECURITY;
ALTER TABLE ledger_mutations FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_ledger_mutations_isolation ON ledger_mutations;
CREATE POLICY p_ledger_mutations_isolation ON ledger_mutations
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    );

ALTER TABLE waitpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE waitpoints FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_waitpoints_isolation ON waitpoints;
CREATE POLICY p_waitpoints_isolation ON waitpoints
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    );

ALTER TABLE policy_field_exceptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE policy_field_exceptions FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_policy_field_exceptions_isolation ON policy_field_exceptions;
CREATE POLICY p_policy_field_exceptions_isolation ON policy_field_exceptions
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    );

ALTER TABLE audit_denominator_ledger ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_denominator_ledger FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_audit_denominator_ledger_isolation ON audit_denominator_ledger;
CREATE POLICY p_audit_denominator_ledger_isolation ON audit_denominator_ledger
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
