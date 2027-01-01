-- ABI-Shopify Control Plane — Migration 0003: Wave 11 AI Call Traces & Empirical KB (PostgreSQL 16)
-- Policy: Expand-and-Contract, idempotent, fail-closed multi-tenant + store RLS (11/11 tables).
-- Precondition: Migrations 0001 and 0002 have already been applied and remain immutable.

BEGIN;

-- ---------------------------------------------------------------------------
-- 1. Table 10: ai_call_traces (tenant + store scoped LLM call audit ledger)
-- ---------------------------------------------------------------------------

CREATE OR REPLACE FUNCTION forbid_ai_call_traces_delete()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    RAISE EXCEPTION 'ai_call_traces prohibits DELETE: % is forbidden', TG_OP
        USING ERRCODE = '55000';
END;
$$;

COMMENT ON FUNCTION forbid_ai_call_traces_delete() IS
    'Unconditionally blocks DELETE against ai_call_traces while allowing controlled UPDATE of human_override fields.';

CREATE TABLE IF NOT EXISTS ai_call_traces (
    trace_id                 TEXT            NOT NULL,
    tenant_id                TEXT            NOT NULL,
    store_id                 TEXT            NOT NULL,
    brand_id                 TEXT            NOT NULL,
    run_id                   TEXT            NULL,
    waitpoint_id             TEXT            NULL,
    proposal_id              TEXT            NULL,
    module_id                TEXT            NOT NULL,
    provider                 TEXT            NOT NULL,
    model                    TEXT            NOT NULL,
    prompt_version           TEXT            NOT NULL DEFAULT '2.11.0',
    locale                   TEXT            NOT NULL DEFAULT 'en-US',
    input_tokens             INTEGER         NOT NULL DEFAULT 0,
    output_tokens            INTEGER         NOT NULL DEFAULT 0,
    cost_usd                 NUMERIC(12, 6)  NOT NULL DEFAULT 0,
    latency_ms               INTEGER         NOT NULL DEFAULT 0,
    evidence_grades_json     JSONB           NOT NULL DEFAULT '[]'::jsonb,
    cited_empirical_ids_json JSONB           NOT NULL DEFAULT '[]'::jsonb,
    guardrail_verdict        TEXT            NOT NULL,
    human_override_status    TEXT            NOT NULL DEFAULT 'NONE',
    human_override_reason    TEXT            NOT NULL DEFAULT '',
    created_at               TIMESTAMPTZ     NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, store_id, trace_id),
    CONSTRAINT fk_ai_call_traces_tenant_store
        FOREIGN KEY (tenant_id, store_id)
        REFERENCES stores (tenant_id, store_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_ai_call_traces_trace_id_nonblank
        CHECK (btrim(trace_id) <> ''),
    CONSTRAINT chk_ai_call_traces_brand_id_nonblank
        CHECK (btrim(brand_id) <> ''),
    CONSTRAINT chk_ai_call_traces_provider_nonblank
        CHECK (btrim(provider) <> ''),
    CONSTRAINT chk_ai_call_traces_model_nonblank
        CHECK (btrim(model) <> ''),
    CONSTRAINT chk_ai_call_traces_prompt_version_nonblank
        CHECK (btrim(prompt_version) <> ''),
    CONSTRAINT chk_ai_call_traces_locale_nonblank
        CHECK (btrim(locale) <> ''),
    CONSTRAINT chk_ai_call_traces_run_id_nonblank
        CHECK (run_id IS NULL OR btrim(run_id) <> ''),
    CONSTRAINT chk_ai_call_traces_waitpoint_id_nonblank
        CHECK (waitpoint_id IS NULL OR btrim(waitpoint_id) <> ''),
    CONSTRAINT chk_ai_call_traces_proposal_id_nonblank
        CHECK (proposal_id IS NULL OR btrim(proposal_id) <> ''),
    CONSTRAINT chk_ai_call_traces_module_id_format
        CHECK (module_id ~ '^m(0[0-9]|10|9[0-2])$'),
    CONSTRAINT chk_ai_call_traces_usage_nonnegative
        CHECK (
            input_tokens >= 0
            AND output_tokens >= 0
            AND cost_usd >= 0
            AND latency_ms >= 0
        ),
    CONSTRAINT chk_ai_call_traces_json_arrays
        CHECK (
            jsonb_typeof(evidence_grades_json) = 'array'
            AND jsonb_typeof(cited_empirical_ids_json) = 'array'
        ),
    CONSTRAINT chk_ai_call_traces_guardrail_verdict
        CHECK (
            guardrail_verdict IN (
                'PASSED',
                'HOLD_MISSING_EVIDENCE',
                'BLOCKED_BUDGET_CAP',
                'BLOCKED_NATIVE_QUALITY',
                'DOWNGRADED_PURE_M'
            )
        ),
    CONSTRAINT chk_ai_call_traces_human_override_status
        CHECK (
            human_override_status IN (
                'NONE',
                'APPROVED',
                'RETURNED_FOR_REWRITE',
                'REJECTED'
            )
        )
);

CREATE INDEX IF NOT EXISTS idx_ai_call_traces_store_created
    ON ai_call_traces (tenant_id, store_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_ai_call_traces_proposal
    ON ai_call_traces (tenant_id, store_id, proposal_id)
    WHERE proposal_id IS NOT NULL;

DROP TRIGGER IF EXISTS trg_ai_call_traces_forbid_delete ON ai_call_traces;
CREATE TRIGGER trg_ai_call_traces_forbid_delete
    BEFORE DELETE ON ai_call_traces
    FOR EACH STATEMENT
    EXECUTE FUNCTION forbid_ai_call_traces_delete();

-- ---------------------------------------------------------------------------
-- 2. Table 11: empirical_knowledge_entries (closed-loop empirical KB store)
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS empirical_knowledge_entries (
    entry_id           TEXT            NOT NULL,
    tenant_id          TEXT            NOT NULL,
    store_id           TEXT            NOT NULL,
    brand_id           TEXT            NOT NULL,
    vertical_id        TEXT            NOT NULL DEFAULT 'general',
    module_id          TEXT            NOT NULL,
    entry_type         TEXT            NOT NULL,
    evidence_grade     TEXT            NOT NULL,
    source_proposal_id TEXT            NULL,
    source_mutation_id TEXT            NULL,
    source_trace_id    TEXT            NULL,
    ab_verdict         TEXT            NULL,
    lift_pct           NUMERIC(10, 4)  NULL,
    p_value            NUMERIC(12, 8)  NULL,
    title_zh           TEXT            NOT NULL,
    actionable_rule    TEXT            NOT NULL DEFAULT '',
    avoid_rule         TEXT            NOT NULL DEFAULT '',
    tags_json          JSONB           NOT NULL DEFAULT '[]'::jsonb,
    created_at         TIMESTAMPTZ     NOT NULL DEFAULT now(),
    PRIMARY KEY (tenant_id, store_id, entry_id),
    CONSTRAINT fk_empirical_kb_tenant_store
        FOREIGN KEY (tenant_id, store_id)
        REFERENCES stores (tenant_id, store_id)
        ON DELETE RESTRICT,
    CONSTRAINT chk_empirical_kb_entry_id_nonblank
        CHECK (btrim(entry_id) <> ''),
    CONSTRAINT chk_empirical_kb_brand_id_nonblank
        CHECK (btrim(brand_id) <> ''),
    CONSTRAINT chk_empirical_kb_vertical_id_nonblank
        CHECK (btrim(vertical_id) <> ''),
    CONSTRAINT chk_empirical_kb_title_zh_nonblank
        CHECK (btrim(title_zh) <> ''),
    CONSTRAINT chk_empirical_kb_rule_present
        CHECK (btrim(actionable_rule) <> '' OR btrim(avoid_rule) <> ''),
    CONSTRAINT chk_empirical_kb_module_id_format
        CHECK (module_id ~ '^m(0[0-9]|10|9[0-2])$'),
    CONSTRAINT chk_empirical_kb_entry_type
        CHECK (
            entry_type IN (
                'E_EMPIRICAL_SOP',
                'AVOID_PATTERN',
                'HUMAN_OVERRIDE_EVAL'
            )
        ),
    CONSTRAINT chk_empirical_kb_evidence_grade
        CHECK (evidence_grade IN ('E', 'R')),
    CONSTRAINT chk_empirical_kb_tags_array
        CHECK (jsonb_typeof(tags_json) = 'array'),
    CONSTRAINT chk_empirical_kb_p_value_range
        CHECK (p_value IS NULL OR (p_value >= 0 AND p_value <= 1))
);

CREATE INDEX IF NOT EXISTS idx_empirical_kb_brand_module
    ON empirical_knowledge_entries (tenant_id, store_id, brand_id, module_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_empirical_kb_entry_type
    ON empirical_knowledge_entries (tenant_id, store_id, entry_type, created_at DESC);

-- ---------------------------------------------------------------------------
-- 3. Row-Level Security (ENABLE + FORCE + fail-closed dual-key policy)
-- ---------------------------------------------------------------------------

ALTER TABLE ai_call_traces ENABLE ROW LEVEL SECURITY;
ALTER TABLE ai_call_traces FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_ai_call_traces_isolation ON ai_call_traces;
CREATE POLICY p_ai_call_traces_isolation ON ai_call_traces
    FOR ALL
    USING (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    )
    WITH CHECK (
        tenant_id = NULLIF(current_setting('app.tenant_id', true), '')
        AND store_id = NULLIF(current_setting('app.store_id', true), '')
    );

ALTER TABLE empirical_knowledge_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE empirical_knowledge_entries FORCE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS p_empirical_knowledge_entries_isolation ON empirical_knowledge_entries;
CREATE POLICY p_empirical_knowledge_entries_isolation ON empirical_knowledge_entries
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
