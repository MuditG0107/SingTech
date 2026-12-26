from __future__ import annotations

import argparse
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data.seed_db import seed_database
from src.db import (
    DEFAULT_DB_PATH,
    get_latest_agent_runs,
    list_companies,
    list_sales_feedback,
)
from src.orchestrator import SingTechAgent


def _print_result_line(res) -> None:
    skus = ",".join(p.sku_id for p in res.bundle.recommended_skus) or "NONE"
    critic = "PASS" if res.critic_verdict.passed else "FAIL"
    print(
        f"{res.company_id:<8} | {res.mode:<7} | {res.city:<9} | "
        f"{res.priority_score.total_score:>3}/100 ({res.priority_score.tier:<10}) | "
        f"SGD {res.bundle.estimated_acv_sgd:>9,} | critic={critic} | {skus}"
    )


def _print_stats(db_path: Path) -> None:
    companies = list_companies(db_path=db_path)
    runs = get_latest_agent_runs(db_path=db_path)
    feedback = list_sales_feedback(db_path=db_path)
    hunting_runs = [r for r in runs if r["mode"] == "hunting"]
    farming_runs = [r for r in runs if r["mode"] == "farming"]
    qualified = [r for r in runs if r["tier"] in {"Hot", "Warm"}]
    pipeline_sgd = sum(r["bundle_acv_sgd"] for r in qualified)
    passed = sum(1 for r in runs if r["critic_passed"])

    print(f"Database: {db_path}")
    print(f"Companies: {len(companies)} (latest agent runs: {len(runs)})")
    print(f"Hunting runs: {len(hunting_runs)} | Farming runs: {len(farming_runs)}")
    print(f"Qualified (Hot/Warm): {len(qualified)} | Estimated Pipeline: SGD {pipeline_sgd:,}")
    print(f"Guardrail Pass Rate: {passed}/{len(runs) if runs else 1}")
    print(f"Estimated Research Hours Saved: {len(runs) * 2.5:.1f} hrs (vs. 2.5 hrs/account manual)")
    print(f"Sales Feedback Records: {len(feedback)}")

    if runs:
        print("\nRanked Latest Runs:")
        for r in runs:
            res = r["result"]
            skus = ",".join(p["sku_id"] for p in res["bundle"]["recommended_skus"]) or "NONE"
            print(
                f"  {r['company_id']:<8} | {r['mode']:<7} | {res['city']:<9} | "
                f"{r['total_score']:>3}/100 ({r['tier']:<10}) | "
                f"SGD {r['bundle_acv_sgd']:>9,} | {skus}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="SingTech Enterprise B2B Sales Intelligence CLI")
    parser.add_argument("--seed", action="store_true", help="Seed SQLite database idempotently.")
    parser.add_argument("--reset", action="store_true", help="Reset and recreate database when used with --seed.")
    parser.add_argument("--run", dest="company_id", type=str, help="Run SingTechAgent for a single company_id.")
    parser.add_argument("--run-all", action="store_true", help="Run SingTechAgent across all companies.")
    parser.add_argument("--dry-run", action="store_true", help="Use deterministic offline mode without Gemini API calls.")
    parser.add_argument("--delay", type=float, default=2.0, help="Delay in seconds between live API company runs.")
    parser.add_argument("--model", type=str, default=None, help="Override GEMINI_MODEL.")
    parser.add_argument("--stats", action="store_true", help="Show pipeline and evaluation stats from SQLite.")
    parser.add_argument("--db-path", type=Path, default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    if not any([args.seed, args.company_id, args.run_all, args.stats]):
        parser.print_help()
        return

    if args.seed:
        counts = seed_database(db_path=args.db_path, reset=args.reset)
        print(f"Seeded {args.db_path}: {counts}")

    if args.company_id or args.run_all:
        agent = SingTechAgent(
            db_path=args.db_path,
            dry_run=args.dry_run,
            model_name=args.model,
            delay_seconds=args.delay,
        )
        print(f"Execution mode: {'dry_run' if agent.dry_run else 'live'} | Model: {agent.model_name}")
        if args.company_id:
            res = agent.run_for_company(args.company_id, persist=True)
            _print_result_line(res)
        if args.run_all:
            results = agent.run_all(persist=True)
            for res in sorted(results, key=lambda r: r.priority_score.total_score, reverse=True):
                _print_result_line(res)

    if args.stats:
        _print_stats(args.db_path)


if __name__ == "__main__":
    main()
