# SingTech Automated Evaluation Report

- **Model(s):** `gemini-3.5-flash-lite`
- **Accounts Evaluated:** 14 (9 Hunting, 5 Farming)
- **Qualified Opportunities (Hot/Warm):** 12
- **Estimated Bundle Pipeline:** SGD 6,975,000
- **Guardrail Pass Rate:** 14/14 (100%) | **Self-Repair Retries:** 3
- **Estimated Research Hours Saved:** 35.0 hrs (vs. 2.5 hrs/account manual)

## 7-Point Evaluation Suite

| Evaluation Check | Status | Detail |
|---|---|---|
| 1. Pydantic Schema Validity | PASS | 14/14 valid (including `DraftEmail`, bullets & 6-stage trace) |
| 2. Zero Hallucinated Singtel SKUs | PASS | 0 invalid SKU(s) |
| 3. Zero Owned SKUs on Farming Accounts | PASS | 0 violation(s) |
| 4. Source URL Provenance (100%) | PASS | 0 unverified URL(s) |
| 5. Zero Personal PII Leaks (Regex) | PASS | 0 leak(s) |
| 6. Zero-Signal Fallback (`HUNT-008`) | PASS | `fallback=ok` (score `21`, tier `Disqualify`); `HUNT-009` `score=21`, `tier=Disqualify` |
| 7. Feedback Loop Calibration Delta | PASS | Verified `cal 5 -> 8 (delta=+3)` on `Won` outcome |

## Ranked Run Snapshot

| Rank | ID | Company | Mode | City | Score | Tier | Est. ACV | Guardrails |
|---:|---|---|---|---|---:|---|---:|---|
| 1 | `FARM-002` | Cortexa FinTech Holdings | farming | Bengaluru | 92 | Hot | SGD 685,000 | PASS |
| 2 | `FARM-003` | Trident Industrial Automation | farming | Pune | 86 | Hot | SGD 570,000 | PASS |
| 3 | `HUNT-003` | Sahyadri FinServe Capital | hunting | Mumbai | 85 | Hot | SGD 645,000 | PASS |
| 4 | `HUNT-005` | Narmada Enterprise Systems | hunting | Bengaluru | 84 | Hot | SGD 695,000 | PASS |
| 5 | `HUNT-004` | Kaveri Robotics & Mobility | hunting | Pune | 84 | Hot | SGD 640,000 | PASS |
| 6 | `FARM-001` | Bharati Global Logistics Pte | farming | Mumbai | 84 | Hot | SGD 365,000 | PASS |
| 7 | `FARM-004` | Apexa Cloud Commerce | farming | Bengaluru | 81 | Hot | SGD 495,000 | PASS |
| 8 | `HUNT-001` | VayuCloud Technologies | hunting | Bengaluru | 80 | Hot | SGD 635,000 | PASS |
| 9 | `HUNT-002` | Deccan Precision Logistics | hunting | Mumbai | 80 | Hot | SGD 610,000 | PASS |
| 10 | `FARM-005` | Zaveri Cross-Border Payments | farming | Mumbai | 79 | Hot | SGD 645,000 | PASS |
| 11 | `HUNT-006` | Konkan Maritime Freight | hunting | Mumbai | 70 | Warm | SGD 495,000 | PASS |
| 12 | `HUNT-007` | Peshwa AutoComponents Ltd | hunting | Pune | 66 | Warm | SGD 495,000 | PASS |
| 13 | `HUNT-009` | Maratha Regional Textiles | hunting | Pune | 21 | Disqualify | SGD 160,000 | PASS |
| 14 | `HUNT-008` | IndraSynth BioCompute | hunting | Bengaluru | 21 | Disqualify | SGD 0 | PASS |
