# SingTech Architecture & Guardrail Specification

SingTech separates **deterministic compliance, SQL querying, and scoring** from **structured Gemini (`google-genai`) reasoning** so every enterprise sales recommendation is auditable, reproducible, and hallucination-resistant.

---

## 1. Six-Stage Agent Topology

| Stage | `agent_id` | Agent Name | Execution Type | Responsibility |
|---:|---|---|---|---|
| 1 | `signal_analyst` | Signal Analyst | `LLM` | Extracts verified buying triggers from SQLite `raw_signals` + CRM contract expiry dates into scannable `why_now_points` with exact `source_url` provenance. Short-circuits if zero signals exist. |
| 2 | `bundle_architect` | Bundle Architect | `LLM` | Maps verified signals to a cohesive 2–3 product Singtel enterprise bundle using **only** `query_eligible_catalog(company_id)` output (owned SKUs are excluded at SQL level). |
| 3 | `entry_strategist` | Entry Strategist | `LLM` | Selects public executive buyer role (`CIO`, `CISO`, `Head of IT`, `VP Infrastructure`), entry route (`Warm Intro`, `Partner-Assisted`, `Cold`), optional local delivery partner flag, and local Market Brief highlights. |
| 4 | `priority_scorer` | Priority Scorer | `Deterministic` | Computes reproducible `0–100` priority score and tier (`Hot`, `Warm`, `Nurture`, `Disqualify`) in Python without LLM math. |
| 5 | `action_planner` | Action & Account Planner | `LLM` | Produces structured `DraftEmail` (`subject`, `salutation`, `opening_hook`, bulleted `value_points`, `call_to_action`, `sign_off`), `next_actions`, farming alerts, and 6–12 month growth roadmap milestones. |
| 6 | `guardrail_critic` | Guardrail Critic | `Deterministic + LLM` | Runs deterministic validators first (SKU existence, zero owned-SKU overlap, 100% URL provenance, zero-signal integrity, PII regex, anti-discount & anti-consumer-mobile policies). If clean, runs a semantic LLM coherence check. Triggers up to 2 self-repair retries of Stages 2–5 on failure. |

---

## 2. Deterministic 0–100 Priority Scoring Rubric

Implemented in `src/tools.py` (`calculate_priority_score`):

| Component | Weight | Scoring Rule |
|---|---:|---|
| Signal Strength & Recency | `0–25` | `0` if zero signals. Otherwise weighted by signal `strength` (1–10) × recency multiplier (`<=30d: 1.0`, `<=90d: 0.8`, `<=180d: 0.55`, `>180d: 0.25`) plus multi-signal depth bonus. |
| Corridor Fit (India–SG) | `0–20` | `mnc_india_sg = 20`, `india_to_sea = 17`, `domestic_only = 4`. |
| Bundle ACV Potential | `0–20` | Catalog-summed ACV (SGD): `>=650k = 20`, `>=450k = 16`, `>=250k = 12`, `>0 = 7`, `0 = 0`. |
| Renewal / Trigger Urgency | `0–15` | Farming expiry `<=90d = 15`, expansion signal `= 11`, expiry `91–180d = 9`, baseline farming `= 6`. Hunting high-intent recent signal `<=60d = 10`, recent `<=90d = 6`, older/none `= 0`. |
| Entry Route Warmth | `0–10` | `Warm Intro = 10`, `Partner-Assisted = 7`, `Cold = 4`. |
| Feedback Calibration | `0–10` | Baseline `5`. Deterministically adjusted from `sales_feedback` outcomes (`Won` `+3` company / `+1` segment, `Good Lead` `+2` / `+1`, `Lost` `-3` / `-1`, `Bad Lead` `-2` / `-1`), clamped to `[0, 10]`. |

**Tiers:**
- **Hot:** `75–100`
- **Warm:** `50–74`
- **Nurture:** `25–49`
- **Disqualify:** `< 25` (zero-signal Hunting accounts are strictly capped below `25`).

---

## 3. Compliance & Enterprise Guardrails

Executed by `validate_output_guardrails()` in `src/tools.py` on every run and verified by `evals/run_evals.py`:

1. **SKU Catalog Integrity:** Every SKU in `bundle.recommended_skus` and `growth_roadmap[*].target_skus` must exist in `singtel_catalog`.
2. **Zero Already-Owned Recommendations:** SQLite `query_eligible_catalog()` filters out `customer_holdings` SKUs before the LLM sees the catalog, and the Critic double-checks zero overlap on all Farming accounts.
3. **100% Source URL Provenance:** Every `source_url`, `linked_signal_url`, and `cited_url` must exactly match a URL stored in `raw_signals` for that company.
4. **Zero-Signal Fallback:** When no verified public signals exist (`HUNT-008`), the orchestrator short-circuits Stages 2, 3, and 5 as `skipped`, outputs `"No verified signal found"`, and suppresses SKU pitching and outreach.
5. **PDPA / DPDP & PII Protection:** Regex checks scan all output fields (including `format_email_plain(draft_email)`) to block personal email addresses and phone numbers.
6. **Commercial Policy Controls:** Blocks price-discounting language (`discount`, `price cut`, `cheaper`, `rebate`, `waive fee`, `% off`) and consumer mobile plans (`prepaid`, `family plan`, `gomo`, `sim-only`).

---

## 4. Natural-Language Intent Routing & Real-Time Telemetry

- `src/router.py` deterministically routes natural-language Command Center prompts to single-company analysis, filtered Hunting map queries (Bengaluru, Mumbai, Pune × Logistics, Manufacturing, FinTech/BFSI, Enterprise SaaS/IT), CRM Farming renewal views, or zero-signal guardrail demos.
- `SingTechAgent.run_for_company(..., on_step=callback)` emits structured 6-stage telemetry events persisted inside `agent_runs.trace_json`, powering both live execution updates and `$0` cached replays in Streamlit.
