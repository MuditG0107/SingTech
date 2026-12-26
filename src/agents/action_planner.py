from __future__ import annotations

import json
from typing import Any

from src.agents import generate_structured
from src.schemas import (
    ActionPlanOutput,
    BundleRecommendationOutput,
    DraftEmail,
    EntryStrategyOutput,
    PriorityScore,
    RoadmapMilestone,
    SignalAnalysisOutput,
)

SYSTEM_INSTRUCTION = (
    "You are ActionPlanner for SingTech, Singtel's enterprise B2B sales copilot. "
    "Output a concise structured next_actions checklist (3 items), cited_urls, and a structured draft_email "
    "with: subject (<= 12 words, signal-specific), salutation, opening_hook (1-2 short sentences citing a verified signal), "
    "value_points (2-3 crisp bullets tying the recommended Singtel bundle to their business goal), "
    "call_to_action (1 short sentence), and sign_off. "
    "Reference ONLY exact source_url strings from extracted_signals inside cited_urls. "
    "Never include personal emails, personal phone numbers, price discounts, rebates, or consumer mobile plans. "
    "For farming accounts with signals, include specific farming_alerts, a 3-milestone growth_roadmap using ONLY sku_id values "
    "from recommended_skus or eligible_skus, and matching concise account_roadmap_milestones bullets."
)


def _format_milestones(roadmap: list[RoadmapMilestone]) -> list[str]:
    lines: list[str] = []
    for m in roadmap:
        skus = ", ".join(m.target_skus)
        sku_part = f" [{skus}]" if skus else ""
        lines.append(f"{m.horizon}{sku_part}: {m.objective} (KPI: {m.success_metric})")
    return lines


def _trim_subject(subject: str, max_words: int = 12) -> str:
    words = subject.strip().split()
    return " ".join(words[:max_words]) if len(words) > max_words else subject.strip()


def _deterministic_action_plan(
    context: dict[str, Any],
    signal_analysis: SignalAnalysisOutput,
    bundle: BundleRecommendationOutput,
    entry_strategy: EntryStrategyOutput,
    priority_score: PriorityScore,
    eligible_catalog: list[dict[str, Any]],
) -> ActionPlanOutput:
    company = context["company"]
    holdings = context["holdings"]

    if not signal_analysis.has_signals:
        return ActionPlanOutput(
            next_best_action_who=f"Account Research Desk ({company['city']} pod)",
            next_best_action_when="Re-check in 30 days",
            opening_angle="No verified signal found; hold outreach until a public trigger emerges.",
            next_actions=[
                "Suppress cold outreach to avoid ungrounded messaging.",
                "Monitor public press filings and hiring feeds over the next 30 days.",
                "Re-run SingTech once a verified corridor or expansion signal appears.",
            ],
            draft_email=DraftEmail(
                subject="Hold outreach pending verified signal",
                salutation="Internal Research Note",
                opening_hook="No verified signal found for this account in public records.",
                value_points=[
                    "Outreach is paused to protect Singtel brand credibility.",
                    "Zero SKUs are pitched until verified business triggers exist.",
                ],
                call_to_action="Re-evaluate this account after the next 30-day signal refresh.",
                sign_off="SingTech Automated Guardrail",
            ),
            cited_urls=[],
            farming_alerts=[],
            growth_roadmap=[],
            account_roadmap_milestones=[],
        )

    cited_urls = list(
        dict.fromkeys(s.source_url for s in signal_analysis.extracted_signals if s.source_url)
    )
    top_sig = signal_analysis.extracted_signals[0]
    sku_ids = [p.sku_id for p in bundle.recommended_skus]

    if priority_score.tier == "Hot":
        when_label = "Within 48 hours"
    elif priority_score.tier == "Warm":
        when_label = "Within 5 business days"
    elif priority_score.tier == "Nurture":
        when_label = "Within 14 business days"
    else:
        when_label = "Defer — monitor quarterly"

    angle = (
        f"Open via {entry_strategy.entry_route} to {entry_strategy.target_role} "
        f"referencing '{top_sig.headline}' and positioning {bundle.bundle_name}."
    )
    subject = _trim_subject(f"{company['name']}: {bundle.bundle_name} for Singapore corridor")

    opening_hook = (
        f"We noted {company['name']}'s recent milestone: {top_sig.headline} "
        f"({top_sig.source_name}, {top_sig.published_date})."
    )
    if signal_analysis.contract_renewal_alert:
        opening_hook = f"{opening_hook} Aligning this with your upcoming contract renewal lets us simplify modernization in one cycle."

    value_points = [
        f"{p.name} ({p.pillar}): {p.rationale.split(':', 1)[-1].strip()}"
        for p in bundle.recommended_skus[:3]
    ]
    if len(value_points) < 2:
        value_points.append(
            f"Dual India-Singapore regulatory alignment covering DPDP Act and Singapore PDPA readiness."
        )
    if entry_strategy.suggest_local_partner and len(value_points) < 3:
        value_points.append(
            f"Optional local delivery partner coordination in {company['city']} for on-site implementation."
        )

    draft_email = DraftEmail(
        subject=subject,
        salutation=f"Dear {entry_strategy.target_name},",
        opening_hook=opening_hook,
        value_points=value_points[:3],
        call_to_action="Would you be open to a 20-minute architecture briefing with our enterprise team next week?",
        sign_off="Best regards,\nSingtel Enterprise Sales Team",
    )

    next_actions = [
        f"Engage {entry_strategy.target_role} ({entry_strategy.target_name}) via {entry_strategy.entry_route} — {when_label}.",
        f"Prepare 1-page architecture brief for {bundle.bundle_name} (SGD {bundle.estimated_acv_sgd:,} est. ACV).",
        f"Attach verified public reference ({top_sig.source_name}, {top_sig.published_date}) in outreach prep.",
    ]

    farming_alerts: list[str] = []
    growth_roadmap: list[RoadmapMilestone] = []
    milestones: list[str] = []
    if company["mode"] == "farming":
        for h in holdings:
            if h.get("renewal_within_90d"):
                farming_alerts.append(
                    f"Renewal Due ({h['days_to_expiry']} days): {h['sku_name']} ({h['sku_id']}) "
                    f"ends {h['contract_end_date']} (ACV SGD {h['annual_contract_value_sgd']:,})."
                )
        for s in signal_analysis.extracted_signals:
            if s.signal_type in {"new_office", "factory", "warehouse", "cross_border_expansion", "regulatory", "ai_hiring", "transformation"}:
                farming_alerts.append(
                    f"Expansion Signal: {s.headline} ({s.published_date}) — {s.source_url}"
                )
        if not farming_alerts:
            farming_alerts.append(
                f"Active CRM account holding {len(holdings)} Singtel service(s); ready for whitespace review."
            )

        eligible_ids = [r["sku_id"] for r in eligible_catalog]
        first_sku = sku_ids[:1] if sku_ids else eligible_ids[:1]
        second_sku = sku_ids[1:2] if len(sku_ids) > 1 else [s for s in eligible_ids if s not in first_sku][:1]
        third_sku = sku_ids[2:3] if len(sku_ids) > 2 else [s for s in eligible_ids if s not in first_sku + second_sku][:1]

        growth_roadmap = [
            RoadmapMilestone(
                horizon="Months 0-3",
                objective="Executive alignment, renewal protection, and technical discovery on verified trigger.",
                target_skus=first_sku,
                success_metric="Signed architecture discovery workshop and PoC scope.",
            ),
            RoadmapMilestone(
                horizon="Months 3-6",
                objective="Deploy core cross-sell capability with DPDP/PDPA sign-off and SLA baselines.",
                target_skus=second_sku,
                success_metric="Production cutover across primary India-Singapore nodes.",
            ),
            RoadmapMilestone(
                horizon="Months 6-12",
                objective="Expand into full multi-pillar bundle and lock multi-year governance.",
                target_skus=third_sku,
                success_metric="Multi-year expansion agreement with QBR tracking.",
            ),
        ]
        milestones = _format_milestones(growth_roadmap)

    return ActionPlanOutput(
        next_best_action_who=f"{entry_strategy.target_role} ({entry_strategy.target_name})",
        next_best_action_when=when_label,
        opening_angle=angle,
        next_actions=next_actions,
        draft_email=draft_email,
        cited_urls=cited_urls,
        farming_alerts=farming_alerts,
        growth_roadmap=growth_roadmap,
        account_roadmap_milestones=milestones,
    )


def build_action_plan(
    context: dict[str, Any],
    signal_analysis: SignalAnalysisOutput,
    bundle: BundleRecommendationOutput,
    entry_strategy: EntryStrategyOutput,
    priority_score: PriorityScore,
    eligible_catalog: list[dict[str, Any]],
    repair_instructions: str = "",
    dry_run: bool = False,
    model_name: str | None = None,
) -> ActionPlanOutput:
    if dry_run or not signal_analysis.has_signals:
        return _deterministic_action_plan(
            context,
            signal_analysis,
            bundle,
            entry_strategy,
            priority_score,
            eligible_catalog,
        )

    allowed_urls = set(context["allowed_urls"])
    owned_skus = set(context["owned_skus"])
    eligible_skus = {r["sku_id"] for r in eligible_catalog}

    prompt = json.dumps(
        {
            "company": {
                "name": context["company"]["name"],
                "mode": context["company"]["mode"],
                "city": context["company"]["city"],
                "industry": context["company"]["industry"],
            },
            "signal_analysis": signal_analysis.model_dump(),
            "holdings": [
                {
                    "sku_id": h["sku_id"],
                    "sku_name": h["sku_name"],
                    "contract_end_date": h["contract_end_date"],
                    "days_to_expiry": h["days_to_expiry"],
                    "renewal_within_90d": h["renewal_within_90d"],
                    "annual_contract_value_sgd": h["annual_contract_value_sgd"],
                }
                for h in context["holdings"]
            ],
            "bundle": bundle.model_dump(),
            "entry_strategy": entry_strategy.model_dump(),
            "priority_score": priority_score.model_dump(),
            "eligible_skus": sorted(eligible_skus),
            "forbidden_owned_skus": sorted(owned_skus),
            "allowed_urls": sorted(allowed_urls),
            "repair_instructions": repair_instructions,
        },
        indent=2,
    )
    result = generate_structured(
        system_instruction=SYSTEM_INSTRUCTION,
        user_prompt=prompt,
        response_schema=ActionPlanOutput,
        model_name=model_name,
    )
    result.cited_urls = [u for u in result.cited_urls if u in allowed_urls]
    result.draft_email.subject = _trim_subject(result.draft_email.subject)
    result.draft_email.value_points = [p.strip() for p in result.draft_email.value_points if p.strip()][:3]
    if len(result.draft_email.value_points) < 2 and bundle.recommended_skus:
        for p in bundle.recommended_skus:
            if len(result.draft_email.value_points) >= 2:
                break
            result.draft_email.value_points.append(f"{p.name}: supports verified corridor goals.")
    if not result.next_actions:
        result.next_actions = [
            f"Engage {result.next_best_action_who} ({result.next_best_action_when}).",
            f"Share concise architecture brief for {bundle.bundle_name}.",
        ]
    for m in result.growth_roadmap:
        m.target_skus = [s for s in m.target_skus if s in eligible_skus and s not in owned_skus]
    if context["company"]["mode"] == "farming" and result.growth_roadmap and not result.account_roadmap_milestones:
        result.account_roadmap_milestones = _format_milestones(result.growth_roadmap)
    return result
