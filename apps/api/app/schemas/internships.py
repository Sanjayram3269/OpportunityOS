from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.schemas.opportunity import OpportunityRead
from app.schemas.preferences import Preferences
from app.schemas.profile import ProfileRead


class PreferenceEnvelope(BaseModel):
    profile_id: int | None
    preferences: Preferences
    defaults: Preferences


class IntelligenceRead(BaseModel):
    score: int = Field(ge=0, le=100)
    recommended: bool
    components: dict[str, int]
    exclusions: list[str]
    concerns: list[str]
    matched_skills: list[str]
    missing_requirements: list[str]
    normalized_monthly_inr: float | None
    explanation: str


class EvidenceRead(BaseModel):
    source: str
    type: str
    content: str
    recorded_at: datetime


class ApplicationSummary(BaseModel):
    id: int
    status: str
    resume_version_id: int | None = None


class InternshipRead(OpportunityRead):
    company_name: str
    company_website: str | None
    company_industry: str | None = None
    company_overview: str | None = None
    department: str | None = None
    subdepartment: str | None = None
    location: str | None = None
    country: str | None = None
    arrangement: str | None = None
    remote_scope: str | None = None
    eligible_countries: list[str] | None = None
    eligibility_status: str | None = None
    eligibility_text: str | None = None
    requirements: dict | None = None
    joining_month: str | None = None
    start_date: datetime | None = None
    end_date: datetime | None = None
    application_opens_at: datetime | None = None
    duration_weeks: float | None = None
    compensation_status: str | None = None
    compensation_min: Decimal | None = None
    compensation_max: Decimal | None = None
    compensation_currency: str | None = None
    compensation_frequency: str | None = None
    compensation_text: str | None = None
    compensation_verification: str | None = None
    source_name: str | None = None
    last_verified_at: datetime | None = None
    last_seen_at: datetime | None = None
    verification_status: str | None = None
    saved: bool
    archived: bool
    interesting: bool
    user_notes: str | None = None
    intelligence: IntelligenceRead
    priority_tier: int
    source_references: list[dict] = []
    evidence: list[EvidenceRead] | None = None
    application: ApplicationSummary | None = None


class InternshipResults(BaseModel):
    items: list[InternshipRead]
    total: int
    page: int
    page_size: int


class InternshipGroup(InternshipResults):
    key: str
    label: str


class InternshipDashboard(BaseModel):
    stats: dict[str, int]
    groups: list[InternshipGroup]
    owner: ProfileRead | None = None
    upcoming_deadlines: list[InternshipRead] = []
