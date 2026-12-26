<p align="center">
  <img src="assets/singtech_logo.svg" alt="SingTech — Enterprise Sales AI" width="280"/>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/Gemini-3.5%20Flash--Lite-E60012?style=flat-square&logo=google&logoColor=white" alt="Gemini 3.5 Flash-Lite"/>
  <img src="https://img.shields.io/badge/Pydantic-v2-E92063?style=flat-square&logo=pydantic&logoColor=white" alt="Pydantic v2"/>
  <img src="https://img.shields.io/badge/SQLite-Embedded%20DB-003B57?style=flat-square&logo=sqlite&logoColor=white" alt="SQLite"/>
  <img src="https://img.shields.io/badge/Streamlit-Command%20Center-FF4B4B?style=flat-square&logo=streamlit&logoColor=white" alt="Streamlit"/>
</p>

<p align="center">
  <b>Live Interactive Demo:</b> <a href="#local-quickstart">[Add Streamlit Community Cloud URL]</a>
</p>

---

**SingTech** is a standalone, single-page multi-agent B2B telecom sales intelligence **Command Center** built for **Singtel's Enterprise Sales Team** (excluding Call Assist). It pairs deterministic Python compliance, SQL filtering, and scoring with structured Gemini (`google-genai`) subagents across the **India–Singapore enterprise corridor** (Bengaluru, Mumbai, Pune).

### Business Problem & Strategic Framing
- **Hunting:** Discover and rank high-intent Indian enterprises expanding into Singapore/SEA and MNCs operating dual India–Singapore hubs using verified public signals.
- **Farming:** Detect contracts expiring within 90 days, new site expansions, and capability white space inside existing CRM accounts **without pitching already-owned Singtel services**.
- **Proactive Bundle Selling:** Map verified buying signals directly to cohesive 2–3 product Singtel enterprise bundles across all 6 pillars (*Connectivity, 5G & IoT, Cloud & Data Centres, AI, Security, Managed & IT Services*) with structured executive outreach.

---

## Visual Walkthrough

> Drop captured screenshots/GIFs into `docs/images/` using the paths below to populate this walkthrough directly on GitHub.

| Command Center & Live 6-Stage Agent Strip | India Market Map & Ranked Prospects |
|---|---|
| `docs/images/command_center.png` | `docs/images/market_map.png` |
| ![SingTech Command Center](docs/images/command_center.png) | ![India Market Map](docs/images/market_map.png) |

| CRM Farming Account View | Interactive Demo Walkthrough (GIF) |
|---|---|
| `docs/images/farming_view.png` | `docs/images/demo.gif` |
| ![CRM Farming View](docs/images/farming_view.png) | ![SingTech Demo GIF](docs/images/demo.gif) |

---

## Architecture (6-Stage Hybrid Pipeline)

```mermaid
flowchart TD
    DB[(SQLite: data/singtech.db)] --> ROUTER[Intent Router\nsrc/router.py]
    ROUTER --> S1[1. Signal Analyst\nLLM]
    S1 -->|Zero signals| SC[Short-Circuit\n'No verified signal found']
    S1 -->|Verified signals| S2[2. Bundle Architect\nLLM · eligible SKUs only]
    DB -->|SQL owned-SKU exclusion| S2
    S2 --> S3[3. Entry Strategist\nLLM · role & route]
    S3 --> S4[4. Priority Scorer\nDeterministic 0-100 rubric]
    S4 --> S5[5. Action & Account Planner\nLLM · DraftEmail + roadmap]
    S5 --> S6[6. Guardrail Critic\nDeterministic + LLM audit]
    SC --> S6
    S6 -->|Fail, retries <= 2| S2
    S6 -->|Pass| PERSIST[(agent_runs & 6-stage trace)]
    PERSIST --> UI[Streamlit Command Center\nstreamlit_app.py]
    UI -->|Good Lead / Bad Lead / Won / Lost| FB[(sales_feedback)]
    FB --> S4
```

See [docs/architecture.md](docs/architecture.md) for the exact 6-stage topology, scoring rubric weights, feedback calibration math, and PDPA/DPDP compliance rules.

---

## Latest Evaluation Results (`evals/run_evals.py`)

Executed live against **`gemini-3.5-flash-lite`** across all 14 seeded enterprise accounts (9 Hunting, 5 Farming) with `data/singtech.db` pre-populated for zero-key demo replay:

- **Qualified Opportunities (Hot/Warm):** `12 / 14`
- **Estimated Bundle Pipeline:** `SGD 6,975,000`
- **Guardrail Critic Pass Rate:** `14 / 14 (100%)`
- **Estimated Research Hours Saved:** `35.0 hrs` (vs. 2.5 hrs/account manual)

| Evaluation Check | Status | Detail |
|---|---|---|
| 1. Pydantic Schema Validity | **PASS** | 14/14 valid (`DraftEmail`, bullets & 6-stage trace) |
| 2. Zero Hallucinated Singtel SKUs | **PASS** | 0 invalid SKU(s) |
| 3. Zero Owned SKUs on Farming Accounts | **PASS** | 0 violation(s) |
| 4. Source URL Provenance (100%) | **PASS** | 0 unverified URL(s) |
| 5. Zero Personal PII Leaks (Regex) | **PASS** | 0 leak(s) |
| 6. Zero-Signal Fallback (`HUNT-008`) | **PASS** | `fallback=ok`; `HUNT-009` score=21, tier=`Disqualify` |
| 7. Feedback Loop Calibration Delta | **PASS** | `cal 5 -> 8 (delta=+3)` on `Won` outcome |

---

## Zero-Clone Sample Outputs

Inspect real persisted outputs directly on GitHub without cloning or running code:

- [Architecture & Guardrail Spec (`docs/architecture.md`)](docs/architecture.md)
- [Top Hunting Lead Card (`docs/sample_outputs/hunting_lead_card.md`)](docs/sample_outputs/hunting_lead_card.md) — `HUNT-003` Sahyadri FinServe Capital (85/100 Hot, Quantum-Safe bundle, formatted email & 6-stage trace)
- [CRM Farming Account Plan (`docs/sample_outputs/farming_account_plan.md`)](docs/sample_outputs/farming_account_plan.md) — `FARM-002` Cortexa FinTech Holdings (92/100 Hot, <90d renewal alert, owns-vs-missing matrix, 6–12m roadmap)
- [Zero-Signal Guardrail Proof (`docs/sample_outputs/zero_signal_guardrail.md`)](docs/sample_outputs/zero_signal_guardrail.md) — `HUNT-008` IndraSynth BioCompute (`"No verified signal found"`, suppressed outreach)
- [Full Evaluation Report (`docs/sample_outputs/eval_report.md`)](docs/sample_outputs/eval_report.md) — 7/7 checks and ranked snapshot of all 14 accounts

---

## Local Quickstart

```bash
pip install -r requirements.txt
copy .env.example .env
python data/seed_db.py --reset
python src/cli.py --run-all --dry-run
streamlit run streamlit_app.py
python evals/run_evals.py --live --model gemini-3.5-flash-lite --delay 1.0
```

> `data/singtech.db` contains **100% synthetic demo data** and pre-computed `agent_runs`, so `streamlit run streamlit_app.py` works immediately on Streamlit Community Cloud without an API key (`$0` Cached Replay mode). Set `GEMINI_API_KEY` in `.env` (default `GEMINI_MODEL=gemini-3.5-flash-lite`) to enable live execution.
