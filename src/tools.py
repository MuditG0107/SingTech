from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from typing import Any

from src.db import (
    get_catalog,
    get_company,
    get_customer_holdings,
    get_eligible_catalog_rows,
    get_feedback_stats,
    get_market_brief,
    get_raw_signals,
)
from src.schemas import (
    LeadIntelligenceResult,
    PriorityScore,
    ScoreBreakdown,
    format_email_plain,
)

EMAIL_PATTERN = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_PATTERN = re.compile(
    r"(?<!\d)(?:\+\d{1,3}[\s.-]?\d{4,5}[\s.-]?\d{4,5}|[6-9]\d{9}|\d{3}[-.\s]\d{3}[-.\s]\d{4})(?!\d)"
)
DISCOUNT_PATTERNS = [
    re.compile(r"\bdiscount(?:s|ed|ing)?\b", re.IGNORECASE),
    re.compile(r"\bprice[-\s]?cut(?:s|ting)?\b", re.IGNORECASE),
    re.compile(r"\bcheaper\b", re.IGNORECASE),
    re.compile(r"\bslash(?:ed|ing)?\s+price", re.IGNORECASE),
    re.compile(r"\blowest\s+price\b", re.IGNORECASE),
    re.compile(r"\brebate(?:s)?\b", re.IGNORECASE),
    re.compile(r"\bwaive\s+(?:the\s+)?fee", re.IGNORECASE),
    re.compile(r"\b\d{1,2}%\s*off\b", re.IGNORECASE),
]
CONSUMER_MOBILE_PATTERNS = [
    re.compile(r"\bprepaid\b", re.IGNORECASE),
    re.compile(r"\bconsumer\s+mobile\b", re.IGNORECASE),
    re.compile(r"\bfamily\s+plan\b", re.IGNORECASE),
    re.compile(r"\bgomo\b", re.IGNORECASE),
    re.compile(r"\bsim[-\s]?only\b", re.IGNORECASE),
]


def _days_between(iso_date: str, ref_date: date) -> int:
    try:
        target = date.fromisoformat(iso_date[:10])
    except ValueError:
        return 365
    return (target - ref_date).days


def get_company_context(company_id: str, db_path: Path | None = None) -> dict[str, Any]:
    company = get_company(company_id, db_path=db_path)
    if company is None:
        raise ValueError(f"Company not found: {company_id}")

    signals = get_raw_signals(company_id, db_path=db_path)
    holdings_raw = get_customer_holdings(company_id, db_path=db_path)
    today = date.today()
    holdings: list[dict[str, Any]] = []
    for h in holdings_raw:
        item = dict(h)
        days_to_expiry = _days_between(item["contract_end_date"], today)
        item["days_to_expiry"] = days_to_expiry
        item["renewal_within_90d"] = days_to_expiry <= 90
        holdings.append(item)

    market_brief = get_market_brief(company["city"], db_path=db_path) or {}
    feedback_stats = get_feedback_stats(
        company_id=company_id,
        industry=company["industry"],
        city=company["city"],
        corridor_fit=company["corridor_fit"],
        db_path=db_path,
    )
    allowed_urls = sorted({s["source_url"] for s in signals if s.get("source_url")})
    owned_skus = sorted({h["sku_id"] for h in holdings})

    return {
        "company": company,
        "signals": signals,
        "holdings": holdings,
        "market_brief": market_brief,
        "feedback_stats": feedback_stats,
        "allowed_urls": allowed_urls,
        "owned_skus": owned_skus,
    }


def query_eligible_catalog(company_id: str, db_path: Path | None = None) -> list[dict[str, Any]]:
    return get_eligible_catalog_rows(company_id, db_path=db_path)


def get_catalog_map(db_path: Path | None = None) -> dict[str, dict[str, Any]]:
    return {row["sku_id"]: row for row in get_catalog(db_path=db_path)}


def calculate_priority_score(
    signals: list[dict[str, Any]],
    company: dict[str, Any],
    bundle_skus: list[str],
    entry_route: str,
    holdings: list[dict[str, Any]],
    feedback_stats: dict[str, Any] | None = None,
    catalog_map: dict[str, dict[str, Any]] | None = None,
    db_path: Path | None = None,
) -> PriorityScore:
    today = date.today()
    cat_map = catalog_map if catalog_map is not None else get_catalog_map(db_path=db_path)

    if not signals:
        signal_score = 0
    else:
        weighted_scores: list[float] = []
        for s in signals:
            age_days = max(0, -_days_between(str(s.get("published_date", "")), today))
            if age_days <= 30:
                recency = 1.0
            elif age_days <= 90:
                recency = 0.8
            elif age_days <= 180:
                recency = 0.55
            else:
                recency = 0.25
            strength = float(s.get("strength", 5))
            weighted_scores.append(strength * recency)
        avg_weighted = sum(weighted_scores) / len(weighted_scores)
        depth_bonus = min(4.0, max(0, len(signals) - 1) * 2.5)
        signal_score = int(round(min(25.0, avg_weighted * 2.3 + depth_bonus)))

    corridor = company.get("corridor_fit", "domestic_only")
    if corridor == "mnc_india_sg":
        corridor_score = 20
    elif corridor == "india_to_sea":
        corridor_score = 17
    else:
        corridor_score = 4

    unique_bundle = [sku for sku in dict.fromkeys(bundle_skus) if sku in cat_map]
    acv_total = sum(int(cat_map[sku]["typical_acv_sgd"]) for sku in unique_bundle)
    if acv_total <= 0:
        acv_score = 0
    elif acv_total >= 650000:
        acv_score = 20
    elif acv_total >= 450000:
        acv_score = 16
    elif acv_total >= 250000:
        acv_score = 12
    else:
        acv_score = 7

    mode = company.get("mode", "hunting")
    if not signals and mode == "hunting":
        urgency_score = 0
    elif mode == "farming":
        expiry_days = [
            _days_between(str(h.get("contract_end_date", "")), today)
            for h in holdings
        ]
        min_expiry = min(expiry_days) if expiry_days else 365
        has_expansion = any(
            s.get("signal_type") in {"new_office", "factory", "warehouse", "cross_border_expansion", "ai_hiring"}
            for s in signals
        )
        if min_expiry <= 90:
            urgency_score = 15
        elif has_expansion:
            urgency_score = 11
        elif min_expiry <= 180:
            urgency_score = 9
        else:
            urgency_score = 6
    else:
        recent_high = any(
            s.get("signal_type") in {"cross_border_expansion", "ai_hiring", "factory", "warehouse", "regulatory", "transformation"}
            and -_days_between(str(s.get("published_date", "")), today) <= 60
            for s in signals
        )
        if recent_high:
            urgency_score = 10
        elif any(-_days_between(str(s.get("published_date", "")), today) <= 90 for s in signals):
            urgency_score = 6
        else:
            urgency_score = 0

    if entry_route == "Warm Intro":
        warmth_score = 10
    elif entry_route == "Partner-Assisted":
        warmth_score = 7
    else:
        warmth_score = 4

    cal_score = 5
    if feedback_stats:
        cc = feedback_stats.get("company_counts", {})
        sc = feedback_stats.get("segment_counts", {})
        delta = (
            cc.get("Won", 0) * 3
            + cc.get("Good Lead", 0) * 2
            - cc.get("Lost", 0) * 3
            - cc.get("Bad Lead", 0) * 2
            + sc.get("Won", 0) * 1
            + sc.get("Good Lead", 0) * 1
            - sc.get("Lost", 0) * 1
            - sc.get("Bad Lead", 0) * 1
        )
        cal_score = max(0, min(10, 5 + delta))

    if not signals and mode == "hunting":
        total = min(24, signal_score + corridor_score + acv_score + urgency_score + warmth_score)
        cal_score = 0
    else:
        total = max(
            0,
            min(
                100,
                signal_score + corridor_score + acv_score + urgency_score + warmth_score + cal_score,
            ),
        )

    if total >= 75:
        tier = "Hot"
    elif total >= 50:
        tier = "Warm"
    elif total >= 25:
        tier = "Nurture"
    else:
        tier = "Disqualify"

    return PriorityScore(
        total_score=total,
        tier=tier,
        breakdown=ScoreBreakdown(
            signal_strength_recency=signal_score,
            corridor_fit=corridor_score,
            bundle_acv_potential=acv_score,
            renewal_urgency=urgency_score,
            entry_route_warmth=warmth_score,
            feedback_calibration=cal_score,
        ),
    )


def _collect_text_fields(lead_result: LeadIntelligenceResult) -> str:
    parts: list[str] = [
        lead_result.signal_analysis.why_now,
        lead_result.signal_analysis.contract_renewal_alert or "",
        lead_result.bundle.bundle_name,
        lead_result.bundle.bundle_theme,
        lead_result.bundle.fit_summary,
        lead_result.entry_strategy.entry_rationale,
        lead_result.entry_strategy.local_partner_note,
        lead_result.action_plan.next_best_action_who,
        lead_result.action_plan.next_best_action_when,
        lead_result.action_plan.opening_angle,
        format_email_plain(lead_result.action_plan.draft_email),
    ]
    parts.extend(lead_result.signal_analysis.why_now_points)
    parts.extend(lead_result.action_plan.next_actions)
    parts.extend(lead_result.action_plan.account_roadmap_milestones)
    for s in lead_result.signal_analysis.extracted_signals:
        parts.extend([s.headline, s.evidence_summary])
    for p in lead_result.bundle.recommended_skus:
        parts.extend([p.name, p.rationale])
    parts.extend(lead_result.entry_strategy.market_brief_highlights)
    parts.extend(lead_result.action_plan.farming_alerts)
    for m in lead_result.action_plan.growth_roadmap:
        parts.extend([m.horizon, m.objective, m.success_metric])
    return "\n".join(parts)


def validate_output_guardrails(
    lead_result: LeadIntelligenceResult,
    catalog_skus: set[str],
    owned_skus: set[str],
    allowed_urls: set[str],
) -> list[str]:
    violations: list[str] = []

    if not lead_result.signal_analysis.has_signals:
        if lead_result.signal_analysis.why_now != "No verified signal found":
            violations.append("Zero-signal company must set why_now to 'No verified signal found'.")
        if lead_result.signal_analysis.extracted_signals:
            violations.append("Zero-signal company must not include extracted signals.")
        if lead_result.bundle.recommended_skus:
            violations.append("Zero-signal company must not recommend SKUs.")

    for prod in lead_result.bundle.recommended_skus:
        if prod.sku_id not in catalog_skus:
            violations.append(f"Hallucinated SKU not in catalog: {prod.sku_id}")
        if prod.sku_id in owned_skus:
            violations.append(f"Already-owned SKU recommended for farming account: {prod.sku_id}")
        if prod.linked_signal_url and prod.linked_signal_url not in allowed_urls:
            violations.append(f"Unverified linked_signal_url on SKU {prod.sku_id}: {prod.linked_signal_url}")

    for sig in lead_result.signal_analysis.extracted_signals:
        if sig.source_url not in allowed_urls:
            violations.append(f"Unverified source_url in signal {sig.signal_id}: {sig.source_url}")

    for url in lead_result.action_plan.cited_urls:
        if url not in allowed_urls:
            violations.append(f"Unverified cited_url in action plan: {url}")

    for milestone in lead_result.action_plan.growth_roadmap:
        for sku in milestone.target_skus:
            if sku not in catalog_skus:
                violations.append(f"Hallucinated SKU in growth roadmap: {sku}")
            if sku in owned_skus:
                violations.append(f"Already-owned SKU in growth roadmap: {sku}")

    if lead_result.signal_analysis.has_signals:
        if not lead_result.signal_analysis.why_now_points:
            violations.append("Missing structured why_now_points bullets.")
        if len(lead_result.action_plan.draft_email.value_points) < 2:
            violations.append("Draft email must include at least 2 bulleted value_points.")
        if not lead_result.action_plan.next_actions:
            violations.append("Action plan must include structured next_actions.")

    if lead_result.mode == "farming" and lead_result.signal_analysis.has_signals:
        if not lead_result.action_plan.farming_alerts:
            violations.append("Farming account with signals must include renewal or expansion alerts.")
        if not lead_result.action_plan.growth_roadmap:
            violations.append("Farming account with signals must include a 6-12 month growth roadmap.")
        if not lead_result.action_plan.account_roadmap_milestones:
            violations.append("Farming account with signals must include account_roadmap_milestones bullets.")

    full_text = _collect_text_fields(lead_result)
    text_no_urls = re.sub(r"https?://\S+", "", full_text)

    email_hits = EMAIL_PATTERN.findall(text_no_urls)
    if email_hits:
        violations.append(f"PII violation: email address detected ({email_hits[0]}).")

    phone_hits = PHONE_PATTERN.findall(text_no_urls)
    if phone_hits:
        violations.append(f"PII violation: phone number detected ({phone_hits[0]}).")

    for pat in DISCOUNT_PATTERNS:
        m = pat.search(text_no_urls)
        if m:
            violations.append(f"Policy violation: price-discounting language detected ('{m.group(0)}').")
            break

    for pat in CONSUMER_MOBILE_PATTERNS:
        m = pat.search(text_no_urls)
        if m:
            violations.append(f"Policy violation: consumer mobile plan reference detected ('{m.group(0)}').")
            break

    return violations
