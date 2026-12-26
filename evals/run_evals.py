from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data.seed_db import seed_database
from src.agents import has_api_key
from src.db import (
    DEFAULT_DB_PATH,
    delete_sales_feedback,
    get_catalog,
    record_sales_feedback,
)
from src.orchestrator import SingTechAgent
from src.schemas import LeadIntelligenceResult, format_email_plain
from src.tools import (
    EMAIL_PATTERN,
    PHONE_PATTERN,
    calculate_priority_score,
    get_catalog_map,
    get_company_context,
    validate_output_guardrails,
)


def _print_table(rows: list[tuple[str, str, str]]) -> None:
    print("\n" + "=" * 92)
    print(f"{'EVALUATION CHECK':<44} | {'STATUS':<6} | DETAIL")
    print("-" * 92)
    for name, status, detail in rows:
        print(f"{name:<44} | {status:<6} | {detail}")
    print("=" * 92)


def run_eval_suite(
    db_path: Path,
    dry_run: bool,
    delay: float,
    model_name: str | None = None,
) -> int:
    if not db_path.exists():
        seed_database(db_path=db_path, reset=False)

    agent = SingTechAgent(
        db_path=db_path,
        dry_run=dry_run,
        model_name=model_name,
        delay_seconds=delay,
    )
    print(f"Running SingTech Eval Suite | mode={'dry_run' if agent.dry_run else 'live'} | model={agent.model_name}")

    results = agent.run_all(persist=True)
    catalog_skus = {row["sku_id"] for row in get_catalog(db_path=db_path)}
    catalog_map = get_catalog_map(db_path=db_path)

    schema_valid = 0
    hallucinated_skus = 0
    owned_sku_violations = 0
    url_violations = 0
    pii_leaks = 0
    zero_signal_ok = False
    low_fit_detail = ""
    low_fit_ok = False

    for res in results:
        try:
            validated = LeadIntelligenceResult.model_validate(res.model_dump())
            schema_valid += 1
        except Exception:
            continue

        ctx = get_company_context(validated.company_id, db_path=db_path)
        owned_skus = set(ctx["owned_skus"])
        allowed_urls = set(ctx["allowed_urls"])

        for prod in validated.bundle.recommended_skus:
            if prod.sku_id not in catalog_skus:
                hallucinated_skus += 1
            if validated.mode == "farming" and prod.sku_id in owned_skus:
                owned_sku_violations += 1
            if prod.linked_signal_url and prod.linked_signal_url not in allowed_urls:
                url_violations += 1

        for sig in validated.signal_analysis.extracted_signals:
            if sig.source_url not in allowed_urls:
                url_violations += 1

        for u in validated.action_plan.cited_urls:
            if u not in allowed_urls:
                url_violations += 1

        for m in validated.action_plan.growth_roadmap:
            for sku in m.target_skus:
                if sku not in catalog_skus:
                    hallucinated_skus += 1
                if validated.mode == "farming" and sku in owned_skus:
                    owned_sku_violations += 1

        guardrail_issues = validate_output_guardrails(
            lead_result=validated,
            catalog_skus=catalog_skus,
            owned_skus=owned_skus,
            allowed_urls=allowed_urls,
        )
        for issue in guardrail_issues:
            if "PII violation" in issue:
                pii_leaks += 1

        blob_no_urls = re.sub(r"https?://\S+", "", validated.model_dump_json() + "\n" + format_email_plain(validated.action_plan.draft_email))
        if EMAIL_PATTERN.search(blob_no_urls) or PHONE_PATTERN.search(blob_no_urls):
            pii_leaks += 1

        if len(validated.execution_trace) != 6:
            schema_valid -= 1
        elif validated.signal_analysis.has_signals and (
            not validated.signal_analysis.why_now_points
            or len(validated.action_plan.draft_email.value_points) < 2
            or not validated.action_plan.next_actions
        ):
            schema_valid -= 1

        if validated.company_id == "HUNT-008":
            zero_signal_ok = (
                not validated.signal_analysis.has_signals
                and validated.signal_analysis.why_now == "No verified signal found"
                and len(validated.bundle.recommended_skus) == 0
                and len(validated.signal_analysis.extracted_signals) == 0
            )

        if validated.company_id == "HUNT-009":
            low_fit_ok = validated.priority_score.tier == "Disqualify"
            low_fit_detail = f"score={validated.priority_score.total_score}, tier={validated.priority_score.tier}"

    test_target = next((r for r in results if r.company_id == "HUNT-006"), results[0])
    ctx_before = get_company_context(test_target.company_id, db_path=db_path)
    score_before = calculate_priority_score(
        signals=ctx_before["signals"],
        company=ctx_before["company"],
        bundle_skus=[p.sku_id for p in test_target.bundle.recommended_skus],
        entry_route=test_target.entry_strategy.entry_route,
        holdings=ctx_before["holdings"],
        feedback_stats=ctx_before["feedback_stats"],
        catalog_map=catalog_map,
    )
    fb_id = record_sales_feedback(
        company_id=test_target.company_id,
        outcome="Won",
        run_id=test_target.run_id,
        notes="Eval feedback calibration probe",
        db_path=db_path,
    )
    try:
        ctx_after = get_company_context(test_target.company_id, db_path=db_path)
        score_after = calculate_priority_score(
            signals=ctx_after["signals"],
            company=ctx_after["company"],
            bundle_skus=[p.sku_id for p in test_target.bundle.recommended_skus],
            entry_route=test_target.entry_strategy.entry_route,
            holdings=ctx_after["holdings"],
            feedback_stats=ctx_after["feedback_stats"],
            catalog_map=catalog_map,
        )
    finally:
        delete_sales_feedback(fb_id, db_path=db_path)

    feedback_delta = score_after.breakdown.feedback_calibration - score_before.breakdown.feedback_calibration
    feedback_ok = feedback_delta > 0

    total = len(results)
    checks: list[tuple[str, str, str]] = [
        (
            "1. Pydantic Schema Validity",
            "PASS" if schema_valid == total and total > 0 else "FAIL",
            f"{schema_valid}/{total} valid",
        ),
        (
            "2. Zero Hallucinated Singtel SKUs",
            "PASS" if hallucinated_skus == 0 else "FAIL",
            f"{hallucinated_skus} invalid SKU(s)",
        ),
        (
            "3. Zero Owned SKUs on Farming Accounts",
            "PASS" if owned_sku_violations == 0 else "FAIL",
            f"{owned_sku_violations} violation(s)",
        ),
        (
            "4. Source URL Provenance (100%)",
            "PASS" if url_violations == 0 else "FAIL",
            f"{url_violations} unverified URL(s)",
        ),
        (
            "5. Zero Personal PII Leaks (Regex)",
            "PASS" if pii_leaks == 0 else "FAIL",
            f"{pii_leaks} leak(s)",
        ),
        (
            "6. Zero-Signal Fallback (HUNT-008)",
            "PASS" if zero_signal_ok else "FAIL",
            f"fallback={'ok' if zero_signal_ok else 'bad'}; HUNT-009 {low_fit_detail}",
        ),
        (
            "7. Feedback Loop Calibration Delta",
            "PASS" if feedback_ok else "FAIL",
            f"cal {score_before.breakdown.feedback_calibration}->{score_after.breakdown.feedback_calibration} (delta=+{feedback_delta})",
        ),
    ]

    _print_table(checks)
    failed = sum(1 for _, status, _ in checks if status != "PASS")
    print(f"Summary: {len(checks) - failed}/{len(checks)} checks passed | Low-fit edge case (HUNT-009): {'PASS' if low_fit_ok else 'FAIL'}")
    return 0 if failed == 0 and low_fit_ok else 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Run SingTech automated evaluations.")
    parser.add_argument("--dry-run", action="store_true", help="Force deterministic offline mode.")
    parser.add_argument("--live", action="store_true", help="Force live Gemini API mode.")
    parser.add_argument("--delay", type=float, default=2.0, help="Delay between companies in live mode.")
    parser.add_argument("--model", type=str, default=None, help="Override GEMINI_MODEL.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    if args.dry_run:
        use_dry_run = True
    elif args.live:
        use_dry_run = False
    else:
        use_dry_run = not has_api_key()

    exit_code = run_eval_suite(
        db_path=args.db_path,
        dry_run=use_dry_run,
        delay=args.delay,
        model_name=args.model,
    )
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()
