from __future__ import annotations

import json
from typing import Any

from src.agents import generate_structured
from src.schemas import ExtractedSignal, SignalAnalysisOutput

SYSTEM_INSTRUCTION = (
    "You are SignalAnalyst for SingTech, an enterprise B2B telecom sales copilot for Singtel. "
    "Extract structured buying signals strictly from the provided raw_signals and CRM holdings. "
    "Populate why_now_points with 1-4 concise, scannable bullet points (no giant paragraphs). "
    "Every extracted signal MUST preserve its exact source_url from raw_signals. "
    "Never invent URLs, claims, emails, or phone numbers. "
    "If no verified signals exist, set has_signals=false, why_now='No verified signal found', and why_now_points=['No verified signal found']."
)


def _renewal_alert(holdings: list[dict[str, Any]]) -> str | None:
    expiring = [h for h in holdings if h.get("renewal_within_90d")]
    if not expiring:
        return None
    parts = [
        f"{h['sku_name']} ({h['sku_id']}) expires on {h['contract_end_date']} ({h['days_to_expiry']} days)"
        for h in expiring
    ]
    return "Contract renewal alert within 90 days: " + "; ".join(parts) + "."


def _build_why_now_points(
    extracted: list[ExtractedSignal],
    renewal: str | None,
) -> list[str]:
    points = [
        f"{sig.headline} ({sig.source_name}, {sig.published_date})"
        for sig in extracted
    ]
    if renewal:
        points.append(renewal)
    return points


def _deterministic_analyze(context: dict[str, Any]) -> SignalAnalysisOutput:
    company = context["company"]
    signals = context["signals"]
    holdings = context["holdings"]
    renewal = _renewal_alert(holdings)

    if not signals and not renewal:
        return SignalAnalysisOutput(
            has_signals=False,
            why_now="No verified signal found",
            why_now_points=["No verified signal found"],
            extracted_signals=[],
            contract_renewal_alert=None,
        )

    extracted = [
        ExtractedSignal(
            signal_id=s["signal_id"],
            signal_type=s["signal_type"],
            headline=s["title"],
            evidence_summary=s["summary"],
            published_date=s["published_date"],
            source_url=s["source_url"],
            source_name=s["source_name"],
            relevance_score=int(s["strength"]),
        )
        for s in signals
    ]

    if extracted:
        top = extracted[0]
        why_now = (
            f"{company['name']} shows {len(extracted)} verified signal(s), led by "
            f"'{top.headline}' ({top.published_date}, {top.source_name})."
        )
        if renewal:
            why_now = f"{why_now} {renewal}"
    else:
        why_now = renewal or "No verified signal found"

    points = _build_why_now_points(extracted, renewal)
    return SignalAnalysisOutput(
        has_signals=True,
        why_now=why_now,
        why_now_points=points or [why_now],
        extracted_signals=extracted,
        contract_renewal_alert=renewal,
    )


def analyze_signals(
    context: dict[str, Any],
    dry_run: bool = False,
    model_name: str | None = None,
) -> SignalAnalysisOutput:
    signals = context["signals"]
    holdings = context["holdings"]
    renewal = _renewal_alert(holdings)

    if not signals and not renewal:
        return SignalAnalysisOutput(
            has_signals=False,
            why_now="No verified signal found",
            why_now_points=["No verified signal found"],
            extracted_signals=[],
            contract_renewal_alert=None,
        )

    if dry_run:
        return _deterministic_analyze(context)

    allowed_urls = set(context["allowed_urls"])
    prompt = json.dumps(
        {
            "company": {
                "company_id": context["company"]["company_id"],
                "name": context["company"]["name"],
                "mode": context["company"]["mode"],
                "city": context["company"]["city"],
                "industry": context["company"]["industry"],
                "corridor_fit": context["company"]["corridor_fit"],
            },
            "raw_signals": signals,
            "customer_holdings": [
                {
                    "sku_id": h["sku_id"],
                    "sku_name": h["sku_name"],
                    "contract_end_date": h["contract_end_date"],
                    "days_to_expiry": h["days_to_expiry"],
                    "renewal_within_90d": h["renewal_within_90d"],
                }
                for h in holdings
            ],
        },
        indent=2,
    )
    result = generate_structured(
        system_instruction=SYSTEM_INSTRUCTION,
        user_prompt=prompt,
        response_schema=SignalAnalysisOutput,
        model_name=model_name,
    )
    filtered = [s for s in result.extracted_signals if s.source_url in allowed_urls]
    if not filtered and not renewal:
        return SignalAnalysisOutput(
            has_signals=False,
            why_now="No verified signal found",
            why_now_points=["No verified signal found"],
            extracted_signals=[],
            contract_renewal_alert=None,
        )
    result.extracted_signals = filtered
    result.has_signals = bool(filtered or renewal)
    if renewal and not result.contract_renewal_alert:
        result.contract_renewal_alert = renewal
    cleaned_points = [p.strip() for p in result.why_now_points if p.strip()]
    result.why_now_points = cleaned_points if cleaned_points else _build_why_now_points(filtered, result.contract_renewal_alert)
    return result
