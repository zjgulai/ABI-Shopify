"""Wave 3 tests: offline Lark waitpoint card, HMAC anti-replay auth, and race buffer."""

from __future__ import annotations

import copy
import json
import re
import sys
import threading
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
for _extra in (REPO_ROOT, REPO_ROOT / "packages/connectors", REPO_ROOT / "packages/control-plane"):
    if str(_extra) not in sys.path:
        sys.path.insert(0, str(_extra))

from connectors import (
    CallbackHandleResult,
    CredentialEnvelope,
    CursorPage,
    CursorPageInfo,
    EnvelopeDecryptor,
    FailClosedEnvelopeDecryptor,
    LarkCallbackAuthError,
    ShopifyAdminClient,
    ShopifyAdminGraphQLTransport,
    WaitpointRaceBuffer,
    build_waitpoint_approval_card,
    compute_lark_callback_signature,
    drain_waitpoint_race_buffer,
    handle_waitpoint_callback,
    iterate_cursor_pages,
)
from control_plane.context import RequestTenantStoreContext
from control_plane.repository import InMemoryControlPlaneRepository
from control_plane.seed_data import (
    MOMCOZY_STORE_ID,
    MOMCOZY_TENANT_ID,
    build_momcozy_proposals,
)

TEST_SIGNING_SECRET = "unit-test-lark-signing-placeholder-001"
TEST_NOW_EPOCH = 1_767_109_200.0
TEST_EU_STORE_ID = "str_momcozy_eu"

FORBIDDEN_INTERNAL_TOKENS = (
    "ledger_mutations",
    "policy_field_exceptions",
    "waitpoints",
    "dry_run_diff_json",
    "gate_results_json",
    "src/",
    "packages/",
    ".py",
    ".ts",
    ".sql",
)
RAW_JSON_BLOB_RE = re.compile(r"\{[^{}]*\}")


def _collect_visible_card_strings(card: dict[str, Any]) -> list[str]:
    """Collect user-visible text strings while skipping structured button action values."""
    collected: list[str] = []

    def _walk(node: Any) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "value":
                    continue
                if key == "content" and isinstance(value, str):
                    collected.append(value)
                else:
                    _walk(value)
        elif isinstance(node, list):
            for item in node:
                _walk(item)

    _walk(card.get("header", {}))
    _walk(card.get("elements", []))
    return collected


def _make_proposal(
    *,
    tenant_id: str = MOMCOZY_TENANT_ID,
    store_id: str = MOMCOZY_STORE_ID,
    proposal_id: str = "PROP-2026-W3-001",
) -> dict[str, Any]:
    proposal = copy.deepcopy(build_momcozy_proposals()[0])
    proposal["tenant_id"] = tenant_id
    proposal["store_id"] = store_id
    proposal["proposal_id"] = proposal_id
    proposal["status"] = "WAITING_APPROVAL"
    return proposal


def _canonical_json(payload: dict[str, Any]) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sign(payload: dict[str, Any], ts: str, secret: str = TEST_SIGNING_SECRET) -> str:
    return compute_lark_callback_signature(ts, _canonical_json(payload), secret)


class Wave3LarkWaitpointTest(unittest.TestCase):
    def test_connectors_exports_preserve_wave1_symbols(self) -> None:
        for sym in (
            CredentialEnvelope,
            CursorPage,
            CursorPageInfo,
            EnvelopeDecryptor,
            FailClosedEnvelopeDecryptor,
            ShopifyAdminClient,
            ShopifyAdminGraphQLTransport,
            iterate_cursor_pages,
        ):
            self.assertIsNotNone(sym)

    def test_approval_card_plain_language_and_structure(self) -> None:
        proposal = _make_proposal()
        # Inject noisy internal strings to verify sanitization strips them from visible copy.
        noisy_text = (
            "赠品文案更新 src/internal/draft_worker.py packages/control-plane/repository.py "
            "ledger_mutations policy_field_exceptions waitpoints dry_run_diff_json "
            'gate_results_json schema.sql view.ts {"raw": 1}'
        )
        proposal["title"] = noisy_text
        proposal["plain_title"] = noisy_text
        proposal["dry_run_diff_json"] = {
            "inventory_policy": {"before": "CONTINUE", "after": "DENY"},
            "medical_claim_flag": {"before": True, "after": False},
            "note_text": {"before": "旧说明", "after": '新说明 {"debug": true}'},
        }
        card = build_waitpoint_approval_card(proposal)

        self.assertIn("config", card)
        self.assertIn("header", card)
        self.assertIn("elements", card)
        self.assertEqual(card["header"]["template"], "green")

        visible = _collect_visible_card_strings(card)
        self.assertTrue(visible)
        joined = "\n".join(visible)
        self.assertNotRegex(joined, RAW_JSON_BLOB_RE)
        self.assertNotIn("{", joined)
        self.assertNotIn("}", joined)
        for token in FORBIDDEN_INTERNAL_TOKENS:
            self.assertNotIn(token, joined, f"Forbidden token leaked into card: {token}")

        # Verify before/after comparison, enriched plain-Chinese impact, countdown, and 3 real green lights.
        self.assertIn("变更前后对比", joined)
        self.assertIn("变更前", joined)
        self.assertIn("变更后", joined)
        self.assertIn("预估每月守住 $1,420", joined)
        self.assertIn("剩余 18 小时 24 分钟", joined)
        green_lights = [text for text in visible if text.startswith("🟢 ")]
        self.assertEqual(
            green_lights,
            [
                "🟢 违禁词与母婴规范通过",
                "🟢 模拟下单结账实测通过",
                "🟢 依据：真实差评与实测数据",
            ],
        )
        self.assertNotIn("🟢 检查通过", visible)

        # Verify non-passed dict light renders yellow instead of false green.
        mixed_proposal = _make_proposal()
        mixed_proposal["plain_check_lights"] = [
            {"label": "违禁词与母婴规范通过", "passed": True, "detail": "ok"},
            {"label": "待补充核验 src/internal/draft_worker.py", "passed": False, "detail": "missing"},
            {"label": "依据：真实差评与实测数据", "passed": True, "detail": "ok"},
        ]
        mixed_visible = _collect_visible_card_strings(build_waitpoint_approval_card(mixed_proposal))
        self.assertIn("🟡 待补充核验", "\n".join(mixed_visible))
        self.assertNotIn("src/", "\n".join(mixed_visible))

        # Verify 3 interactive action buttons with exact labels and callback action values.
        action_blocks = [el for el in card["elements"] if el.get("tag") == "action"]
        self.assertEqual(len(action_blocks), 1)
        buttons = action_blocks[0]["actions"]
        self.assertEqual(len(buttons), 3)
        pairs = [(btn["text"]["content"], btn["value"]["action"]) for btn in buttons]
        self.assertEqual(
            pairs,
            [
                ("确认上线", "APPROVE"),
                ("打回重写", "RETURN_FOR_REWRITE"),
                ("拒绝", "REJECT"),
            ],
        )
        for btn in buttons:
            self.assertEqual(btn["value"]["proposal_id"], proposal["proposal_id"])
            self.assertEqual(btn["value"]["tenant_id"], MOMCOZY_TENANT_ID)
            self.assertEqual(btn["value"]["store_id"], MOMCOZY_STORE_ID)

    def test_hmac_signature_mismatch_expired_timestamp_and_blank_secret_rejected(self) -> None:
        repo = InMemoryControlPlaneRepository(seed_momcozy=True)
        buf = WaitpointRaceBuffer()
        ts = str(int(TEST_NOW_EPOCH))
        payload = {
            "callback_id": "cb-auth-001",
            "proposal_id": "PROP-2026-0842",
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "action": "APPROVE",
            "actor_id": "ops_reviewer",
        }
        valid_sig = _sign(payload, ts)

        # 1. Signature mismatch
        with self.assertRaises(LarkCallbackAuthError):
            handle_waitpoint_callback(
                payload,
                "0" * 64,
                TEST_SIGNING_SECRET,
                repo,
                timestamp=ts,
                now_epoch=TEST_NOW_EPOCH,
                race_buffer=buf,
            )

        # 2. Expired timestamp outside anti-replay window
        stale_ts = str(int(TEST_NOW_EPOCH) - 301)
        stale_sig = _sign(payload, stale_ts)
        with self.assertRaises(LarkCallbackAuthError):
            handle_waitpoint_callback(
                payload,
                stale_sig,
                TEST_SIGNING_SECRET,
                repo,
                timestamp=stale_ts,
                now_epoch=TEST_NOW_EPOCH,
                max_skew_seconds=300,
                race_buffer=buf,
            )

        # 3. Blank secret (both helper and handler)
        with self.assertRaises(LarkCallbackAuthError):
            compute_lark_callback_signature(ts, _canonical_json(payload), "   ")
        with self.assertRaises(LarkCallbackAuthError):
            handle_waitpoint_callback(
                payload,
                valid_sig,
                "",
                repo,
                timestamp=ts,
                now_epoch=TEST_NOW_EPOCH,
                race_buffer=buf,
            )

        # Confirm zero ledger writes occurred on any rejected callback.
        ctx = RequestTenantStoreContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID)
        self.assertEqual(repo.list_ledger(ctx), [])

    def test_race_condition_buffer_drain_and_idempotent_replay(self) -> None:
        repo = InMemoryControlPlaneRepository(seed_momcozy=True)
        buf = WaitpointRaceBuffer()
        proposal_id = "PROP-2026-RACE-001"
        callback_id = "cb-race-001"
        ts = str(int(TEST_NOW_EPOCH))
        ctx = RequestTenantStoreContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID)

        payload = {
            "callback_id": callback_id,
            "proposal_id": proposal_id,
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "action": "APPROVE",
            "actor_id": "ops_reviewer",
            "comment": "飞书卡片确认上线",
        }
        sig = _sign(payload, ts)

        # Step 1: Callback arrives BEFORE proposal exists -> BUFFERED_RACE, 0 writes, len 1.
        buffered = handle_waitpoint_callback(
            payload,
            sig,
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertIsInstance(buffered, CallbackHandleResult)
        self.assertEqual(buffered.status, "BUFFERED_RACE")
        self.assertEqual(buffered.buffered_count, 1)
        self.assertEqual(repo.list_ledger(ctx, proposal_id=proposal_id), [])

        # Duplicate callback while still waiting does not duplicate buffer entry.
        buffered_dup = handle_waitpoint_callback(
            payload,
            sig,
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertEqual(buffered_dup.status, "BUFFERED_RACE")
        self.assertEqual(buffered_dup.buffered_count, 1)

        # Round-trip PG16 callback_race_buffer_json representation cleanly.
        serialized = buf.to_json_list(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, proposal_id)
        self.assertEqual(len(serialized), 1)
        self.assertEqual(serialized[0]["callback_id"], callback_id)
        hydrated = WaitpointRaceBuffer.from_json_list(
            MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, proposal_id, serialized
        )
        self.assertEqual(hydrated.get_buffered_count(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, proposal_id), 1)

        # Step 2: Proposal is persisted, drain replays exactly once -> 1 READBACK_PASSED row.
        repo.add_proposal(_make_proposal(proposal_id=proposal_id))
        drained = drain_waitpoint_race_buffer(
            MOMCOZY_TENANT_ID,
            MOMCOZY_STORE_ID,
            proposal_id,
            repo,
            race_buffer=buf,
        )
        self.assertEqual(len(drained), 1)
        self.assertEqual(drained[0].status, "PROCESSED")
        self.assertEqual(buf.get_buffered_count(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, proposal_id), 0)
        passed_rows = repo.list_ledger(ctx, proposal_id=proposal_id, verify_status="READBACK_PASSED")
        self.assertEqual(len(passed_rows), 1)
        self.assertEqual(passed_rows[0]["idempotency_key"], f"lark-wp:{callback_id}")

        # Step 3: Draining again returns empty; re-hydrating stale buffer or replaying same callback_id yields IDEMPOTENT_REPLAY.
        self.assertEqual(
            drain_waitpoint_race_buffer(
                MOMCOZY_TENANT_ID,
                MOMCOZY_STORE_ID,
                proposal_id,
                repo,
                race_buffer=buf,
            ),
            [],
        )
        buf.load_json_list(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, proposal_id, serialized)
        redrained = drain_waitpoint_race_buffer(
            MOMCOZY_TENANT_ID,
            MOMCOZY_STORE_ID,
            proposal_id,
            repo,
            race_buffer=buf,
        )
        self.assertEqual(len(redrained), 1)
        self.assertEqual(redrained[0].status, "IDEMPOTENT_REPLAY")

        replay = handle_waitpoint_callback(
            payload,
            sig,
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertEqual(replay.status, "IDEMPOTENT_REPLAY")
        passed_rows_after = repo.list_ledger(
            ctx, proposal_id=proposal_id, verify_status="READBACK_PASSED"
        )
        self.assertEqual(len(passed_rows_after), 1)

    def test_return_for_rewrite_and_reject_actions(self) -> None:
        repo = InMemoryControlPlaneRepository(seed_momcozy=True)
        buf = WaitpointRaceBuffer()
        ts = str(int(TEST_NOW_EPOCH))
        ctx = RequestTenantStoreContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID)

        # RETURN_FOR_REWRITE with comment succeeds.
        rewrite_payload = {
            "callback_id": "cb-rewrite-001",
            "proposal_id": "PROP-2026-0842",
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "action": "RETURN_FOR_REWRITE",
            "actor_id": "ops_lead",
            "comment": "请补充赠品适用订单金额门槛说明",
        }
        rewrite_res = handle_waitpoint_callback(
            rewrite_payload,
            _sign(rewrite_payload, ts),
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertEqual(rewrite_res.status, "PROCESSED")
        self.assertEqual(repo.get_proposal(ctx, "PROP-2026-0842")["status"], "RETURNED_FOR_REWRITE")

        # Replaying RETURN_FOR_REWRITE is idempotent.
        rewrite_replay = handle_waitpoint_callback(
            rewrite_payload,
            _sign(rewrite_payload, ts),
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertEqual(rewrite_replay.status, "IDEMPOTENT_REPLAY")

        # RETURN_FOR_REWRITE without comment fails contract validation cleanly.
        bad_rewrite = {
            "callback_id": "cb-rewrite-empty",
            "proposal_id": "PROP-2026-0843",
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "action": "RETURN_FOR_REWRITE",
            "actor_id": "ops_lead",
            "comment": "   ",
        }
        bad_res = handle_waitpoint_callback(
            bad_rewrite,
            _sign(bad_rewrite, ts),
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertEqual(bad_res.status, "REJECTED_CONTRACT")
        self.assertEqual(repo.get_proposal(ctx, "PROP-2026-0843")["status"], "WAITING_APPROVAL")

        # REJECT succeeds.
        reject_payload = {
            "callback_id": "cb-reject-001",
            "proposal_id": "PROP-2026-0843",
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "action": "REJECT",
            "actor_id": "ops_lead",
            "comment": "本期大促冻结修改",
        }
        reject_res = handle_waitpoint_callback(
            reject_payload,
            _sign(reject_payload, ts),
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertEqual(reject_res.status, "PROCESSED")
        self.assertEqual(repo.get_proposal(ctx, "PROP-2026-0843")["status"], "REJECTED")
        self.assertEqual(repo.list_ledger(ctx), [])

    def test_cross_store_isolation_of_race_buffers(self) -> None:
        repo = InMemoryControlPlaneRepository(seed_momcozy=True)
        buf = WaitpointRaceBuffer()
        ts = str(int(TEST_NOW_EPOCH))
        shared_proposal_id = "PROP-2026-SHARED-ID"

        us_payload = {
            "callback_id": "cb-store-shared-001",
            "proposal_id": shared_proposal_id,
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": MOMCOZY_STORE_ID,
            "action": "APPROVE",
            "actor_id": "ops_us",
        }
        eu_payload = {
            "callback_id": "cb-store-shared-001",
            "proposal_id": shared_proposal_id,
            "tenant_id": MOMCOZY_TENANT_ID,
            "store_id": TEST_EU_STORE_ID,
            "action": "APPROVE",
            "actor_id": "ops_eu",
        }

        us_buf_res = handle_waitpoint_callback(
            us_payload,
            _sign(us_payload, ts),
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        eu_buf_res = handle_waitpoint_callback(
            eu_payload,
            _sign(eu_payload, ts),
            TEST_SIGNING_SECRET,
            repo,
            timestamp=ts,
            now_epoch=TEST_NOW_EPOCH,
            race_buffer=buf,
        )
        self.assertEqual(us_buf_res.status, "BUFFERED_RACE")
        self.assertEqual(eu_buf_res.status, "BUFFERED_RACE")
        self.assertEqual(
            buf.get_buffered_count(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, shared_proposal_id), 1
        )
        self.assertEqual(
            buf.get_buffered_count(MOMCOZY_TENANT_ID, TEST_EU_STORE_ID, shared_proposal_id), 1
        )

        # Create ONLY the US proposal and drain US; EU buffer must remain untouched.
        repo.add_proposal(_make_proposal(store_id=MOMCOZY_STORE_ID, proposal_id=shared_proposal_id))
        us_drained = drain_waitpoint_race_buffer(
            MOMCOZY_TENANT_ID,
            MOMCOZY_STORE_ID,
            shared_proposal_id,
            repo,
            race_buffer=buf,
        )
        self.assertEqual([r.status for r in us_drained], ["PROCESSED"])
        self.assertEqual(
            buf.get_buffered_count(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, shared_proposal_id), 0
        )
        self.assertEqual(
            buf.get_buffered_count(MOMCOZY_TENANT_ID, TEST_EU_STORE_ID, shared_proposal_id), 1
        )

        # EU store cannot drain into US store; attempting to drain EU re-buffers safely.
        eu_attempt = drain_waitpoint_race_buffer(
            MOMCOZY_TENANT_ID,
            TEST_EU_STORE_ID,
            shared_proposal_id,
            repo,
            race_buffer=buf,
        )
        self.assertEqual([r.status for r in eu_attempt], ["BUFFERED_RACE"])
        self.assertEqual(
            buf.get_buffered_count(MOMCOZY_TENANT_ID, TEST_EU_STORE_ID, shared_proposal_id), 1
        )

        us_ctx = RequestTenantStoreContext(tenant_id=MOMCOZY_TENANT_ID, store_id=MOMCOZY_STORE_ID)
        eu_ctx = RequestTenantStoreContext(tenant_id=MOMCOZY_TENANT_ID, store_id=TEST_EU_STORE_ID)
        self.assertEqual(
            len(repo.list_ledger(us_ctx, proposal_id=shared_proposal_id, verify_status="READBACK_PASSED")),
            1,
        )
        self.assertEqual(repo.list_ledger(eu_ctx, proposal_id=shared_proposal_id), [])

        # Reject mismatched store_id entry hydrated directly into a store bucket.
        bad_buf = WaitpointRaceBuffer.from_json_list(
            MOMCOZY_TENANT_ID, TEST_EU_STORE_ID, shared_proposal_id, [us_payload]
        )
        bad_drained = drain_waitpoint_race_buffer(
            MOMCOZY_TENANT_ID,
            TEST_EU_STORE_ID,
            shared_proposal_id,
            repo,
            race_buffer=bad_buf,
        )
        self.assertEqual([r.status for r in bad_drained], ["REJECTED_CONTRACT"])

    def test_race_buffer_thread_safety_and_raw_payload_verification(self) -> None:
        buf = WaitpointRaceBuffer()
        repo = InMemoryControlPlaneRepository(seed_momcozy=True)
        proposal_id = "PROP-2026-CONC-001"
        ts = str(int(TEST_NOW_EPOCH))
        errors: list[Exception] = []
        statuses: list[str] = []
        status_lock = threading.Lock()

        def _worker() -> None:
            try:
                raw = json.dumps(
                    {
                        "callback_id": "cb-conc-001",
                        "proposal_id": proposal_id,
                        "tenant_id": MOMCOZY_TENANT_ID,
                        "store_id": MOMCOZY_STORE_ID,
                        "action": "APPROVE",
                        "race_simulate": True,
                    },
                    ensure_ascii=False,
                )
                sig = compute_lark_callback_signature(ts, raw, TEST_SIGNING_SECRET)
                res = handle_waitpoint_callback(
                    raw,
                    sig,
                    TEST_SIGNING_SECRET,
                    repo,
                    timestamp=ts,
                    now_epoch=TEST_NOW_EPOCH,
                    race_buffer=buf,
                )
                with status_lock:
                    statuses.append(res.status)
            except Exception as exc:  # pragma: no cover - captured for assertion
                errors.append(exc)

        threads = [threading.Thread(target=_worker) for _ in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(errors, [])
        self.assertEqual(statuses, ["BUFFERED_RACE"] * 8)
        self.assertEqual(
            buf.get_buffered_count(MOMCOZY_TENANT_ID, MOMCOZY_STORE_ID, proposal_id), 1
        )


if __name__ == "__main__":
    unittest.main()
