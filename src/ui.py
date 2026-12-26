from __future__ import annotations

import base64
import html
import sys
import time
from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from data.seed_db import seed_database
from src.agents import get_model_name, has_api_key
from src.db import (
    DEFAULT_DB_PATH,
    get_catalog,
    get_latest_agent_runs,
    list_companies,
    list_market_briefs,
    list_sales_feedback,
    record_sales_feedback,
)
from src.orchestrator import PIPELINE_STAGES, SingTechAgent
from src.router import build_copilot_reply, route_prompt
from src.schemas import DraftEmail, format_email_plain
from src.tools import calculate_priority_score, get_catalog_map, get_company_context

LOGO_DARK_PATH = BASE_DIR / "assets" / "singtech_logo_dark.svg"
LOGO_FALLBACK_PATH = BASE_DIR / "assets" / "singtech_logo.svg"

QUICK_CHIPS = [
    ("Bengaluru AI Leads", "Find top Bengaluru SaaS & AI leads expanding to Singapore"),
    ("Expiring Renewals", "Show farming accounts with contracts expiring soon"),
    ("Draft VayuCloud", "Analyze VayuCloud Technologies and draft outreach"),
    ("Test Zero-Signal", "Test zero-signal guardrail on IndraSynth BioCompute"),
]

VIEW_OPTIONS = [
    "Active Analysis",
    "India Market Map",
    "CRM Farming Accounts",
    "Impact & Evals",
]

FRIENDLY_ROLES = {
    "signal_analyst": "Spots real buying triggers",
    "bundle_architect": "Builds eligible SKU bundles",
    "entry_strategist": "Picks buyer & warm route",
    "priority_scorer": "Scores 0-100 deterministically",
    "action_planner": "Writes emails & 6-12m plans",
    "guardrail_critic": "Checks SKUs, URLs & PII",
}

DARK_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Plus+Jakarta+Sans:wght@600;700;800&display=swap');

html, body, [class*="css"] {
    font-family: 'Inter', 'Plus Jakarta Sans', -apple-system, BlinkMacSystemFont, sans-serif;
    color: #F1F5F9;
}

.stApp {
    background-color: #0B0F19;
}

header[data-testid="stHeader"] {
    background: transparent !important;
}

footer {
    display: none;
}

section[data-testid="stSidebar"] {
    background-color: #0F1623 !important;
    border-right: 1px solid #1E293B !important;
    min-width: 292px !important;
    max-width: 318px !important;
}

section[data-testid="stSidebar"] > div:first-child {
    padding-top: 1.0rem !important;
}

.block-container {
    padding-top: 0.9rem !important;
    padding-bottom: 5.5rem !important;
    padding-left: 1.6rem !important;
    padding-right: 1.6rem !important;
    max-width: 1420px !important;
}

div.stButton > button[kind="primary"] {
    background-color: #E60012 !important;
    border: 1px solid #E60012 !important;
    color: #FFFFFF !important;
    font-weight: 600 !important;
    border-radius: 10px !important;
    transition: all 0.16s ease !important;
}

div.stButton > button[kind="primary"]:hover {
    background-color: #FF1F33 !important;
    border-color: #FF1F33 !important;
}

div.stButton > button[kind="secondary"] {
    background-color: #131B2E !important;
    border: 1px solid #263248 !important;
    color: #E2E8F0 !important;
    font-weight: 500 !important;
    border-radius: 10px !important;
    font-size: 0.82rem !important;
    padding: 0.42rem 0.72rem !important;
    transition: all 0.16s ease !important;
}

div.stButton > button[kind="secondary"]:hover {
    border-color: #E60012 !important;
    color: #FFFFFF !important;
    background-color: #1E1824 !important;
}

section[data-testid="stSidebar"] div.stButton > button {
    justify-content: flex-start !important;
    text-align: left !important;
}

div[data-testid="stBottom"] {
    background: linear-gradient(180deg, rgba(11, 15, 25, 0) 0%, #0B0F19 35%) !important;
    padding-top: 0.5rem !important;
}

div[data-testid="stChatInput"] {
    background-color: #131B2E !important;
    border: 1px solid #334155 !important;
    border-radius: 14px !important;
    box-shadow: 0 8px 28px rgba(0, 0, 0, 0.42) !important;
}

div[data-testid="stChatInput"]:focus-within {
    border-color: #E60012 !important;
    box-shadow: 0 0 0 2px rgba(230, 0, 18, 0.25), 0 8px 28px rgba(0, 0, 0, 0.45) !important;
}

.st-kpi-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 12px;
    margin-bottom: 14px;
}

.st-kpi-card {
    background: linear-gradient(160deg, #151E32 0%, #101726 100%);
    border: 1px solid #1E293B;
    border-radius: 14px;
    padding: 14px 18px;
    display: flex;
    flex-direction: column;
    gap: 3px;
}

.st-kpi-label {
    font-size: 0.7rem;
    font-weight: 700;
    color: #94A3B8;
    text-transform: uppercase;
    letter-spacing: 0.06em;
}

.st-kpi-val {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 1.72rem;
    font-weight: 800;
    color: #F8FAFC;
    line-height: 1.15;
}

.st-kpi-sub {
    font-size: 0.74rem;
    color: #64748B;
}

.st-aria-card {
    background: linear-gradient(135deg, #19172A 0%, #111827 65%, #1F1219 100%);
    border: 1px solid #2A324B;
    border-left: 3px solid #E60012;
    border-radius: 14px;
    padding: 13px 16px;
    margin-bottom: 14px;
    display: flex;
    align-items: flex-start;
    gap: 12px;
}

.st-aria-avatar {
    width: 36px;
    height: 36px;
    border-radius: 10px;
    background: linear-gradient(135deg, #E60012 0%, #991B1B 100%);
    color: #FFFFFF;
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-weight: 800;
    font-size: 0.95rem;
    display: flex;
    align-items: center;
    justify-content: center;
    flex-shrink: 0;
}

.st-aria-name {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 0.82rem;
    font-weight: 700;
    color: #F8FAFC;
    margin-bottom: 2px;
}

.st-aria-text {
    font-size: 0.86rem;
    color: #CBD5E1;
    line-height: 1.48;
}

.st-mode-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    padding: 4px 10px;
    border-radius: 999px;
    font-size: 0.72rem;
    font-weight: 600;
    margin-top: 6px;
    margin-bottom: 10px;
}

.st-mode-live {
    background: rgba(16, 185, 129, 0.14);
    color: #34D399;
    border: 1px solid rgba(16, 185, 129, 0.35);
}

.st-mode-demo {
    background: rgba(56, 189, 248, 0.14);
    color: #7DD3FC;
    border: 1px solid rgba(56, 189, 248, 0.35);
}

.st-card {
    background: #131B2E;
    border: 1px solid #1E293B;
    border-radius: 14px;
    padding: 18px;
    margin-bottom: 14px;
}

.st-card-title {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 0.92rem;
    font-weight: 700;
    color: #F8FAFC;
    margin-bottom: 10px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
}

.st-section-label {
    font-size: 0.68rem;
    font-weight: 700;
    color: #64748B;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin: 12px 0 6px 0;
}

.st-agent-stack {
    display: flex;
    flex-direction: column;
    gap: 7px;
    margin-top: 4px;
    margin-bottom: 10px;
}

.st-agent-card {
    background: #131B2E;
    border: 1px solid #1E293B;
    border-radius: 11px;
    padding: 9px 11px;
    transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.st-agent-running {
    border-color: #E60012;
    box-shadow: 0 0 0 2px rgba(230, 0, 18, 0.22);
}

.st-agent-completed {
    border-color: #263248;
}

.st-agent-retrying {
    border-color: #F59E0B;
    box-shadow: 0 0 0 2px rgba(245, 158, 11, 0.22);
}

.st-agent-skipped {
    background: #0F172A;
    opacity: 0.72;
}

.st-agent-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 6px;
}

.st-agent-name {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 0.78rem;
    font-weight: 700;
    color: #F1F5F9;
}

.st-agent-role {
    font-size: 0.68rem;
    color: #64748B;
    margin-top: 1px;
}

.st-agent-meta {
    display: flex;
    align-items: center;
    justify-content: space-between;
    margin-top: 5px;
}

.st-latency {
    font-size: 0.67rem;
    color: #94A3B8;
    font-variant-numeric: tabular-nums;
}

.st-agent-summary {
    font-size: 0.71rem;
    color: #CBD5E1;
    margin-top: 4px;
    line-height: 1.28;
}

.st-dot {
    width: 8px;
    height: 8px;
    border-radius: 50%;
    flex-shrink: 0;
    display: inline-block;
}

.st-dot-idle { background: #475569; }
.st-dot-completed { background: #10B981; }
.st-dot-skipped { background: #64748B; }
.st-dot-retrying { background: #F59E0B; animation: st-pulse 1.1s infinite; }
.st-dot-failed { background: #EF4444; }
.st-dot-running { background: #FF2A3B; animation: st-pulse 0.85s infinite; }

@keyframes st-pulse {
    0% { box-shadow: 0 0 0 0 rgba(255, 42, 59, 0.75); }
    70% { box-shadow: 0 0 0 7px rgba(255, 42, 59, 0); }
    100% { box-shadow: 0 0 0 0 rgba(255, 42, 59, 0); }
}

.st-pill {
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 0.67rem;
    font-weight: 700;
    letter-spacing: 0.02em;
    vertical-align: middle;
}

.st-pill-llm { background: rgba(230, 0, 18, 0.16); color: #FF6B77; border: 1px solid rgba(230, 0, 18, 0.35); }
.st-pill-det { background: rgba(148, 163, 184, 0.14); color: #CBD5E1; border: 1px solid #334155; }
.st-pill-hyb { background: rgba(245, 158, 11, 0.16); color: #FCD34D; border: 1px solid rgba(245, 158, 11, 0.35); }
.st-pill-hot { background: rgba(230, 0, 18, 0.22); color: #FF6B77; border: 1px solid rgba(230, 0, 18, 0.4); }
.st-pill-warm { background: rgba(245, 158, 11, 0.20); color: #FCD34D; border: 1px solid rgba(245, 158, 11, 0.38); }
.st-pill-nurture { background: rgba(56, 189, 248, 0.18); color: #7DD3FC; border: 1px solid rgba(56, 189, 248, 0.35); }
.st-pill-disqualify { background: rgba(100, 116, 139, 0.22); color: #94A3B8; border: 1px solid #334155; }
.st-pill-owned { background: rgba(16, 185, 129, 0.16); color: #34D399; border: 1px solid rgba(16, 185, 129, 0.35); margin: 2px; }
.st-pill-missing { background: rgba(30, 41, 59, 0.8); color: #94A3B8; border: 1px solid #334155; margin: 2px; }
.st-pill-rec { background: rgba(230, 0, 18, 0.18); color: #FF808A; border: 1px solid rgba(230, 0, 18, 0.45); margin: 2px; }

.st-pill-link {
    display: inline-block;
    background: #0F172A;
    border: 1px solid #334155;
    border-radius: 999px;
    padding: 3px 10px;
    font-size: 0.72rem;
    font-weight: 600;
    color: #60A5FA !important;
    text-decoration: none !important;
    margin: 3px 4px 0 0;
}

.st-pill-link:hover {
    border-color: #E60012;
    color: #FF6B77 !important;
}

.st-score-row {
    margin-bottom: 8px;
}

.st-score-meta {
    display: flex;
    justify-content: space-between;
    font-size: 0.76rem;
    color: #CBD5E1;
    margin-bottom: 3px;
}

.st-bar-track {
    width: 100%;
    height: 7px;
    background: #1E293B;
    border-radius: 999px;
    overflow: hidden;
}

.st-bar-fill {
    height: 100%;
    background: linear-gradient(90deg, #E60012 0%, #FF4D5A 100%);
    border-radius: 999px;
}

.st-email-shell {
    background: #131B2E;
    border: 1px solid #263248;
    border-radius: 14px;
    overflow: hidden;
    margin-bottom: 12px;
}

.st-email-header {
    background: #0F172A;
    border-bottom: 1px solid #1E293B;
    padding: 13px 16px;
}

.st-email-subject {
    font-family: 'Plus Jakarta Sans', sans-serif;
    font-size: 0.96rem;
    font-weight: 700;
    color: #F8FAFC;
    margin-bottom: 5px;
}

.st-email-body {
    padding: 16px;
    font-size: 0.88rem;
    line-height: 1.56;
    color: #E2E8F0;
}

.st-email-body p {
    margin: 0 0 11px 0;
}

.st-email-body ul {
    margin: 0 0 12px 0;
    padding-left: 20px;
}

.st-email-body li {
    margin-bottom: 5px;
}

.st-warn-banner {
    background: rgba(245, 158, 11, 0.12);
    border: 1px solid rgba(245, 158, 11, 0.35);
    border-left: 4px solid #F59E0B;
    border-radius: 10px;
    padding: 11px 14px;
    font-size: 0.83rem;
    color: #FDE68A;
    margin-bottom: 10px;
}

.st-sku-item {
    border: 1px solid #263248;
    border-radius: 10px;
    padding: 10px 12px;
    margin-bottom: 8px;
    background: #0F172A;
}

.st-bullet-list {
    margin: 0;
    padding-left: 18px;
    font-size: 0.86rem;
    line-height: 1.52;
    color: #CBD5E1;
}

.st-bullet-list li {
    margin-bottom: 6px;
}

@media (max-width: 1100px) {
    .st-kpi-grid {
        grid-template-columns: repeat(2, minmax(0, 1fr));
    }
}
</style>
"""


def _ensure_db() -> None:
    if not DEFAULT_DB_PATH.exists():
        seed_database(db_path=DEFAULT_DB_PATH, reset=False)


def _logo_img_tag() -> str:
    path = LOGO_DARK_PATH if LOGO_DARK_PATH.exists() else LOGO_FALLBACK_PATH
    if path.exists():
        encoded = base64.b64encode(path.read_bytes()).decode("ascii")
        return f'<img src="data:image/svg+xml;base64,{encoded}" alt="SingTech" style="height:40px;width:auto;display:block;"/>'
    return '<span style="font-weight:800;font-size:1.35rem;"><span style="color:#F8FAFC;">Sing</span><span style="color:#FF2A3B;">Tech</span></span>'


def _tier_pill_class(tier: str) -> str:
    return {
        "Hot": "st-pill-hot",
        "Warm": "st-pill-warm",
        "Nurture": "st-pill-nurture",
        "Disqualify": "st-pill-disqualify",
    }.get(tier, "st-pill-disqualify")


def _kind_pill_class(kind: str) -> str:
    if kind == "LLM":
        return "st-pill-llm"
    if kind == "Deterministic":
        return "st-pill-det"
    return "st-pill-hyb"


def _idle_stages() -> list[dict[str, Any]]:
    return [
        {
            "agent_id": aid,
            "agent_name": aname,
            "kind": kind,
            "status": "idle",
            "latency_ms": 0,
            "summary": "Standing by",
        }
        for aid, aname, kind in PIPELINE_STAGES
    ]


def _normalize_trace(trace: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {s.get("agent_id"): s for s in trace if isinstance(s, dict) and s.get("agent_id")}
    ordered: list[dict[str, Any]] = []
    for aid, aname, kind in PIPELINE_STAGES:
        if aid in by_id:
            ordered.append(by_id[aid])
        else:
            ordered.append(
                {
                    "agent_id": aid,
                    "agent_name": aname,
                    "kind": kind,
                    "status": "idle",
                    "latency_ms": 0,
                    "summary": "Standing by",
                }
            )
    return ordered


def _render_agent_stack(placeholder: st.delta_generator.DeltaGenerator, stages: list[dict[str, Any]]) -> None:
    cards: list[str] = []
    for s in stages:
        aid = str(s.get("agent_id", ""))
        status = s.get("status", "idle")
        kind = s.get("kind", "LLM")
        name = html.escape(str(s.get("agent_name", "")))
        role_hint = html.escape(FRIENDLY_ROLES.get(aid, ""))
        summary = html.escape(str(s.get("summary", "")))
        latency = int(s.get("latency_ms", 0))
        lat_label = f"{latency:,} ms" if latency > 0 else ("working..." if status == "running" else "—")
        card_cls = f"st-agent-card st-agent-{status}" if status in {"running", "completed", "retrying", "skipped"} else "st-agent-card"
        dot_cls = f"st-dot st-dot-{status}" if status in {"idle", "running", "completed", "retrying", "skipped", "failed"} else "st-dot st-dot-idle"
        pill_cls = _kind_pill_class(kind)
        kind_short = "Hybrid" if "Deterministic +" in kind else kind
        cards.append(
            f'<div class="{card_cls}">'
            f'  <div class="st-agent-head">'
            f'    <span class="st-agent-name">{name}</span>'
            f'    <span class="{dot_cls}" title="{html.escape(status)}"></span>'
            f'  </div>'
            f'  <div class="st-agent-role">{role_hint}</div>'
            f'  <div class="st-agent-meta">'
            f'    <span class="st-pill {pill_cls}">{html.escape(kind_short)}</span>'
            f'    <span class="st-latency">{lat_label}</span>'
            f'  </div>'
            f'  <div class="st-agent-summary">{summary}</div>'
            f'</div>'
        )
    placeholder.markdown(f'<div class="st-agent-stack">{"".join(cards)}</div>', unsafe_allow_html=True)


def _replay_stages(
    placeholder: st.delta_generator.DeltaGenerator,
    trace: list[dict[str, Any]],
    instant: bool,
) -> list[dict[str, Any]]:
    normalized = _normalize_trace(trace)
    if instant:
        _render_agent_stack(placeholder, normalized)
        return normalized
    current = _idle_stages()
    for idx, final_step in enumerate(normalized):
        current[idx] = {
            **final_step,
            "status": "skipped" if final_step["status"] == "skipped" else "running",
            "latency_ms": 0,
            "summary": "Stepping aside (no signals)" if final_step["status"] == "skipped" else "Working on this...",
        }
        _render_agent_stack(placeholder, current)
        time.sleep(0.24)
        current[idx] = final_step
        _render_agent_stack(placeholder, current)
    return current


def _inline_md_to_html(text: str) -> str:
    escaped = html.escape(text)
    out = []
    parts = escaped.split("**")
    for i, part in enumerate(parts):
        out.append(f"<b>{part}</b>" if i % 2 == 1 else part)
    joined = "".join(out)
    code_parts = joined.split("`")
    final = []
    for i, part in enumerate(code_parts):
        if i % 2 == 1:
            final.append(f'<code style="background:#0F172A;color:#F8FAFC;padding:1px 5px;border-radius:4px;font-size:0.8em;">{part}</code>')
        else:
            final.append(part)
    return "".join(final)


def _render_score_bars(breakdown: dict[str, int]) -> None:
    specs = [
        ("Signal Strength & Recency", "signal_strength_recency", 25),
        ("Corridor Fit (India–SG)", "corridor_fit", 20),
        ("Bundle ACV Potential", "bundle_acv_potential", 20),
        ("Renewal / Trigger Urgency", "renewal_urgency", 15),
        ("Entry Route Warmth", "entry_route_warmth", 10),
        ("Feedback Calibration", "feedback_calibration", 10),
    ]
    rows_html: list[str] = []
    for label, key, max_val in specs:
        val = int(breakdown.get(key, 0))
        pct = min(100, int(round((val / max_val) * 100))) if max_val > 0 else 0
        rows_html.append(
            f'<div class="st-score-row">'
            f'  <div class="st-score-meta"><span>{label}</span><span><b>{val}</b>/{max_val}</span></div>'
            f'  <div class="st-bar-track"><div class="st-bar-fill" style="width:{pct}%;"></div></div>'
            f'</div>'
        )
    st.markdown("".join(rows_html), unsafe_allow_html=True)


def _render_feedback_bar(company_id: str, run_id: str, key_prefix: str) -> None:
    st.markdown('<div class="st-section-label">Tell Aria how this lead went</div>', unsafe_allow_html=True)
    cols = st.columns(4)
    for col, outcome in zip(cols, ["Good Lead", "Bad Lead", "Won", "Lost"]):
        if col.button(outcome, key=f"{key_prefix}_{company_id}_{outcome}", width="stretch"):
            record_sales_feedback(
                company_id=company_id,
                outcome=outcome,
                run_id=run_id,
                notes="Logged via SingTech Command Center",
                db_path=DEFAULT_DB_PATH,
            )
            st.session_state["messages"].append(
                {
                    "role": "assistant",
                    "content": f"Thanks! I logged **{outcome}** for `{company_id}` — **Priority Scorer** just recalibrated your future rankings.",
                }
            )
            st.toast(f"Saved '{outcome}' for {company_id}")
            st.rerun()


def _extract_draft_email(action_plan: dict[str, Any]) -> DraftEmail:
    de = action_plan.get("draft_email")
    if isinstance(de, dict):
        return DraftEmail.model_validate(de)
    return DraftEmail(
        subject=str(action_plan.get("email_subject", "Singtel Enterprise Outreach")),
        salutation="Dear Executive,",
        opening_hook=str(action_plan.get("opening_angle", "")),
        value_points=[],
        call_to_action="Would you be open to a brief architecture call?",
        sign_off="Best regards,\nSingtel Enterprise Sales Team",
    )


def _render_active_analysis(
    run_row: dict[str, Any],
    catalog: list[dict[str, Any]],
    briefs: dict[str, dict[str, Any]],
) -> None:
    res = run_row["result"]
    cid = res["company_id"]
    ctx = get_company_context(cid, db_path=DEFAULT_DB_PATH)
    ps = res["priority_score"]
    sa = res["signal_analysis"]
    bundle = res["bundle"]
    es = res["entry_strategy"]
    ap = res["action_plan"]
    cv = res["critic_verdict"]

    tier_cls = _tier_pill_class(ps["tier"])
    mode_label = "FARMING · CRM ACCOUNT" if res["mode"] == "farming" else "HUNTING · NEW PROSPECT"
    critic_badge = (
        '<span class="st-pill st-pill-owned">Guardrails PASS</span>'
        if cv["passed"]
        else '<span class="st-pill st-pill-hot">Guardrails FAIL</span>'
    )

    left_col, right_col = st.columns([1.15, 1.0], gap="medium")

    with left_col:
        st.markdown(
            f'<div class="st-card">'
            f'  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:12px;">'
            f'    <div>'
            f'      <div style="font-size:0.71rem;font-weight:700;color:#94A3B8;letter-spacing:0.06em;">{html.escape(cid)} · {mode_label}</div>'
            f'      <div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:1.42rem;font-weight:800;color:#F8FAFC;margin:2px 0;">{html.escape(res["company_name"])}</div>'
            f'      <div style="font-size:0.83rem;color:#94A3B8;">{html.escape(res["city"])} · {html.escape(res["industry"])} · Corridor: <b style="color:#E2E8F0;">{html.escape(res["corridor_fit"])}</b></div>'
            f'    </div>'
            f'    <div style="text-align:right;min-width:118px;">'
            f'      <div style="font-family:\'Plus Jakarta Sans\',sans-serif;font-size:2.05rem;font-weight:800;color:#F8FAFC;line-height:1;">{ps["total_score"]}<span style="font-size:0.92rem;color:#64748B;font-weight:600;">/100</span></div>'
            f'      <div style="margin-top:6px;"><span class="st-pill {tier_cls}">{html.escape(ps["tier"])}</span> {critic_badge}</div>'
            f'    </div>'
            f'  </div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        with st.container(border=True):
            st.markdown("**Priority Score Breakdown (Deterministic 0–100 Rubric)**")
            _render_score_bars(ps["breakdown"])

        if not sa["has_signals"]:
            st.markdown(
                '<div class="st-warn-banner"><b>No verified signal found.</b> '
                'Outreach and product pitching are automatically suppressed by SingTech guardrails until a verified public trigger appears.</div>',
                unsafe_allow_html=True,
            )
        else:
            why_points = sa.get("why_now_points") or [sa["why_now"]]
            bullets_html = "".join(f"<li>{html.escape(p)}</li>" for p in why_points)
            links_html = "".join(
                f'<a class="st-pill-link" href="{html.escape(s["source_url"])}" target="_blank">'
                f'{html.escape(s["source_name"])} ({html.escape(s["published_date"])}) ↗</a>'
                for s in sa.get("extracted_signals", [])
            )
            st.markdown(
                f'<div class="st-card">'
                f'  <div class="st-card-title"><span>Why Now</span><span class="st-pill st-pill-llm">{len(sa.get("extracted_signals", []))} verified signal(s)</span></div>'
                f'  <ul class="st-bullet-list">{bullets_html}</ul>'
                f'  <div style="margin-top:10px;">{links_html}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )

        if bundle["recommended_skus"]:
            sku_cards = "".join(
                f'<div class="st-sku-item">'
                f'  <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;">'
                f'    <div><span class="st-pill st-pill-rec">{html.escape(p["sku_id"])}</span> '
                f'    <b style="font-size:0.85rem;color:#F1F5F9;">{html.escape(p["name"])}</b></div>'
                f'    <span style="font-size:0.78rem;font-weight:700;color:#F8FAFC;">SGD {int(p["typical_acv_sgd"]):,}</span>'
                f'  </div>'
                f'  <div style="font-size:0.78rem;color:#94A3B8;margin-top:4px;">'
                f'    <span class="st-pill st-pill-det">{html.escape(p["pillar"])}</span> {html.escape(p["rationale"])}'
                f'  </div>'
                f'</div>'
                for p in bundle["recommended_skus"]
            )
            st.markdown(
                f'<div class="st-card">'
                f'  <div class="st-card-title">'
                f'    <span>Recommended Bundle — {html.escape(bundle["bundle_name"])}</span>'
                f'    <span style="color:#FF4D5A;font-weight:800;">SGD {int(bundle["estimated_acv_sgd"]):,}</span>'
                f'  </div>'
                f'  <div style="font-size:0.79rem;color:#94A3B8;margin-bottom:10px;">{html.escape(bundle["bundle_theme"])}</div>'
                f'  {sku_cards}'
                f'</div>',
                unsafe_allow_html=True,
            )

        partner_badge = (
            '<span class="st-pill st-pill-hyb">Local Partner Suggested (Optional)</span>'
            if es["suggest_local_partner"]
            else '<span class="st-pill st-pill-det">Direct Singtel Delivery</span>'
        )
        route_cls = "st-pill-owned" if es["entry_route"] == "Warm Intro" else ("st-pill-warm" if es["entry_route"] == "Partner-Assisted" else "st-pill-det")
        st.markdown(
            f'<div class="st-card">'
            f'  <div class="st-card-title"><span>Who to Contact &amp; Entry Route</span>{partner_badge}</div>'
            f'  <div style="margin-bottom:8px;">'
            f'    <span class="st-pill st-pill-llm">{html.escape(es["target_role"])}</span> '
            f'    <b style="color:#F8FAFC;">{html.escape(es["target_name"])}</b> &nbsp;·&nbsp; '
            f'    <span class="st-pill {route_cls}">{html.escape(es["entry_route"])}</span>'
            f'  </div>'
            f'  <div style="font-size:0.83rem;color:#CBD5E1;">{html.escape(es["entry_rationale"])}</div>'
            f'  <div style="font-size:0.74rem;color:#94A3B8;margin-top:6px;">{html.escape(es["local_partner_note"])}</div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        brief = briefs.get(res["city"], {})
        if brief:
            with st.expander(f"{res['city']} Market Brief (DPDP/PDPA, Competitors & Buying Norms)"):
                st.markdown(f"- **Regulatory Alignment:** {brief['regulatory_alignment']}")
                st.markdown(f"- **Data Localization:** {brief['data_localization_norms']}")
                st.markdown(f"- **Local Competitors:** {brief['local_competitors']}")
                st.markdown(f"- **Enterprise Buying Norms:** {brief['buying_norms']}")
                st.markdown(f"- **Singtel Differentiators:** {brief['singtel_differentiators']}")

        if res["mode"] == "farming":
            for alert in ap.get("farming_alerts", []):
                st.markdown(f'<div class="st-warn-banner">{html.escape(alert)}</div>', unsafe_allow_html=True)

            owned_set = set(ctx["owned_skus"])
            rec_set = {p["sku_id"] for p in bundle["recommended_skus"]}
            owned_tags = "".join(
                f'<span class="st-pill st-pill-owned">{html.escape(h["sku_id"])} · {html.escape(h["sku_name"])}</span>'
                for h in ctx["holdings"]
            ) or '<span style="font-size:0.8rem;color:#64748B;">None</span>'
            missing_tags = "".join(
                f'<span class="st-pill {"st-pill-rec" if c["sku_id"] in rec_set else "st-pill-missing"}">'
                f'{html.escape(c["sku_id"])} · {html.escape(c["name"])}'
                f'{" ★" if c["sku_id"] in rec_set else ""}</span>'
                for c in catalog
                if c["sku_id"] not in owned_set
            )
            st.markdown(
                f'<div class="st-card">'
                f'  <div class="st-card-title"><span>Owns vs. Missing Capabilities (★ = Recommended Upsell)</span></div>'
                f'  <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">'
                f'    <div><div class="st-section-label">Owned ({len(owned_set)})</div>{owned_tags}</div>'
                f'    <div><div class="st-section-label">Missing / Eligible ({len(catalog) - len(owned_set)})</div>{missing_tags}</div>'
                f'  </div>'
                f'</div>',
                unsafe_allow_html=True,
            )

            milestones = ap.get("account_roadmap_milestones", [])
            if milestones:
                m_html = "".join(f"<li>{html.escape(m)}</li>" for m in milestones)
                st.markdown(
                    f'<div class="st-card">'
                    f'  <div class="st-card-title"><span>6–12 Month Account Growth Roadmap</span></div>'
                    f'  <ul class="st-bullet-list">{m_html}</ul>'
                    f'</div>',
                    unsafe_allow_html=True,
                )

    with right_col:
        draft = _extract_draft_email(ap)
        plain_email = format_email_plain(draft)
        val_bullets = "".join(f"<li>{html.escape(v)}</li>" for v in draft.value_points)
        sign_off_html = html.escape(draft.sign_off).replace("\n", "<br/>")
        st.markdown(
            f'<div class="st-email-shell">'
            f'  <div class="st-email-header">'
            f'    <div style="font-size:0.68rem;font-weight:700;color:#94A3B8;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:4px;">Draft Executive Outreach</div>'
            f'    <div class="st-email-subject">{html.escape(draft.subject)}</div>'
            f'    <div style="font-size:0.78rem;color:#94A3B8;">To: <span class="st-pill st-pill-det">{html.escape(es["target_role"])}</span> {html.escape(es["target_name"])}</div>'
            f'  </div>'
            f'  <div class="st-email-body">'
            f'    <p>{html.escape(draft.salutation)}</p>'
            f'    <p>{html.escape(draft.opening_hook)}</p>'
            f'    {"<ul>" + val_bullets + "</ul>" if val_bullets else ""}'
            f'    <p>{html.escape(draft.call_to_action)}</p>'
            f'    <p style="margin-bottom:0;color:#94A3B8;">{sign_off_html}</p>'
            f'  </div>'
            f'</div>',
            unsafe_allow_html=True,
        )

        with st.expander("Copy Plain-Text Email"):
            st.code(plain_email, language=None)

        actions = ap.get("next_actions") or [ap["opening_angle"]]
        actions_html = "".join(f"<li>{html.escape(a)}</li>" for a in actions)
        st.markdown(
            f'<div class="st-card">'
            f'  <div class="st-card-title"><span>Next Best Actions</span><span class="st-pill st-pill-hot">{html.escape(ap["next_best_action_when"])}</span></div>'
            f'  <ul class="st-bullet-list">{actions_html}</ul>'
            f'</div>',
            unsafe_allow_html=True,
        )

        with st.container(border=True):
            _render_feedback_bar(cid, res["run_id"], "active_fb")
            recalc = calculate_priority_score(
                signals=ctx["signals"],
                company=ctx["company"],
                bundle_skus=[p["sku_id"] for p in bundle["recommended_skus"]],
                entry_route=es["entry_route"],
                holdings=ctx["holdings"],
                feedback_stats=ctx["feedback_stats"],
                catalog_map=get_catalog_map(db_path=DEFAULT_DB_PATH),
            )
            st.caption(
                f"Run Mode: {res['run_mode']} · Model: {res['model_name']} · "
                f"Retries: {res['retries']} · Latency: {res['total_latency_ms']:,} ms · "
                f"Calibrated Score: {recalc.total_score}/100 (calibration {recalc.breakdown.feedback_calibration}/10)"
            )


def _render_market_map(
    runs: list[dict[str, Any]],
    default_city: str | None,
    default_industry: str | None,
) -> None:
    hunting_runs = [r for r in runs if r["mode"] == "hunting"]
    all_cities = sorted({r["result"]["city"] for r in hunting_runs})
    all_industries = sorted({r["result"]["industry"] for r in hunting_runs})

    f1, f2 = st.columns(2)
    sel_cities = f1.multiselect(
        "Filter by City",
        options=all_cities,
        default=[default_city] if default_city in all_cities else all_cities,
    )
    sel_industries = f2.multiselect(
        "Filter by Industry",
        options=all_industries,
        default=[default_industry] if default_industry in all_industries else all_industries,
    )
    filtered = [
        r
        for r in hunting_runs
        if r["result"]["city"] in sel_cities and r["result"]["industry"] in sel_industries
    ]
    filtered.sort(key=lambda r: r["total_score"], reverse=True)

    c_map, c_tbl = st.columns([1.2, 1.0], gap="medium")
    with c_map:
        if filtered:
            map_df = pd.DataFrame(
                [
                    {
                        "Company": r["result"]["company_name"],
                        "City": r["result"]["city"],
                        "Industry": r["result"]["industry"],
                        "Score": r["total_score"],
                        "Tier": r["tier"],
                        "Est. ACV (SGD)": r["bundle_acv_sgd"],
                        "Bundle": r["result"]["bundle"]["bundle_name"],
                        "lat": r["result"]["lat"],
                        "lon": r["result"]["lon"],
                    }
                    for r in filtered
                ]
            )
            fig = px.scatter_map(
                map_df,
                lat="lat",
                lon="lon",
                color="Tier",
                size=[max(12, s) for s in map_df["Score"]],
                hover_name="Company",
                hover_data={
                    "City": True,
                    "Industry": True,
                    "Score": True,
                    "Est. ACV (SGD)": ":,",
                    "Bundle": True,
                    "lat": False,
                    "lon": False,
                },
                color_discrete_map={
                    "Hot": "#FF2A3B",
                    "Warm": "#F59E0B",
                    "Nurture": "#38BDF8",
                    "Disqualify": "#94A3B8",
                },
                zoom=4.6,
                center={"lat": 16.5, "lon": 75.5},
                height=440,
                map_style="carto-darkmatter",
            )
            fig.update_layout(
                margin={"r": 0, "t": 0, "l": 0, "b": 0},
                paper_bgcolor="rgba(0,0,0,0)",
                font_color="#E2E8F0",
            )
            st.plotly_chart(fig, width="stretch")
        else:
            st.info("No hunting prospects match the current filters.")

    with c_tbl:
        st.markdown("**Top-10 Ranked Hunting Prospects**")
        top10 = filtered[:10]
        if top10:
            df = pd.DataFrame(
                [
                    {
                        "Rank": i + 1,
                        "ID": r["company_id"],
                        "Company": r["result"]["company_name"],
                        "City": r["result"]["city"],
                        "Score": r["total_score"],
                        "Tier": r["tier"],
                        "ACV (SGD)": f"{r['bundle_acv_sgd']:,}",
                    }
                    for i, r in enumerate(top10)
                ]
            )
            st.dataframe(df, width="stretch", hide_index=True)

            pick_id = st.selectbox(
                "Load Lead into Active Analysis",
                options=[r["company_id"] for r in top10],
                format_func=lambda cid: f"{cid} — {next(x['result']['company_name'] for x in top10 if x['company_id'] == cid)}",
            )
            if st.button("Open Active Analysis", type="primary", width="stretch"):
                st.session_state["active_company_id"] = pick_id
                st.session_state["active_view"] = "Active Analysis"
                st.session_state["live_stages"] = _normalize_trace(
                    next(x["trace"] for x in top10 if x["company_id"] == pick_id)
                )
                st.rerun()


def _render_farming_accounts(
    runs: list[dict[str, Any]],
    catalog: list[dict[str, Any]],
) -> None:
    farming_runs = [r for r in runs if r["mode"] == "farming"]
    farming_runs.sort(key=lambda r: r["total_score"], reverse=True)
    rows: list[dict[str, Any]] = []
    for r in farming_runs:
        ctx = get_company_context(r["company_id"], db_path=DEFAULT_DB_PATH)
        min_exp = min((h["days_to_expiry"] for h in ctx["holdings"]), default=999)
        renewal_flag = f"DUE IN {min_exp}d" if min_exp <= 90 else f"{min_exp}d"
        owned = ", ".join(ctx["owned_skus"])
        upsell = ", ".join(p["sku_id"] for p in r["result"]["bundle"]["recommended_skus"])
        rows.append(
            {
                "ID": r["company_id"],
                "Account": r["result"]["company_name"],
                "City": r["result"]["city"],
                "Score": r["total_score"],
                "Tier": r["tier"],
                "Renewal Alert": renewal_flag,
                "Owned SKUs": owned,
                "Recommended Upsell": upsell,
                "Missing Slots": len(catalog) - len(ctx["owned_skus"]),
                "Upsell ACV (SGD)": f"{r['bundle_acv_sgd']:,}",
            }
        )
    st.markdown("**Existing CRM Accounts — Renewal Alerts & Whitespace Summary**")
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    pick = st.selectbox(
        "Select CRM Account to Inspect",
        options=[r["company_id"] for r in farming_runs],
        format_func=lambda cid: f"{cid} — {next(x['result']['company_name'] for x in farming_runs if x['company_id'] == cid)}",
    )
    if st.button("Open Account Plan", type="primary"):
        st.session_state["active_company_id"] = pick
        st.session_state["active_view"] = "Active Analysis"
        st.session_state["live_stages"] = _normalize_trace(
            next(x["trace"] for x in farming_runs if x["company_id"] == pick)
        )
        st.rerun()


def _render_impact_evals(runs: list[dict[str, Any]]) -> None:
    qualified = [r for r in runs if r["tier"] in {"Hot", "Warm"}]
    pipeline_sgd = sum(r["bundle_acv_sgd"] for r in qualified)
    hours_saved = len(runs) * 2.5
    pass_rate = (sum(1 for r in runs if r["critic_passed"]) / len(runs)) * 100.0 if runs else 0.0
    total_retries = sum(r["retries"] for r in runs)

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Qualified Opportunities", len(qualified))
    k2.metric("Bundle Pipeline (SGD)", f"SGD {pipeline_sgd:,}")
    k3.metric("Research Hours Saved", f"{hours_saved:.1f} hrs", "vs. 2.5 hrs/account manual")
    k4.metric("Guardrail Pass Rate", f"{pass_rate:.0f}%", f"{total_retries} self-repair retry(s)")

    c1, c2 = st.columns(2)
    with c1:
        tier_df = pd.DataFrame([{"Tier": r["tier"]} for r in runs]).groupby("Tier", as_index=False).size().rename(columns={"size": "Accounts"})
        fig_t = px.bar(
            tier_df,
            x="Tier",
            y="Accounts",
            color="Tier",
            color_discrete_map={"Hot": "#FF2A3B", "Warm": "#F59E0B", "Nurture": "#38BDF8", "Disqualify": "#64748B"},
            height=290,
            title="Accounts by Priority Tier",
            template="plotly_dark",
        )
        fig_t.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(19,27,46,0.6)")
        st.plotly_chart(fig_t, width="stretch")
    with c2:
        city_df = (
            pd.DataFrame([{"City": r["result"]["city"], "Pipeline SGD": r["bundle_acv_sgd"]} for r in qualified])
            .groupby("City", as_index=False)["Pipeline SGD"]
            .sum()
        )
        fig_c = px.bar(
            city_df,
            x="City",
            y="Pipeline SGD",
            color="City",
            color_discrete_sequence=["#E60012", "#38BDF8", "#94A3B8"],
            height=290,
            title="Qualified Pipeline by City (SGD)",
            template="plotly_dark",
        )
        fig_c.update_layout(paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(19,27,46,0.6)")
        st.plotly_chart(fig_c, width="stretch")

    st.markdown("**Sales Feedback Calibration Log**")
    fb_rows = list_sales_feedback(db_path=DEFAULT_DB_PATH)
    if fb_rows:
        st.dataframe(
            pd.DataFrame(fb_rows)[["created_at", "company_id", "company_name", "city", "industry", "outcome"]],
            width="stretch",
            hide_index=True,
        )
    else:
        st.info("No feedback logged yet. Use the Good Lead / Bad Lead / Won / Lost buttons on any Active Analysis card.")


def main() -> None:
    st.set_page_config(
        page_title="SingTech — Enterprise Sales AI",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(DARK_CSS, unsafe_allow_html=True)

    _ensure_db()
    companies = list_companies(db_path=DEFAULT_DB_PATH)
    companies_map = {c["company_id"]: c for c in companies}
    runs = get_latest_agent_runs(db_path=DEFAULT_DB_PATH)
    runs_by_company = {r["company_id"]: r for r in runs}
    catalog = get_catalog(db_path=DEFAULT_DB_PATH)
    briefs = {b["city"]: b for b in list_market_briefs(db_path=DEFAULT_DB_PATH)}
    api_ready = has_api_key()

    if not runs:
        agent = SingTechAgent(db_path=DEFAULT_DB_PATH, dry_run=True)
        agent.run_all(persist=True)
        runs = get_latest_agent_runs(db_path=DEFAULT_DB_PATH)
        runs_by_company = {r["company_id"]: r for r in runs}

    if "active_company_id" not in st.session_state or st.session_state["active_company_id"] not in runs_by_company:
        top_hunting = sorted([r for r in runs if r["mode"] == "hunting"], key=lambda r: r["total_score"], reverse=True)
        st.session_state["active_company_id"] = top_hunting[0]["company_id"] if top_hunting else runs[0]["company_id"]
    if "active_view" not in st.session_state:
        st.session_state["active_view"] = "Active Analysis"
    if "live_stages" not in st.session_state:
        st.session_state["live_stages"] = _normalize_trace(runs_by_company[st.session_state["active_company_id"]]["trace"])
    if "messages" not in st.session_state:
        hot_c = sum(1 for r in runs if r["tier"] == "Hot")
        active_name = companies_map[st.session_state["active_company_id"]]["name"]
        st.session_state["messages"] = [
            {
                "role": "assistant",
                "content": (
                    f"Hi! I'm **Aria**, your SingTech lead copilot. I've got all 6 specialist agents ready in the left panel "
                    f"and **{hot_c} Hot leads** queued up for you — starting with **{active_name}**. "
                    f"Ask me anything below to hunt, farm, or test our guardrails!"
                ),
            }
        ]

    with st.sidebar:
        st.markdown(_logo_img_tag(), unsafe_allow_html=True)
        mode_cls = "st-mode-live" if api_ready else "st-mode-demo"
        mode_text = f"Live · {get_model_name()}" if api_ready else "Cached SQLite Demo"
        st.markdown(f'<span class="st-mode-pill {mode_cls}">{html.escape(mode_text)}</span>', unsafe_allow_html=True)

        st.markdown('<div class="st-section-label">Workspace</div>', unsafe_allow_html=True)
        for idx, opt in enumerate(VIEW_OPTIONS):
            is_active = opt == st.session_state["active_view"]
            if st.button(
                opt,
                key=f"nav_{idx}",
                type="primary" if is_active else "secondary",
                width="stretch",
            ):
                if not is_active:
                    st.session_state["active_view"] = opt
                    st.rerun()

        st.markdown('<div class="st-section-label">Aria\'s Agent Squad (Live)</div>', unsafe_allow_html=True)
        agent_stack_placeholder = st.empty()
        _render_agent_stack(agent_stack_placeholder, st.session_state["live_stages"])

        with st.expander("Run Controls", expanded=False):
            selected_cid = st.selectbox(
                "Target Account",
                options=[c["company_id"] for c in companies],
                index=[c["company_id"] for c in companies].index(st.session_state["active_company_id"]),
                format_func=lambda cid: f"{cid} · {companies_map[cid]['name']}",
            )
            exec_mode_label = st.selectbox(
                "Execution Mode",
                options=["Cached Replay ($0)", "Live Gemini"] if api_ready else ["Cached Replay ($0)"],
            )
            instant_replay = st.checkbox("Instant Replay", value=False)
            sidebar_run = st.button("Run Selected Account", type="primary", width="stretch")

    hot_count = sum(1 for r in runs if r["tier"] == "Hot")
    warm_count = sum(1 for r in runs if r["tier"] == "Warm")
    disq_count = sum(1 for r in runs if r["tier"] == "Disqualify")
    hunting_count = sum(1 for c in companies if c["mode"] == "hunting")
    farming_count = sum(1 for c in companies if c["mode"] == "farming")
    qualified_count = hot_count + warm_count
    qualified_pipeline = sum(r["bundle_acv_sgd"] for r in runs if r["tier"] in {"Hot", "Warm"})
    passed_count = sum(1 for r in runs if r["critic_passed"])
    pass_rate = (passed_count / len(runs)) * 100.0 if runs else 0.0

    st.markdown(
        f'<div class="st-kpi-grid">'
        f'  <div class="st-kpi-card">'
        f'    <span class="st-kpi-label">Companies Indexed</span>'
        f'    <span class="st-kpi-val">{len(companies)}</span>'
        f'    <span class="st-kpi-sub">{hunting_count} Hunting · {farming_count} Farming</span>'
        f'  </div>'
        f'  <div class="st-kpi-card">'
        f'    <span class="st-kpi-label">Hot Leads</span>'
        f'    <span class="st-kpi-val" style="color:#FF4D5A;">{hot_count}</span>'
        f'    <span class="st-kpi-sub">{warm_count} Warm · {disq_count} Disqualified</span>'
        f'  </div>'
        f'  <div class="st-kpi-card">'
        f'    <span class="st-kpi-label">Bundle Pipeline</span>'
        f'    <span class="st-kpi-val">SGD {qualified_pipeline / 1_000_000:.2f}M</span>'
        f'    <span class="st-kpi-sub">{qualified_count} qualified opportunities</span>'
        f'  </div>'
        f'  <div class="st-kpi-card">'
        f'    <span class="st-kpi-label">Guardrail Pass</span>'
        f'    <span class="st-kpi-val" style="color:#34D399;">{pass_rate:.0f}%</span>'
        f'    <span class="st-kpi-sub">{passed_count}/{len(runs)} zero SKU/PII leaks</span>'
        f'  </div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    chat_input_val = st.chat_input(
        "Ask Aria — e.g. 'Find Bengaluru AI leads', 'Analyze VayuCloud', or 'Show expiring renewals'..."
    )

    queued_chip_prompt = st.session_state.pop("pending_chip_prompt", None)
    incoming_prompt: str | None = None
    force_company_run = False
    if chat_input_val and chat_input_val.strip():
        incoming_prompt = chat_input_val.strip()
    elif queued_chip_prompt:
        incoming_prompt = queued_chip_prompt
    elif sidebar_run:
        force_company_run = True

    if incoming_prompt is not None or force_company_run:
        display_user = incoming_prompt if incoming_prompt is not None else f"Run full pipeline on {companies_map[selected_cid]['name']}"
        st.session_state["messages"].append({"role": "user", "content": display_user})

        if force_company_run:
            route = {
                "intent": "company",
                "company_id": selected_cid,
                "view": "Active Analysis",
                "city_filter": None,
                "industry_filter": None,
                "wants_execute": True,
                "explanation": f"Loaded {selected_cid} — {companies_map[selected_cid]['name']}.",
            }
        else:
            route = route_prompt(incoming_prompt or "", companies, runs_by_company, fallback_company_id=selected_cid)

        executed_live = False
        if route["intent"] != "chat":
            target_cid = route["company_id"]
            st.session_state["active_company_id"] = target_cid
            if route.get("view"):
                st.session_state["active_view"] = route["view"]
            st.session_state["map_city_filter"] = route["city_filter"]
            st.session_state["map_industry_filter"] = route["industry_filter"]

            run_live = exec_mode_label == "Live Gemini" and api_ready and (route["intent"] == "company" or force_company_run)
            if run_live:
                live_state = _idle_stages()
                idx_map = {aid: i for i, (aid, _, _) in enumerate(PIPELINE_STAGES)}

                def _on_step(event: dict[str, Any]) -> None:
                    i = idx_map.get(event["agent_id"])
                    if i is not None:
                        live_state[i] = event
                        _render_agent_stack(agent_stack_placeholder, live_state)

                agent = SingTechAgent(db_path=DEFAULT_DB_PATH, dry_run=False, model_name=get_model_name())
                agent.run_for_company(target_cid, persist=True, on_step=_on_step)
                st.session_state["live_stages"] = list(live_state)
                runs = get_latest_agent_runs(db_path=DEFAULT_DB_PATH)
                runs_by_company = {r["company_id"]: r for r in runs}
                executed_live = True
            else:
                cached_trace = runs_by_company[target_cid]["trace"]
                st.session_state["live_stages"] = _replay_stages(agent_stack_placeholder, cached_trace, instant=instant_replay)

        reply = build_copilot_reply(
            prompt=display_user,
            route=route,
            companies_map=companies_map,
            runs_by_company=runs_by_company,
            executed_live=executed_live,
        )
        st.session_state["messages"].append({"role": "assistant", "content": reply})

    latest_assistant = next(
        (m["content"] for m in reversed(st.session_state["messages"]) if m["role"] == "assistant"),
        "",
    )
    st.markdown(
        f'<div class="st-aria-card">'
        f'  <div class="st-aria-avatar">A</div>'
        f'  <div>'
        f'    <div class="st-aria-name">Aria · Lead Copilot &nbsp;<span class="st-pill st-pill-llm">Orchestrator</span></div>'
        f'    <div class="st-aria-text">{_inline_md_to_html(latest_assistant)}</div>'
        f'  </div>'
        f'</div>',
        unsafe_allow_html=True,
    )

    if len(st.session_state["messages"]) > 1:
        with st.expander(f"Chat History ({len(st.session_state['messages'])})", expanded=False):
            for msg in st.session_state["messages"]:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

    current_view = st.session_state["active_view"]
    if current_view == "Active Analysis":
        _render_active_analysis(
            runs_by_company[st.session_state["active_company_id"]],
            catalog,
            briefs,
        )
    elif current_view == "India Market Map":
        _render_market_map(
            runs,
            st.session_state.get("map_city_filter"),
            st.session_state.get("map_industry_filter"),
        )
    elif current_view == "CRM Farming Accounts":
        _render_farming_accounts(runs, catalog)
    else:
        _render_impact_evals(runs)

    st.markdown('<div class="st-section-label">Quick Prompts for Aria</div>', unsafe_allow_html=True)
    chip_cols = st.columns(4)
    for idx, (col, (chip_label, chip_prompt)) in enumerate(zip(chip_cols, QUICK_CHIPS)):
        if col.button(chip_label, key=f"chip_{idx}", width="stretch"):
            st.session_state["pending_chip_prompt"] = chip_prompt
            st.rerun()


if __name__ == "__main__":
    main()
