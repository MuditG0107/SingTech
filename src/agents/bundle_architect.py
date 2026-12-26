from __future__ import annotations

import json
from typing import Any

from src.agents import generate_structured
from src.schemas import (
    BundleRecommendationOutput,
    RecommendedProduct,
    SignalAnalysisOutput,
)

SYSTEM_INSTRUCTION = (
    "You are BundleArchitect for SingTech, Singtel's enterprise B2B sales copilot. "
    "Recommend a cohesive 2-3 product Singtel enterprise bundle using ONLY sku_id values present in eligible_catalog. "
    "Follow the mapping strictly: "
    "cross-border expansion -> CONN-INTL, CONN-SDWAN, SEC-SOC; "
    "AI hiring/platform -> AI-REAI, CLOUD-NXERA, AI-INFRASEC; "
    "new factory/warehouse/office -> 5GIOT-EPN, 5GIOT-SMARTLOG, CONN-SDWAN; "
    "bank/FinTech/regulatory/quantum -> SEC-QSN, CLOUD-SOV, SEC-SOC; "
    "broad digital transformation -> MITS-NCS, CLOUD-SOV, SEC-SOC or SEC-RESIL. "
    "For domestic_only low-fit prospects with weak signals, recommend at most 1 conservative entry SKU. "
    "Never recommend already-owned SKUs, consumer mobile plans, or price discounts. "
    "Set linked_signal_url to an exact source_url from extracted_signals."
)

PLAYBOOKS: list[tuple[set[str], str, str, list[str]]] = [
    (
        {"regulatory", "quantum", "fintech", "banking"},
        "Quantum-Safe Sovereign Finance Bundle",
        "Regulated cross-border BFSI compliance & post-quantum resilience",
        ["SEC-QSN", "CLOUD-SOV", "SEC-SOC"],
    ),
    (
        {"factory", "warehouse", "new_office", "automation", "robotics"},
        "Smart Factory & 5G+ Corridor Bundle",
        "Private 5G, industrial IoT telemetry, and resilient multi-site WAN",
        ["5GIOT-EPN", "5GIOT-SMARTLOG", "CONN-SDWAN", "SEC-RESIL"],
    ),
    (
        {"ai_hiring", "ai_platform", "gpu", "llm"},
        "Singtel AI-Ready India-SG Scale Bundle",
        "RE:AI GPU cloud, Nxera DC Tuas, and NVIDIA CoE AI security",
        ["AI-REAI", "CLOUD-NXERA", "AI-INFRASEC", "CONN-INTL"],
    ),
    (
        {"transformation", "cloud_migration", "legacy_refresh", "erp"},
        "NCS Enterprise Modernization Bundle",
        "End-to-end transformation consulting, sovereign cloud, and managed SOC",
        ["MITS-NCS", "CLOUD-SOV", "SEC-SOC", "SEC-QSN"],
    ),
    (
        {"cross_border_expansion", "sg_office", "apac_corridor", "security"},
        "India-Singapore Connected Expansion Bundle",
        "Low-latency subsea connectivity, SD-WAN, and 24/7 managed security",
        ["CONN-INTL", "CONN-SDWAN", "SEC-SOC", "MITS-NGMS"],
    ),
]


def _pick_linked_url(
    sku_row: dict[str, Any],
    signal_analysis: SignalAnalysisOutput,
) -> str:
    signals = signal_analysis.extracted_signals
    if not signals:
        return ""
    targets = {t.strip() for t in str(sku_row.get("target_signals", "")).split(",") if t.strip()}
    for sig in signals:
        if sig.signal_type in targets:
            return sig.source_url
    return signals[0].source_url


def _deterministic_bundle(
    context: dict[str, Any],
    signal_analysis: SignalAnalysisOutput,
    eligible_catalog: list[dict[str, Any]],
) -> BundleRecommendationOutput:
    if not signal_analysis.has_signals or not eligible_catalog:
        return BundleRecommendationOutput(
            bundle_name="No Bundle Recommended",
            bundle_theme="Awaiting verified buying signal",
            recommended_skus=[],
            estimated_acv_sgd=0,
            fit_summary="No verified signal found",
        )

    company = context["company"]
    eligible_map = {row["sku_id"]: row for row in eligible_catalog}
    sig_types = {s.signal_type for s in signal_analysis.extracted_signals}
    max_strength = max((s.relevance_score for s in signal_analysis.extracted_signals), default=0)

    if company["corridor_fit"] == "domestic_only" and max_strength <= 3:
        fallback_sku = "CONN-EPN" if "CONN-EPN" in eligible_map else eligible_catalog[0]["sku_id"]
        row = eligible_map[fallback_sku]
        prod = RecommendedProduct(
            sku_id=row["sku_id"],
            name=row["name"],
            pillar=row["pillar"],
            rationale="Low-fit domestic prospect; minimal baseline connectivity option retained for nurture tracking only.",
            linked_signal_url=_pick_linked_url(row, signal_analysis),
            typical_acv_sgd=int(row["typical_acv_sgd"]),
        )
        return BundleRecommendationOutput(
            bundle_name="Domestic Baseline Nurture Option",
            bundle_theme="Low-fit domestic account monitoring",
            recommended_skus=[prod],
            estimated_acv_sgd=prod.typical_acv_sgd,
            fit_summary="Domestic-only footprint with weak dated signal; monitor for future Singapore/SEA expansion before executive pursuit.",
        )

    chosen_name = "India-Singapore Enterprise Growth Bundle"
    chosen_theme = "Multi-pillar Singtel corridor expansion"
    candidate_ids: list[str] = []

    if company["industry"] == "FinTech/BFSI" and ({"regulatory", "quantum"} & sig_types):
        chosen_name = "Quantum-Safe Sovereign Finance Bundle"
        chosen_theme = "Regulated cross-border BFSI compliance & post-quantum resilience"
        candidate_ids = ["SEC-QSN", "CLOUD-SOV", "SEC-SOC", "AI-INFRASEC", "MITS-NCS"]
    elif {"factory", "warehouse", "new_office"} & sig_types:
        chosen_name = "Smart Factory & 5G+ Corridor Bundle"
        chosen_theme = "Private 5G, industrial IoT telemetry, and resilient multi-site WAN"
        candidate_ids = ["5GIOT-EPN", "5GIOT-SMARTLOG", "CONN-SDWAN", "SEC-RESIL", "CONN-INTL"]
    else:
        for trigger_set, b_name, b_theme, skus in PLAYBOOKS:
            if trigger_set & sig_types:
                chosen_name = b_name
                chosen_theme = b_theme
                candidate_ids = list(skus)
                break

    if not candidate_ids:
        candidate_ids = ["CONN-INTL", "CONN-SDWAN", "SEC-SOC"]

    selected_rows: list[dict[str, Any]] = []
    for sku_id in candidate_ids:
        if sku_id in eligible_map and len(selected_rows) < 3:
            selected_rows.append(eligible_map[sku_id])

    if len(selected_rows) < 2:
        for row in eligible_catalog:
            if row["sku_id"] not in {r["sku_id"] for r in selected_rows}:
                selected_rows.append(row)
            if len(selected_rows) >= 3:
                break

    products = [
        RecommendedProduct(
            sku_id=row["sku_id"],
            name=row["name"],
            pillar=row["pillar"],
            rationale=f"Addresses verified {company['industry']} corridor need: {row['description']}",
            linked_signal_url=_pick_linked_url(row, signal_analysis),
            typical_acv_sgd=int(row["typical_acv_sgd"]),
        )
        for row in selected_rows
    ]
    total_acv = sum(p.typical_acv_sgd for p in products)
    return BundleRecommendationOutput(
        bundle_name=chosen_name,
        bundle_theme=chosen_theme,
        recommended_skus=products,
        estimated_acv_sgd=total_acv,
        fit_summary=(
            f"Cohesive {len(products)}-product bundle tailored for {company['name']} "
            f"({company['city']}, {company['industry']}) excluding all currently owned holdings."
        ),
    )


def _normalize_bundle(
    bundle: BundleRecommendationOutput,
    eligible_catalog: list[dict[str, Any]],
    signal_analysis: SignalAnalysisOutput,
    allowed_urls: set[str],
) -> BundleRecommendationOutput:
    eligible_map = {row["sku_id"]: row for row in eligible_catalog}
    fallback_url = signal_analysis.extracted_signals[0].source_url if signal_analysis.extracted_signals else ""
    cleaned: list[RecommendedProduct] = []
    seen: set[str] = set()
    for p in bundle.recommended_skus:
        if p.sku_id not in eligible_map or p.sku_id in seen:
            continue
        row = eligible_map[p.sku_id]
        linked_url = p.linked_signal_url if p.linked_signal_url in allowed_urls else fallback_url
        cleaned.append(
            RecommendedProduct(
                sku_id=row["sku_id"],
                name=row["name"],
                pillar=row["pillar"],
                rationale=p.rationale,
                linked_signal_url=linked_url,
                typical_acv_sgd=int(row["typical_acv_sgd"]),
            )
        )
        seen.add(p.sku_id)
        if len(cleaned) >= 3:
            break
    bundle.recommended_skus = cleaned
    bundle.estimated_acv_sgd = sum(p.typical_acv_sgd for p in cleaned)
    return bundle


def recommend_bundle(
    context: dict[str, Any],
    signal_analysis: SignalAnalysisOutput,
    eligible_catalog: list[dict[str, Any]],
    repair_instructions: str = "",
    dry_run: bool = False,
    model_name: str | None = None,
) -> BundleRecommendationOutput:
    if not signal_analysis.has_signals:
        return BundleRecommendationOutput(
            bundle_name="No Bundle Recommended",
            bundle_theme="Awaiting verified buying signal",
            recommended_skus=[],
            estimated_acv_sgd=0,
            fit_summary="No verified signal found",
        )

    if dry_run:
        return _deterministic_bundle(context, signal_analysis, eligible_catalog)

    prompt = json.dumps(
        {
            "company": {
                "name": context["company"]["name"],
                "mode": context["company"]["mode"],
                "city": context["company"]["city"],
                "industry": context["company"]["industry"],
                "corridor_fit": context["company"]["corridor_fit"],
            },
            "owned_skus_forbidden": context["owned_skus"],
            "signal_analysis": signal_analysis.model_dump(),
            "eligible_catalog": eligible_catalog,
            "repair_instructions": repair_instructions,
        },
        indent=2,
    )
    result = generate_structured(
        system_instruction=SYSTEM_INSTRUCTION,
        user_prompt=prompt,
        response_schema=BundleRecommendationOutput,
        model_name=model_name,
    )
    return _normalize_bundle(
        bundle=result,
        eligible_catalog=eligible_catalog,
        signal_analysis=signal_analysis,
        allowed_urls=set(context["allowed_urls"]),
    )
