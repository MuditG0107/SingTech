from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.agents import get_model_name, has_api_key
from src.agents.action_planner import build_action_plan
from src.agents.bundle_architect import recommend_bundle
from src.agents.critic import review_output
from src.agents.entry_strategist import plan_entry_strategy
from src.agents.signal_analyst import analyze_signals
from src.db import DEFAULT_DB_PATH, list_companies, save_agent_run
from src.schemas import (
    ActionPlanOutput,
    BundleRecommendationOutput,
    CriticVerdict,
    DraftEmail,
    EntryStrategyOutput,
    ExecutionStep,
    LeadIntelligenceResult,
)
from src.tools import (
    calculate_priority_score,
    get_catalog_map,
    get_company_context,
    query_eligible_catalog,
)

PIPELINE_STAGES: list[tuple[str, str, str]] = [
    ("signal_analyst", "Signal Analyst", "LLM"),
    ("bundle_architect", "Bundle Architect", "LLM"),
    ("entry_strategist", "Entry Strategist", "LLM"),
    ("priority_scorer", "Priority Scorer", "Deterministic"),
    ("action_planner", "Action & Account Planner", "LLM"),
    ("guardrail_critic", "Guardrail Critic", "Deterministic + LLM"),
]


class SingTechAgent:
    def __init__(
        self,
        db_path: Path | None = None,
        dry_run: bool = False,
        model_name: str | None = None,
        delay_seconds: float = 2.0,
        max_critic_retries: int = 2,
    ) -> None:
        self.db_path = Path(db_path) if db_path is not None else DEFAULT_DB_PATH
        self.dry_run = dry_run or not has_api_key()
        self.model_name = "deterministic-offline" if self.dry_run else get_model_name(model_name)
        self.delay_seconds = max(0.0, float(delay_seconds))
        self.max_critic_retries = max(0, int(max_critic_retries))

    def _emit(
        self,
        on_step: Callable[[dict[str, Any]], None] | None,
        stage_map: dict[str, ExecutionStep],
        agent_id: str,
        agent_name: str,
        kind: str,
        status: str,
        latency_ms: int,
        summary: str,
    ) -> ExecutionStep:
        step = ExecutionStep(
            agent_id=agent_id,
            agent_name=agent_name,
            kind=kind,
            status=status,
            latency_ms=max(0, int(latency_ms)),
            summary=summary,
        )
        stage_map[agent_id] = step
        if on_step is not None:
            on_step(step.model_dump())
        return step

    def run_for_company(
        self,
        company_id: str,
        persist: bool = True,
        on_step: Callable[[dict[str, Any]], None] | None = None,
    ) -> LeadIntelligenceResult:
        overall_start = time.perf_counter()
        run_id = f"RUN-{uuid.uuid4().hex[:10].upper()}"
        run_mode = "dry_run" if self.dry_run else "live"
        stage_map: dict[str, ExecutionStep] = {
            aid: ExecutionStep(
                agent_id=aid,
                agent_name=aname,
                kind=kind,
                status="idle",
                latency_ms=0,
                summary="Waiting",
            )
            for aid, aname, kind in PIPELINE_STAGES
        }

        context = get_company_context(company_id, db_path=self.db_path)
        eligible_catalog = query_eligible_catalog(company_id, db_path=self.db_path)
        catalog_map = get_catalog_map(db_path=self.db_path)
        catalog_skus = set(catalog_map.keys())
        company = context["company"]

        self._emit(on_step, stage_map, "signal_analyst", "Signal Analyst", "LLM", "running", 0, "Analyzing verified public signals...")
        t0 = time.perf_counter()
        signal_analysis = analyze_signals(
            context=context,
            dry_run=self.dry_run,
            model_name=self.model_name if not self.dry_run else None,
        )
        sig_ms = int((time.perf_counter() - t0) * 1000)
        sig_summary = (
            f"{len(signal_analysis.extracted_signals)} verified signal(s) extracted"
            if signal_analysis.has_signals
            else "No verified signal found"
        )
        self._emit(on_step, stage_map, "signal_analyst", "Signal Analyst", "LLM", "completed", sig_ms, sig_summary)

        if not signal_analysis.has_signals:
            bundle = BundleRecommendationOutput(
                bundle_name="No Bundle Recommended",
                bundle_theme="Awaiting verified buying signal",
                recommended_skus=[],
                estimated_acv_sgd=0,
                fit_summary="No verified signal found",
            )
            self._emit(on_step, stage_map, "bundle_architect", "Bundle Architect", "LLM", "skipped", 0, "Skipped (zero verified signals)")

            entry_strategy = EntryStrategyOutput(
                target_role=company["exec_role"],
                target_name=company["exec_name"],
                entry_route="Cold",
                entry_rationale="Outreach deferred until a verified public signal is recorded.",
                suggest_local_partner=False,
                local_partner_note="Not applicable pending verified signal.",
                market_brief_highlights=[],
            )
            self._emit(on_step, stage_map, "entry_strategist", "Entry Strategist", "LLM", "skipped", 0, "Skipped (zero verified signals)")

            t0 = time.perf_counter()
            priority_score = calculate_priority_score(
                signals=[],
                company=company,
                bundle_skus=[],
                entry_route="Cold",
                holdings=context["holdings"],
                feedback_stats=context["feedback_stats"],
                catalog_map=catalog_map,
            )
            score_ms = int((time.perf_counter() - t0) * 1000)
            self._emit(
                on_step,
                stage_map,
                "priority_scorer",
                "Priority Scorer",
                "Deterministic",
                "completed",
                score_ms,
                f"Score: {priority_score.total_score}/100 ({priority_score.tier})",
            )

            action_plan = ActionPlanOutput(
                next_best_action_who=f"Account Research Desk ({company['city']} pod)",
                next_best_action_when="Re-check in 30 days",
                opening_angle="No verified signal found; hold outreach.",
                next_actions=[
                    "Suppress outreach until a verified public trigger appears.",
                    "Queue account for 30-day signal refresh.",
                ],
                draft_email=DraftEmail(
                    subject="Hold outreach pending verified signal",
                    salutation="Internal Research Note",
                    opening_hook="No verified signal found for this account in public records.",
                    value_points=[
                        "Outreach suppressed to prevent ungrounded claims.",
                        "No Singtel SKUs recommended pending signal verification.",
                    ],
                    call_to_action="Re-check after the next 30-day public signal cycle.",
                    sign_off="SingTech Automated Guardrail",
                ),
                cited_urls=[],
                farming_alerts=[],
                growth_roadmap=[],
                account_roadmap_milestones=[],
            )
            self._emit(on_step, stage_map, "action_planner", "Action & Account Planner", "LLM", "skipped", 0, "Outreach suppressed cleanly")

            self._emit(on_step, stage_map, "guardrail_critic", "Guardrail Critic", "Deterministic + LLM", "running", 0, "Validating zero-signal fallback...")
            ordered_trace = [stage_map[aid] for aid, _, _ in PIPELINE_STAGES]
            result = LeadIntelligenceResult(
                run_id=run_id,
                company_id=company["company_id"],
                company_name=company["name"],
                mode=company["mode"],
                city=company["city"],
                industry=company["industry"],
                corridor_fit=company["corridor_fit"],
                lat=float(company["lat"]),
                lon=float(company["lon"]),
                run_mode=run_mode,
                model_name=self.model_name,
                signal_analysis=signal_analysis,
                bundle=bundle,
                entry_strategy=entry_strategy,
                priority_score=priority_score,
                action_plan=action_plan,
                critic_verdict=CriticVerdict(passed=True, violations=[], repair_instructions=""),
                retries=0,
                total_latency_ms=int((time.perf_counter() - overall_start) * 1000),
                execution_trace=ordered_trace,
                created_at=datetime.now(timezone.utc).isoformat(),
            )
            t0 = time.perf_counter()
            verdict = review_output(
                lead_result=result,
                context=context,
                catalog_skus=catalog_skus,
                dry_run=True,
            )
            critic_ms = int((time.perf_counter() - t0) * 1000)
            self._emit(
                on_step,
                stage_map,
                "guardrail_critic",
                "Guardrail Critic",
                "Deterministic + LLM",
                "completed" if verdict.passed else "failed",
                critic_ms,
                "0 SKU/PII violations (fallback OK)" if verdict.passed else "; ".join(verdict.violations),
            )
            result.critic_verdict = verdict
            result.execution_trace = [stage_map[aid] for aid, _, _ in PIPELINE_STAGES]
            result.total_latency_ms = int((time.perf_counter() - overall_start) * 1000)
            if persist:
                self._persist(result)
            return result

        repair_instructions = ""
        retries_used = 0
        final_result: LeadIntelligenceResult | None = None

        for attempt in range(self.max_critic_retries + 1):
            b_status = "retrying" if attempt > 0 else "running"
            self._emit(on_step, stage_map, "bundle_architect", "Bundle Architect", "LLM", b_status, 0, f"Selecting eligible SKUs (attempt {attempt + 1})...")
            t0 = time.perf_counter()
            bundle = recommend_bundle(
                context=context,
                signal_analysis=signal_analysis,
                eligible_catalog=eligible_catalog,
                repair_instructions=repair_instructions,
                dry_run=self.dry_run,
                model_name=self.model_name if not self.dry_run else None,
            )
            b_ms = int((time.perf_counter() - t0) * 1000)
            sku_label = " + ".join(p.sku_id for p in bundle.recommended_skus) or "None"
            self._emit(on_step, stage_map, "bundle_architect", "Bundle Architect", "LLM", "completed", b_ms, sku_label)

            self._emit(on_step, stage_map, "entry_strategist", "Entry Strategist", "LLM", "running", 0, "Mapping buyer role & corridor route...")
            t0 = time.perf_counter()
            entry_strategy = plan_entry_strategy(
                context=context,
                signal_analysis=signal_analysis,
                bundle=bundle,
                dry_run=self.dry_run,
                model_name=self.model_name if not self.dry_run else None,
            )
            e_ms = int((time.perf_counter() - t0) * 1000)
            self._emit(
                on_step,
                stage_map,
                "entry_strategist",
                "Entry Strategist",
                "LLM",
                "completed",
                e_ms,
                f"{entry_strategy.target_role} · {entry_strategy.entry_route}",
            )

            self._emit(on_step, stage_map, "priority_scorer", "Priority Scorer", "Deterministic", "running", 0, "Computing 0-100 rubric score...")
            t0 = time.perf_counter()
            priority_score = calculate_priority_score(
                signals=context["signals"],
                company=company,
                bundle_skus=[p.sku_id for p in bundle.recommended_skus],
                entry_route=entry_strategy.entry_route,
                holdings=context["holdings"],
                feedback_stats=context["feedback_stats"],
                catalog_map=catalog_map,
            )
            s_ms = int((time.perf_counter() - t0) * 1000)
            self._emit(
                on_step,
                stage_map,
                "priority_scorer",
                "Priority Scorer",
                "Deterministic",
                "completed",
                s_ms,
                f"Score: {priority_score.total_score}/100 ({priority_score.tier})",
            )

            a_status = "retrying" if attempt > 0 else "running"
            self._emit(on_step, stage_map, "action_planner", "Action & Account Planner", "LLM", a_status, 0, "Drafting structured email & plan...")
            t0 = time.perf_counter()
            action_plan = build_action_plan(
                context=context,
                signal_analysis=signal_analysis,
                bundle=bundle,
                entry_strategy=entry_strategy,
                priority_score=priority_score,
                eligible_catalog=eligible_catalog,
                repair_instructions=repair_instructions,
                dry_run=self.dry_run,
                model_name=self.model_name if not self.dry_run else None,
            )
            a_ms = int((time.perf_counter() - t0) * 1000)
            self._emit(
                on_step,
                stage_map,
                "action_planner",
                "Action & Account Planner",
                "LLM",
                "completed",
                a_ms,
                f"{len(action_plan.next_actions)} actions · {len(action_plan.cited_urls)} source URL(s)",
            )

            self._emit(on_step, stage_map, "guardrail_critic", "Guardrail Critic", "Deterministic + LLM", "running", 0, "Auditing SKUs, URLs, PII & fit...")
            candidate = LeadIntelligenceResult(
                run_id=run_id,
                company_id=company["company_id"],
                company_name=company["name"],
                mode=company["mode"],
                city=company["city"],
                industry=company["industry"],
                corridor_fit=company["corridor_fit"],
                lat=float(company["lat"]),
                lon=float(company["lon"]),
                run_mode=run_mode,
                model_name=self.model_name,
                signal_analysis=signal_analysis,
                bundle=bundle,
                entry_strategy=entry_strategy,
                priority_score=priority_score,
                action_plan=action_plan,
                critic_verdict=CriticVerdict(passed=False, violations=[], repair_instructions=""),
                retries=attempt,
                total_latency_ms=int((time.perf_counter() - overall_start) * 1000),
                execution_trace=[stage_map[aid] for aid, _, _ in PIPELINE_STAGES],
                created_at=datetime.now(timezone.utc).isoformat(),
            )

            t0 = time.perf_counter()
            verdict = review_output(
                lead_result=candidate,
                context=context,
                catalog_skus=catalog_skus,
                dry_run=self.dry_run,
                model_name=self.model_name if not self.dry_run else None,
            )
            c_ms = int((time.perf_counter() - t0) * 1000)
            if verdict.passed:
                self._emit(
                    on_step,
                    stage_map,
                    "guardrail_critic",
                    "Guardrail Critic",
                    "Deterministic + LLM",
                    "completed",
                    c_ms,
                    "0 SKU/PII violations",
                )
            else:
                retry_note = f"{len(verdict.violations)} issue(s), retrying" if attempt < self.max_critic_retries else "; ".join(verdict.violations)
                c_status = "retrying" if attempt < self.max_critic_retries else "failed"
                self._emit(
                    on_step,
                    stage_map,
                    "guardrail_critic",
                    "Guardrail Critic",
                    "Deterministic + LLM",
                    c_status,
                    c_ms,
                    retry_note,
                )

            candidate.critic_verdict = verdict
            candidate.execution_trace = [stage_map[aid] for aid, _, _ in PIPELINE_STAGES]
            candidate.total_latency_ms = int((time.perf_counter() - overall_start) * 1000)
            final_result = candidate
            retries_used = attempt

            if verdict.passed:
                break
            repair_instructions = verdict.repair_instructions

        assert final_result is not None
        final_result.retries = retries_used
        final_result.total_latency_ms = int((time.perf_counter() - overall_start) * 1000)
        if persist:
            self._persist(final_result)
        return final_result

    def _persist(self, result: LeadIntelligenceResult) -> None:
        save_agent_run(
            company_id=result.company_id,
            mode=result.mode,
            run_mode=result.run_mode,
            model_name=result.model_name,
            total_score=result.priority_score.total_score,
            tier=result.priority_score.tier,
            bundle_acv_sgd=result.bundle.estimated_acv_sgd,
            has_signals=result.signal_analysis.has_signals,
            critic_passed=result.critic_verdict.passed,
            retries=result.retries,
            latency_ms=result.total_latency_ms,
            result_dict=result.model_dump(),
            trace_list=[step.model_dump() for step in result.execution_trace],
            run_id=result.run_id,
            db_path=self.db_path,
        )

    def run_all(self, persist: bool = True) -> list[LeadIntelligenceResult]:
        companies = list_companies(db_path=self.db_path)
        results: list[LeadIntelligenceResult] = []
        for idx, comp in enumerate(companies):
            results.append(self.run_for_company(comp["company_id"], persist=persist))
            if not self.dry_run and idx < len(companies) - 1 and self.delay_seconds > 0:
                time.sleep(self.delay_seconds)
        return results
