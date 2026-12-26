from __future__ import annotations

import json
from typing import Any

from src.agents import generate_structured
from src.schemas import (
    BundleRecommendationOutput,
    EntryStrategyOutput,
    SignalAnalysisOutput,
)

SYSTEM_INSTRUCTION = (
    "You are EntryStrategist for SingTech, Singtel's enterprise B2B sales copilot. "
    "Identify the target public executive role (CIO, CISO, Head of IT, or VP Infrastructure), "
    "select entry_route strictly from ['Warm Intro', 'Partner-Assisted', 'Cold'], "
    "and attach concise local Market Brief highlights (DPDP/PDPA, data localization, competitors, buying norms). "
    "If mentioning a local Indian delivery partner, frame it strictly as a suggested/future option. "
    "Never include personal emails or phone numbers."
)


def _deterministic_entry(
    context: dict[str, Any],
    signal_analysis: SignalAnalysisOutput,
    bundle: BundleRecommendationOutput,
) -> EntryStrategyOutput:
    company = context["company"]
    brief = context["market_brief"]
    warm_notes = str(company.get("warm_network_notes", "")).strip()
    sku_pillars = {p.pillar for p in bundle.recommended_skus}

    if warm_notes:
        entry_route = "Warm Intro"
        entry_rationale = warm_notes
    elif company["corridor_fit"] != "domestic_only" and (
        "5G & IoT" in sku_pillars or company["city"] in {"Pune", "Mumbai"}
    ) and signal_analysis.has_signals:
        entry_route = "Partner-Assisted"
        entry_rationale = (
            f"Co-sell entry recommended via Singtel regional architects alongside a suggested local "
            f"delivery partner in {company['city']} for on-site implementation."
        )
    else:
        entry_route = "Cold"
        entry_rationale = (
            "No warm executive bridge recorded; lead with public signal insight and benchmark briefing."
        )

    suggest_partner = company["corridor_fit"] != "domestic_only" and (
        "5G & IoT" in sku_pillars or entry_route == "Partner-Assisted" or company["city"] == "Pune"
    )
    partner_note = brief.get(
        "partner_ecosystem_note",
        "Suggested local delivery partner option in India for last-mile execution (future/optional overlay).",
    )
    if not suggest_partner:
        partner_note = "Direct Singtel-led engagement sufficient; local partner optional for future on-site phases."

    highlights = [
        f"Regulatory: {brief['regulatory_alignment']}" if brief.get("regulatory_alignment") else "",
        f"Localization: {brief['data_localization_norms']}" if brief.get("data_localization_norms") else "",
        f"Competitors: {brief['local_competitors']}" if brief.get("local_competitors") else "",
        f"Buying Norms: {brief['buying_norms']}" if brief.get("buying_norms") else "",
    ]
    highlights = [h for h in highlights if h]

    return EntryStrategyOutput(
        target_role=company["exec_role"],
        target_name=company["exec_name"],
        entry_route=entry_route,
        entry_rationale=entry_rationale,
        suggest_local_partner=suggest_partner,
        local_partner_note=partner_note,
        market_brief_highlights=highlights,
    )


def plan_entry_strategy(
    context: dict[str, Any],
    signal_analysis: SignalAnalysisOutput,
    bundle: BundleRecommendationOutput,
    dry_run: bool = False,
    model_name: str | None = None,
) -> EntryStrategyOutput:
    if dry_run or not signal_analysis.has_signals:
        return _deterministic_entry(context, signal_analysis, bundle)

    prompt = json.dumps(
        {
            "company": {
                "name": context["company"]["name"],
                "mode": context["company"]["mode"],
                "city": context["company"]["city"],
                "industry": context["company"]["industry"],
                "corridor_fit": context["company"]["corridor_fit"],
                "exec_role": context["company"]["exec_role"],
                "exec_name": context["company"]["exec_name"],
                "warm_network_notes": context["company"]["warm_network_notes"],
            },
            "market_brief": context["market_brief"],
            "bundle_pillars": sorted({p.pillar for p in bundle.recommended_skus}),
            "signal_summary": signal_analysis.why_now,
        },
        indent=2,
    )
    return generate_structured(
        system_instruction=SYSTEM_INSTRUCTION,
        user_prompt=prompt,
        response_schema=EntryStrategyOutput,
        model_name=model_name,
    )
