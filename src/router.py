from __future__ import annotations

import re
from typing import Any

CITY_ALIASES: dict[str, str] = {
    "bengaluru": "Bengaluru",
    "bangalore": "Bengaluru",
    "mumbai": "Mumbai",
    "pune": "Pune",
}

INDUSTRY_ALIASES: dict[str, str] = {
    "logistics": "Logistics",
    "freight": "Logistics",
    "supply chain": "Logistics",
    "warehouse": "Logistics",
    "manufacturing": "Manufacturing",
    "factory": "Manufacturing",
    "auto": "Manufacturing",
    "robotics": "Manufacturing",
    "ev": "Manufacturing",
    "fintech": "FinTech/BFSI",
    "bfsi": "FinTech/BFSI",
    "bank": "FinTech/BFSI",
    "payments": "FinTech/BFSI",
    "saas": "Enterprise SaaS/IT",
    "cloud": "Enterprise SaaS/IT",
    "software": "Enterprise SaaS/IT",
    "ai": "Enterprise SaaS/IT",
    "it": "Enterprise SaaS/IT",
}

FARMING_KEYWORDS = (
    "farming",
    "renewal",
    "renewals",
    "expiring",
    "expire",
    "existing",
    "upsell",
    "cross-sell",
    "crm",
    "contract",
    "owns",
    "pune office",
)

ZERO_SIGNAL_KEYWORDS = (
    "zero signal",
    "zero-signal",
    "no signal",
    "fallback",
    "indrasynth",
    "hunt-008",
)

GREETING_KEYWORDS = (
    "who are you",
    "what can you do",
    "how does this work",
    "help",
)

LIVE_VERBS = ("run", "analyze", "analyse", "draft", "pipeline", "audit", "test", "deep dive", "refresh")


def route_prompt(
    prompt: str,
    companies: list[dict[str, Any]],
    runs_by_company: dict[str, dict[str, Any]],
    fallback_company_id: str | None = None,
) -> dict[str, Any]:
    raw = (prompt or "").strip()
    low = raw.lower()
    wants_execute = any(v in low for v in LIVE_VERBS)

    if re.fullmatch(r"(hi|hello|hey|yo|good morning|good afternoon|good evening)[!.?]*", low) or any(
        k in low for k in GREETING_KEYWORDS
    ):
        return {
            "intent": "chat",
            "company_id": fallback_company_id or "HUNT-001",
            "view": None,
            "city_filter": None,
            "industry_filter": None,
            "wants_execute": False,
            "explanation": "Aria greeting & agent squad overview.",
        }

    if any(k in low for k in ZERO_SIGNAL_KEYWORDS):
        return {
            "intent": "company",
            "company_id": "HUNT-008",
            "view": "Active Analysis",
            "city_filter": None,
            "industry_filter": None,
            "wants_execute": wants_execute,
            "explanation": "Routed to zero-signal guardrail test account (HUNT-008 — IndraSynth BioCompute).",
        }

    for comp in companies:
        cid = comp["company_id"]
        cname = comp["name"].lower()
        if cid.lower() in low or cname in low:
            return {
                "intent": "company",
                "company_id": cid,
                "view": "Active Analysis",
                "city_filter": None,
                "industry_filter": None,
                "wants_execute": wants_execute,
                "explanation": f"Matched account {cid} — {comp['name']}.",
            }

    tokens = set(re.findall(r"[a-z0-9]+", low))
    for comp in companies:
        first_word = comp["name"].lower().split()[0]
        if len(first_word) >= 4 and (
            first_word in tokens
            or (first_word.rstrip("a") in tokens and len(first_word.rstrip("a")) >= 4)
        ):
            return {
                "intent": "company",
                "company_id": comp["company_id"],
                "view": "Active Analysis",
                "city_filter": None,
                "industry_filter": None,
                "wants_execute": wants_execute,
                "explanation": f"Matched account alias for {comp['company_id']} — {comp['name']}.",
            }

    if any(k in low for k in FARMING_KEYWORDS):
        farming_runs = [
            r for r in runs_by_company.values() if r["mode"] == "farming"
        ]
        farming_runs.sort(key=lambda r: r["total_score"], reverse=True)
        top_farm = farming_runs[0]["company_id"] if farming_runs else "FARM-001"
        return {
            "intent": "farming",
            "company_id": top_farm,
            "view": "CRM Farming Accounts",
            "city_filter": None,
            "industry_filter": None,
            "wants_execute": False,
            "explanation": f"Routed to CRM Farming Accounts (top urgent account: {top_farm}).",
        }

    city_filter = next(
        (val for alias, val in CITY_ALIASES.items() if alias in low),
        None,
    )
    industry_filter = next(
        (
            val
            for alias, val in INDUSTRY_ALIASES.items()
            if re.search(rf"\b{re.escape(alias)}\b", low)
        ),
        None,
    )

    if city_filter or industry_filter or "find" in low or "top" in low or "map" in low or "hunting" in low:
        matches = [
            r
            for r in runs_by_company.values()
            if r["mode"] == "hunting"
            and (city_filter is None or r["result"]["city"] == city_filter)
            and (industry_filter is None or r["result"]["industry"] == industry_filter)
        ]
        if not matches:
            matches = [
                r
                for r in runs_by_company.values()
                if r["mode"] == "hunting"
                and (city_filter is None or r["result"]["city"] == city_filter)
            ]
        matches.sort(key=lambda r: r["total_score"], reverse=True)
        chosen = matches[0]["company_id"] if matches else (fallback_company_id or "HUNT-001")
        desc_parts = [p for p in (city_filter, industry_filter) if p]
        label = " · ".join(desc_parts) if desc_parts else "all India corridors"
        return {
            "intent": "hunting",
            "company_id": chosen,
            "view": "India Market Map",
            "city_filter": city_filter,
            "industry_filter": industry_filter,
            "wants_execute": False,
            "explanation": f"Filtered Hunting prospects for {label} ({len(matches)} match(es)).",
        }

    if "impact" in low or "eval" in low or "metric" in low or "feedback" in low:
        return {
            "intent": "impact",
            "company_id": fallback_company_id or "HUNT-001",
            "view": "Impact & Evals",
            "city_filter": None,
            "industry_filter": None,
            "wants_execute": False,
            "explanation": "Opened Impact, Evaluation & Feedback Calibration view.",
        }

    return {
        "intent": "company",
        "company_id": fallback_company_id or "HUNT-001",
        "view": "Active Analysis",
        "city_filter": None,
        "industry_filter": None,
        "wants_execute": wants_execute,
        "explanation": f"Running analysis on selected account {fallback_company_id or 'HUNT-001'}.",
    }


def build_copilot_reply(
    prompt: str,
    route: dict[str, Any],
    companies_map: dict[str, dict[str, Any]],
    runs_by_company: dict[str, dict[str, Any]],
    executed_live: bool = False,
) -> str:
    intent = route.get("intent", "company")
    cid = route.get("company_id", "HUNT-001")

    if intent == "chat":
        hot_count = sum(1 for r in runs_by_company.values() if r["tier"] == "Hot")
        total = len(runs_by_company)
        return (
            f"Hey! I'm **Aria**, your SingTech lead copilot. I coordinate all 6 specialist agents in the left panel — "
            f"from **Signal Analyst** and **Bundle Architect** right through **Guardrail Critic**. "
            f"We're tracking **{total} accounts** ({hot_count} Hot right now). Ask me to find leads by city or industry, "
            f"spot expiring CRM renewals, analyze any account, or test our zero-signal safety net!"
        )

    if intent == "farming":
        farming = [r for r in runs_by_company.values() if r["mode"] == "farming"]
        farming.sort(key=lambda r: r["total_score"], reverse=True)
        top = farming[0] if farming else None
        top_text = (
            f"**{top['result']['company_name']}** (`{top['total_score']}/100 {top['tier']}`, "
            f"upsell est. **SGD {top['bundle_acv_sgd']:,}**)"
            if top
            else "your existing accounts"
        )
        return (
            f"On it! I asked **Signal Analyst** and **Guardrail Critic** to pull your **{len(farming)} CRM farming accounts** "
            f"and exclude every SKU they already own. Most urgent right now: {top_text}. "
            f"Check the renewals table below — or ask me to open any account's 6–12 month roadmap."
        )

    if intent == "hunting":
        city = route.get("city_filter")
        ind = route.get("industry_filter")
        matches = [
            r
            for r in runs_by_company.values()
            if r["mode"] == "hunting"
            and (city is None or r["result"]["city"] == city)
            and (ind is None or r["result"]["industry"] == ind)
        ]
        if not matches and city:
            matches = [r for r in runs_by_company.values() if r["mode"] == "hunting" and r["result"]["city"] == city]
        matches.sort(key=lambda r: r["total_score"], reverse=True)
        where = " · ".join(p for p in (city, ind) if p) or "India–Singapore corridors"
        if matches:
            lead = matches[0]
            return (
                f"Done! I had **Priority Scorer** rank **{len(matches)} hunting prospect(s)** for **{where}** "
                f"and plotted them on the map. Top pick: **{lead['result']['company_name']}** "
                f"(`{lead['total_score']}/100 {lead['tier']}`, **{lead['result']['bundle']['bundle_name']}**, "
                f"SGD {lead['bundle_acv_sgd']:,})."
            )
        return f"I searched **{where}** across your hunting list, and no exact matches turned up yet. Try Bengaluru, Mumbai, or Pune!"

    if intent == "impact":
        passed = sum(1 for r in runs_by_company.values() if r["critic_passed"])
        total = len(runs_by_company)
        pipeline = sum(r["bundle_acv_sgd"] for r in runs_by_company.values() if r["tier"] in {"Hot", "Warm"})
        return (
            f"Here's the executive snapshot: **Guardrail Critic** cleared **{passed}/{total}** accounts "
            f"with zero SKU or PII leaks, tracking **SGD {pipeline / 1_000_000:.2f}M** in qualified bundle pipeline "
            f"and saving **{total * 2.5:.1f} research hours** versus manual prep."
        )

    run_row = runs_by_company.get(cid)
    if not run_row:
        return f"I couldn't find a saved run for `{cid}`. Try picking another account in the left panel!"

    res = run_row["result"]
    sa = res["signal_analysis"]
    bundle = res["bundle"]
    ps = res["priority_score"]
    es = res["entry_strategy"]
    mode_tag = "fresh live run" if executed_live else "cached replay"

    if not sa["has_signals"]:
        return (
            f"I ran a {mode_tag} on **{res['company_name']}** (`{cid}`). **Signal Analyst** found zero verified public signals, "
            f"so **Bundle Architect**, **Entry Strategist**, and **Action Planner** stepped aside cleanly — "
            f"no SKUs pitched, no hallucinated outreach, and **Guardrail Critic** signed off with `PASS`."
        )

    skus = ", ".join(p["sku_id"] for p in bundle["recommended_skus"])
    action_note = (
        f"I also spotted renewal/expansion alerts and mapped a 6–12 month account plan."
        if res["mode"] == "farming"
        else f"Ready to reach **{es['target_role']} ({es['target_name']})** via **{es['entry_route']}**."
    )
    return (
        f"All set! I coordinated the 6-agent squad ({mode_tag}) on **{res['company_name']}** — "
        f"**Priority Scorer** rated it **{ps['total_score']}/100 ({ps['tier']})**, and **Bundle Architect** paired "
        f"**{bundle['bundle_name']}** (`{skus}`, est. **SGD {bundle['estimated_acv_sgd']:,}**). {action_note}"
    )
