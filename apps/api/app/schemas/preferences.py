"""Validated, versioned internship preferences; defaults come from the owner's brief."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


TAXONOMY = {
    "Software Engineering": ["Software Development", "Full-Stack Development", "Frontend Development", "Backend Development", "Mobile App Development", "Web Development", "API Development", "Platform Engineering", "Developer Tools", "Systems Programming"],
    "Artificial Intelligence and Machine Learning": ["Artificial Intelligence", "Machine Learning", "Deep Learning", "Generative AI", "LLM Engineering", "AI Agents", "Natural Language Processing", "Computer Vision", "Multimodal AI", "MLOps", "Applied AI Research"],
    "Data and Analytics": ["Data Science", "Data Engineering", "Data Analytics", "Business Intelligence", "Big Data", "Data Visualization", "Statistical Modeling", "Database Engineering"],
    "Cybersecurity": ["Cybersecurity", "Application Security", "Cloud Security", "Network Security", "Penetration Testing", "Security Engineering", "Threat Intelligence", "Digital Forensics", "Security Operations", "Vulnerability Research"],
    "Cloud and DevOps": ["Cloud Engineering", "AWS", "Microsoft Azure", "Google Cloud", "DevOps", "Site Reliability Engineering", "Infrastructure Engineering", "Kubernetes", "Docker and Containerization", "CI/CD Engineering", "Distributed Systems"],
    "Electronics and Embedded Systems": ["Embedded Systems", "Internet of Things", "Firmware Development", "VLSI", "Digital Design", "FPGA", "Robotics", "Hardware Engineering", "Semiconductor Engineering", "Computer Architecture", "Signal Processing"],
    "Research and Development": ["Computer Science Research", "AI Research", "Systems Research", "Cybersecurity Research", "Electronics Research", "Quantum Computing", "Applied Mathematics", "Scientific Computing", "Research Engineering"],
    "Product and Technology": ["Product Management", "Technical Product Management", "Product Engineering", "Technical Program Management", "Developer Relations", "Technical Consulting", "Solutions Engineering"],
    "Design": ["UI/UX Design", "Product Design", "Interaction Design", "Graphic Design", "Visual Design"],
    "Business and Operations": ["Business Development", "Strategy", "Operations", "Startup Operations", "Founder’s Office", "Market Research", "Growth", "Sales", "Marketing", "Finance"],
    "Other": ["Technical Writing", "Technical Support", "Quality Assurance", "Software Testing", "Automation Testing", "Other / Custom Department"],
}


class PriorityRule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(pattern=r"^[a-z0-9_-]{1,60}$")
    label: str = Field(min_length=1, max_length=120)
    months: list[str] = Field(default_factory=list, max_length=24)
    arrangements: list[Literal["REMOTE", "ONSITE", "HYBRID", "UNKNOWN"]] = Field(default_factory=list)
    cities: list[str] = Field(default_factory=list, max_length=30)
    country: str | None = Field(default=None, max_length=80)
    require_remote_eligibility: bool = False
    domestic_onsite_or_eligible_remote: bool = False


def default_rules() -> list[PriorityRule]:
    def r(key, label, months, arrangements, **kwargs):
        return PriorityRule(key=key, label=label, months=months, arrangements=arrangements, **kwargs)
    return [
        r("dec-chennai", "Chennai — December 2026 Offline", ["2026-12"], ["ONSITE"], cities=["Chennai"]),
        r("dec-remote", "Worldwide Remote — December 2026", ["2026-12"], ["REMOTE"], require_remote_eligibility=True),
        r("jan-onsite", "January 2027 — Indian On-site", ["2027-01"], ["ONSITE", "HYBRID"], country="India"),
        r("jan-remote", "January 2027 — Remote", ["2027-01"], ["REMOTE"], require_remote_eligibility=True),
        r("spring", "February–April 2027", ["2027-02", "2027-03", "2027-04"], [], domestic_onsite_or_eligible_remote=True),
        r("summer-india", "Summer 2027 — Anywhere in India", ["2027-05", "2027-06", "2027-07", "2027-08"], ["ONSITE", "HYBRID"], country="India"),
        r("summer-remote", "Summer 2027 — Worldwide Remote", ["2027-05", "2027-06", "2027-07", "2027-08"], ["REMOTE"], require_remote_eligibility=True),
    ]


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    version: int = 1
    opportunity_types: list[str] = Field(default_factory=lambda: ["INTERNSHIP", "RESEARCH_INTERNSHIP"], max_length=20)
    departments: list[str] = Field(default_factory=lambda: list(TAXONOMY)[:7], max_length=100)
    subdepartments: list[str] = Field(default_factory=list, max_length=150)
    custom_interests: list[str] = Field(default_factory=list, max_length=50)
    department_priorities: list[str] = Field(default_factory=list, max_length=100)
    payment: Literal["PAID_ONLY", "PAID_PREFERRED", "ANY"] = "PAID_ONLY"
    exclude_unpaid: bool = True
    minimum_monthly_inr: float = Field(default=10000, ge=0, le=1e9, allow_inf_nan=False)
    allow_unknown_compensation: bool = False
    residence_country: str = Field(default="India", min_length=1, max_length=80)
    worldwide_discovery: bool = True
    allow_international_onsite: bool = True
    require_verified_remote_eligibility: bool = True
    preferred_cities: list[str] = Field(default_factory=lambda: ["Chennai", "Bengaluru", "Hyderabad", "Mumbai", "Pune", "Delhi NCR", "Gurugram", "Noida"], max_length=50)
    preferred_countries: list[str] = Field(default_factory=list, max_length=100)
    arrangements: list[str] = Field(default_factory=lambda: ["REMOTE", "HYBRID", "ONSITE"], max_length=10)
    joining_months: list[str] = Field(default_factory=lambda: ["2026-12"] + [f"2027-{m:02}" for m in range(1, 9)], max_length=36)
    allow_unknown_joining: bool = True
    min_duration_weeks: float | None = Field(default=8, ge=0, le=104)
    max_duration_weeks: float | None = Field(default=26, ge=0, le=104)
    allow_unknown_duration: bool = True
    work_preferences: list[str] = Field(default_factory=list, max_length=20)
    skills: list[str] = Field(default_factory=list, max_length=100)
    degree: str | None = Field(default=None, max_length=100)
    graduation_year: int | None = Field(default=None, ge=2020, le=2050)
    cgpa: float | None = Field(default=None, ge=0, le=10)
    education_level: str | None = Field(default=None, max_length=100)
    work_authorization: list[str] = Field(default_factory=list, max_length=100)
    preferred_companies: list[str] = Field(default_factory=list, max_length=100)
    excluded_companies: list[str] = Field(default_factory=list, max_length=100)
    preferred_industries: list[str] = Field(default_factory=list, max_length=100)
    excluded_industries: list[str] = Field(default_factory=list, max_length=100)
    priority_rules: list[PriorityRule] = Field(default_factory=default_rules, max_length=20)
    # Explicit user-supplied conversion rates only. No guessed FX rates.
    currency_rates_to_inr: dict[str, float] = Field(default_factory=lambda: {"INR": 1})
    hours_per_week: float | None = Field(default=None, gt=0, le=168)
    greenhouse_boards: list[str] = Field(default_factory=lambda: ["stripe", "rubrik"], max_length=20)
    official_career_urls: list[str] = Field(default_factory=lambda: ["https://www.alehar.com/about/careers/tech-intern", "https://www.amazon.jobs/en-gb/jobs/10498163/support-engineer-intern-2027"], max_length=30)
    saved_searches: list[dict[str, str]] = Field(default_factory=list, max_length=30)

    @model_validator(mode="after")
    def validate_configuration(self):
        import re
        import math
        for month in self.joining_months + [m for r in self.priority_rules for m in r.months]:
            if not re.fullmatch(r"20\d{2}-(0[1-9]|1[0-2])", month):
                raise ValueError("Joining months must use YYYY-MM")
        if self.min_duration_weeks is not None and self.max_duration_weeks is not None and self.min_duration_weeks > self.max_duration_weeks:
            raise ValueError("Minimum duration cannot exceed maximum")
        if len({r.key for r in self.priority_rules}) != len(self.priority_rules):
            raise ValueError("Priority rule keys must be unique")
        if any(not re.fullmatch(r"[a-zA-Z0-9_-]{1,80}", b) for b in self.greenhouse_boards):
            raise ValueError("Invalid Greenhouse board token")
        from app.discovery.adapters.official_pages import validate_page
        for url in self.official_career_urls:
            validate_page(url)
        if any(not re.fullmatch(r"[A-Z]{3}", c) or not math.isfinite(v) or v <= 0 for c, v in self.currency_rates_to_inr.items()):
            raise ValueError("Exchange rates must be finite positive amounts keyed by ISO currency")
        if self.currency_rates_to_inr.get("INR", 1) != 1:
            raise ValueError("INR conversion rate must be 1")
        for value in self.model_dump().values():
            if isinstance(value, list) and any(isinstance(s, str) and len(s) > 300 for s in value):
                raise ValueError("Preference values must be at most 300 characters")
        return self
