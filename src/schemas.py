from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class ExtractedSignal(BaseModel):
    signal_id: str
    signal_type: str
    headline: str
    evidence_summary: str
    published_date: str
    source_url: str
    source_name: str
    relevance_score: int = Field(ge=1, le=10)


class SignalAnalysisOutput(BaseModel):
    has_signals: bool
    why_now: str
    why_now_points: list[str] = Field(default_factory=list)
    extracted_signals: list[ExtractedSignal] = Field(default_factory=list)
    contract_renewal_alert: str | None = None


class RecommendedProduct(BaseModel):
    sku_id: str
    name: str
    pillar: str
    rationale: str
    linked_signal_url: str
    typical_acv_sgd: int = Field(ge=0)


class BundleRecommendationOutput(BaseModel):
    bundle_name: str
    bundle_theme: str
    recommended_skus: list[RecommendedProduct] = Field(default_factory=list)
    estimated_acv_sgd: int = Field(ge=0)
    fit_summary: str


class EntryStrategyOutput(BaseModel):
    target_role: str
    target_name: str
    entry_route: Literal["Warm Intro", "Partner-Assisted", "Cold"]
    entry_rationale: str
    suggest_local_partner: bool
    local_partner_note: str
    market_brief_highlights: list[str] = Field(default_factory=list)


class RoadmapMilestone(BaseModel):
    horizon: str
    objective: str
    target_skus: list[str] = Field(default_factory=list)
    success_metric: str


class DraftEmail(BaseModel):
    subject: str
    salutation: str
    opening_hook: str
    value_points: list[str] = Field(default_factory=list)
    call_to_action: str
    sign_off: str


def format_email_plain(email: DraftEmail) -> str:
    sections: list[str] = [f"Subject: {email.subject.strip()}"]
    if email.salutation.strip():
        sections.append(email.salutation.strip())
    if email.opening_hook.strip():
        sections.append(email.opening_hook.strip())
    clean_bullets = [p.strip() for p in email.value_points if p.strip()]
    if clean_bullets:
        sections.append("\n".join(f"- {p}" for p in clean_bullets))
    if email.call_to_action.strip():
        sections.append(email.call_to_action.strip())
    if email.sign_off.strip():
        sections.append(email.sign_off.strip())
    return "\n\n".join(sections)


class ActionPlanOutput(BaseModel):
    next_best_action_who: str
    next_best_action_when: str
    opening_angle: str
    next_actions: list[str] = Field(default_factory=list)
    draft_email: DraftEmail
    cited_urls: list[str] = Field(default_factory=list)
    farming_alerts: list[str] = Field(default_factory=list)
    growth_roadmap: list[RoadmapMilestone] = Field(default_factory=list)
    account_roadmap_milestones: list[str] = Field(default_factory=list)


class CriticVerdict(BaseModel):
    passed: bool
    violations: list[str] = Field(default_factory=list)
    repair_instructions: str = ""


class ScoreBreakdown(BaseModel):
    signal_strength_recency: int = Field(ge=0, le=25)
    corridor_fit: int = Field(ge=0, le=20)
    bundle_acv_potential: int = Field(ge=0, le=20)
    renewal_urgency: int = Field(ge=0, le=15)
    entry_route_warmth: int = Field(ge=0, le=10)
    feedback_calibration: int = Field(ge=0, le=10)


class PriorityScore(BaseModel):
    total_score: int = Field(ge=0, le=100)
    tier: Literal["Hot", "Warm", "Nurture", "Disqualify"]
    breakdown: ScoreBreakdown


class ExecutionStep(BaseModel):
    agent_id: str
    agent_name: str
    kind: Literal["LLM", "Deterministic", "Deterministic + LLM"]
    status: Literal["idle", "running", "completed", "retrying", "skipped", "failed"]
    latency_ms: int = Field(ge=0)
    summary: str


class LeadIntelligenceResult(BaseModel):
    run_id: str
    company_id: str
    company_name: str
    mode: Literal["hunting", "farming"]
    city: str
    industry: str
    corridor_fit: str
    lat: float
    lon: float
    run_mode: Literal["live", "dry_run"]
    model_name: str
    signal_analysis: SignalAnalysisOutput
    bundle: BundleRecommendationOutput
    entry_strategy: EntryStrategyOutput
    priority_score: PriorityScore
    action_plan: ActionPlanOutput
    critic_verdict: CriticVerdict
    retries: int = Field(ge=0)
    total_latency_ms: int = Field(ge=0)
    execution_trace: list[ExecutionStep] = Field(default_factory=list)
    created_at: str
