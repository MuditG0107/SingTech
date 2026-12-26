from __future__ import annotations

import json
from typing import Any

from src.agents import generate_structured
from src.schemas import CriticVerdict, LeadIntelligenceResult
from src.tools import validate_output_guardrails

SYSTEM_INSTRUCTION = (
    "You are the CriticAgent quality verifier for SingTech (Singtel B2B enterprise sales copilot). "
    "Deterministic guardrails already passed. Perform a strict semantic audit verifying: "
    "1) The recommended bundle logically addresses the verified buying signals and/or CRM holdings. "
    "2) The outreach email and alerts contain no ungrounded facts or invented metrics outside raw_signals and customer_holdings (CRM contract renewal dates and ACV in customer_holdings ARE verified facts). "
    "3) Tone is executive B2B with zero price-discounting or consumer mobile positioning. "
    "Return passed=true if clean, otherwise passed=false with concise violations and repair_instructions."
)


def review_output(
    lead_result: LeadIntelligenceResult,
    context: dict[str, Any],
    catalog_skus: set[str],
    dry_run: bool = False,
    model_name: str | None = None,
) -> CriticVerdict:
    owned_skus = set(context["owned_skus"])
    allowed_urls = set(context["allowed_urls"])

    violations = validate_output_guardrails(
        lead_result=lead_result,
        catalog_skus=catalog_skus,
        owned_skus=owned_skus,
        allowed_urls=allowed_urls,
    )
    if violations:
        return CriticVerdict(
            passed=False,
            violations=violations,
            repair_instructions="Fix every deterministic violation: " + " | ".join(violations),
        )

    if dry_run or not lead_result.signal_analysis.has_signals:
        return CriticVerdict(
            passed=True,
            violations=[],
            repair_instructions="",
        )

    prompt = json.dumps(
        {
            "raw_signals": context["signals"],
            "customer_holdings": [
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
            "owned_skus": sorted(owned_skus),
            "bundle": lead_result.bundle.model_dump(),
            "action_plan": lead_result.action_plan.model_dump(),
        },
        indent=2,
    )
    return generate_structured(
        system_instruction=SYSTEM_INSTRUCTION,
        user_prompt=prompt,
        response_schema=CriticVerdict,
        model_name=model_name,
    )
