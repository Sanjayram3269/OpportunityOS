"""Conservative extraction and explainable matching. No network or invented facts."""
from __future__ import annotations

import html
import re
from datetime import datetime, timezone

from app.schemas.preferences import Preferences, TAXONOMY
from app.matching.normalizer import extract_skills_from_text, normalize_skill


def plain(value: str | None) -> str:
    return re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", html.unescape(value or ""))).strip()


def classify(title: str, source_type: str | None = None) -> str:
    if re.search(r"\bintern(?:ship)?s?\b", title, re.I):
        return "RESEARCH_INTERNSHIP" if re.search(r"\bresearch\b", title, re.I) else "INTERNSHIP"
    return source_type or "OTHER"


def department(title: str) -> tuple[str | None, str | None]:
    # Role title determines primary department; company AI boilerplate is never used.
    aliases = [
        (r"\b(?:machine learning|deep learning|llm|ai engineer|ai research|ai agents|generative ai|genai|mlops|computer vision|ml engineer|nlp)\b", "Artificial Intelligence and Machine Learning"),
        (r"\b(?:security|cybersecurity|penetration|forensics)\b", "Cybersecurity"),
        (r"\b(?:data science|data scientist|data engineer|data analyst|analytics|business intelligence)\b", "Data and Analytics"),
        (r"\b(?:embedded|firmware|vlsi|fpga|robotics|hardware|semiconductor|signal processing)\b", "Electronics and Embedded Systems"),
        (r"\b(?:devops|cloud|sre|infrastructure|site reliability)\b", "Cloud and DevOps"),
        (r"\b(?:research|quantum|scientific)\b", "Research and Development"),
        (r"\b(?:product manage|program manage|developer relations|solutions engineer)\w*\b", "Product and Technology"),
        (r"\b(?:design|ux|ui)\b", "Design"),
        (r"\b(?:business|operations|finance|marketing|sales|growth|founder)\b", "Business and Operations"),
        (r"\b(?:software|developer|frontend|front.end|backend|back.end|full.stack|web|platform|programming)\b", "Software Engineering"),
        (r"\b(?:support|quality|testing|technical writ)\w*\b", "Other"),
    ]
    for pattern, name in aliases:
        if re.search(pattern, title, re.I):
            sub = next((s for s in TAXONOMY[name] if s.casefold() in title.casefold()), None)
            role_aliases = [
                (r"front.end", "Frontend Development"), (r"back.end", "Backend Development"),
                (r"full.stack", "Full-Stack Development"), (r"mobile", "Mobile App Development"),
                (r"software", "Software Development"), (r"\bweb\b", "Web Development"),
                (r"data engineer", "Data Engineering"), (r"data scientist", "Data Science"),
                (r"data analyst", "Data Analytics"), (r"ml engineer", "Machine Learning"),
                (r"llm", "LLM Engineering"), (r"genai", "Generative AI"),
                (r"nlp", "Natural Language Processing"), (r"security engineer", "Security Engineering"),
                (r"cloud engineer", "Cloud Engineering"), (r"embedded", "Embedded Systems"),
                (r"hardware", "Hardware Engineering"), (r"product manager", "Product Management"),
            ]
            if sub is None:
                sub = next((label for pattern, label in role_aliases if label in TAXONOMY[name] and re.search(pattern, title, re.I)), None)
            return name, sub
    return None, None


MONTHS = {m.lower(): i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"], 1)}


def extract(item) -> dict:
    text = plain(item.description)
    title = plain(item.normalized_title)
    meta = item.metadata or {}
    location = item.normalized_location
    lower_location = (location or "").lower()
    arrangement = "REMOTE" if meta.get("remote") or item.source_name in {"remotive", "himalayas"} or "remote" in lower_location else "HYBRID" if "hybrid" in lower_location else "ONSITE" if location else "UNKNOWN"
    country = "India" if re.search(r"\b(?:india|chennai|bengaluru|bangalore|hyderabad|mumbai|pune|delhi|gurugram|noida|coimbatore|kochi)\b", lower_location) else None
    if not country:
        for pattern, name in [(r"united states|\busa?\b|new york|san francisco|seattle|boston|austin", "United States"), (r"canada|toronto|vancouver|montreal", "Canada"), (r"united kingdom|\buk\b|london", "United Kingdom"), (r"singapore", "Singapore"), (r"germany|berlin|munich", "Germany"), (r"ireland|dublin", "Ireland"), (r"australia|sydney|melbourne", "Australia")]:
            if re.search(pattern, lower_location):
                country = name
                break
    remote_scope = "UNKNOWN"
    countries = []
    # A generic 'remote' or empty restriction is never evidence of worldwide eligibility.
    if arrangement == "REMOTE":
        if re.search(r"\b(?:worldwide|anywhere in the world|all countries|global remote)\b", lower_location):
            remote_scope = "WORLDWIDE"
        elif country:
            remote_scope = "COUNTRY_RESTRICTED"
            countries = [country]
        elif lower_location and lower_location not in {"remote", "flexible"}:
            remote_scope = "COUNTRY_RESTRICTED"
            countries = [country or location]
    if isinstance(meta.get("eligible_countries"), str):
        countries = [c.strip() for c in meta["eligible_countries"].split(",") if c.strip()]
        remote_scope = "COUNTRY_RESTRICTED" if countries else "UNKNOWN"
    restriction = re.search(r"(?:must (?:be based|reside|be located)|applicants? (?:based|residing)|remote (?:only )?(?:within|in))\s+(?:in\s+)?(India|United States|USA|US|Canada|United Kingdom|UK|Germany|Singapore)\b", text, re.I)
    if arrangement == "REMOTE" and restriction:
        restricted = {"us": "United States", "usa": "United States", "uk": "United Kingdom"}.get(restriction[1].lower(), restriction[1].title())
        countries = [restricted]
        remote_scope = "COUNTRY_RESTRICTED"
    dept, sub = department(title)
    result = dict(type=classify(title, item.opportunity_type), department=dept, subdepartment=sub,
                  location=location, country=country, arrangement=arrangement, remote_scope=remote_scope,
                  eligible_countries=countries, eligibility_status="UNKNOWN", source_name=item.source_name,
                  compensation_status="UNKNOWN", compensation_verification="UNKNOWN",
                  last_seen_at=datetime.now(timezone.utc), verification_status="SOURCE_FETCHED")
    # Joining is only extracted from explicit start phrases or title, never deadline/publication.
    month_pattern = r"(" + "|".join(MONTHS) + r"|jan|feb|mar|apr|jun|jul|aug|sep|oct|nov|dec)\s+(20\d{2})"
    hit = re.search(month_pattern, title, re.I) or re.search(r"(?:start(?:ing|s)?|join(?:ing)?|onboarding)(?:\s+(?:date|in|from|on|:))*\s*" + month_pattern, text, re.I)
    if hit:
        month = next(v for k, v in MONTHS.items() if k.startswith(hit[1].lower()))
        result["joining_month"] = f"{hit[2]}-{month:02}"
    elif re.search(r"\bsummer\s+2027\b", title, re.I):
        # Season is preserved separately; no invented precise start month.
        result["requirements"] = {"season": "SUMMER_2027"}
    for field, prefix in [("start_date", r"(?:start|joining)\s+date"), ("end_date", r"end\s+date"), ("application_opens_at", r"applications?\s+open(?:s|ing)?")]:
        exact = re.search(prefix + r"\s*:?\s*(20\d{2}-\d{2}-\d{2})", text, re.I)
        if exact:
            try:
                value = datetime.fromisoformat(exact[1]).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            result[field] = value
            if field == "start_date":
                result["joining_month"] = value.strftime("%Y-%m")
    duration_range = re.search(r"\b(\d+)\s*[-–]\s*(\d+)\s*(weeks?|months?)\b", title + " " + text, re.I)
    duration = re.search(r"\b(\d+(?:\.\d+)?)\s*[- ]?\s*(weeks?|months?)\b", title + " " + text, re.I)
    if duration:
        result["duration_weeks"] = round(float(duration[1]) * (52 / 12 if duration[2].lower().startswith("month") else 1), 2)
    if duration_range:
        result.pop("duration_weeks", None)
        result.setdefault("requirements", {})["duration_text"] = duration_range[0]
    comp = plain(str(meta.get("salary_text") or ""))
    if not comp:
        # Restrict extraction to compensation clauses; unrelated annual turnover is ignored.
        clause = re.search(r"(?:stipend|compensation|salary|paid internship)[^.!?]{0,160}", text, re.I)
        comp = clause[0] if clause else ""
    result["compensation_text"] = comp or None
    if re.search(r"\bunpaid\b|without (?:pay|stipend)|no stipend", comp, re.I):
        result["compensation_status"] = "UNPAID"
    elif re.search(r"commission.only|equity.only", comp, re.I):
        result["compensation_status"] = "COMMISSION_ONLY" if "commission" in comp.lower() else "EQUITY_ONLY"
    else:
        amount = re.search(r"(INR|Rs\.?|₹|USD|US\$|EUR|€|GBP|£)\s*(\d[\d,]*(?:\.\d+)?)(?:\s*[-–]\s*(?:INR|Rs\.?|₹|USD|US\$|EUR|€|GBP|£)?\s*(\d[\d,]*(?:\.\d+)?))?", comp, re.I)
        if amount:
            currency = {"₹": "INR", "RS": "INR", "RS.": "INR", "US$": "USD", "€": "EUR", "£": "GBP"}.get(amount[1].upper(), amount[1].upper())
            minimum = float(amount[2].replace(",", ""))
            maximum = float((amount[3] or amount[2]).replace(",", ""))
            freq = next((f for p, f in [(r"month|monthly|/mo", "MONTHLY"), (r"week|weekly|/wk", "WEEKLY"), (r"hour|hourly|/hr", "HOURLY"), (r"year|annual|annum", "ANNUAL"), (r"total|project|milestone", "TOTAL")] if re.search(p, comp, re.I)), None)
            result.update(compensation_min=minimum, compensation_max=maximum, compensation_currency=currency,
                          compensation_frequency=freq, compensation_status="DISCLOSED" if minimum > 0 else "UNPAID", compensation_verification="SOURCE_EXTRACTED")
        elif re.search(r"\bpaid\b", comp, re.I):
            result.update(compensation_status="PAID_UNDISCLOSED", compensation_verification="SOURCE_EXTRACTED")
    eligibility = re.search(r"(?:eligibility|minimum qualifications|minimum requirements|basic qualifications|requirements)\s*[:\-]?(.{0,2000})", text, re.I)
    if eligibility:
        result["eligibility_text"] = eligibility[0]
    requirements = result.setdefault("requirements", {})
    required_clause = re.search(r"(?:required skills|must have experience (?:with|in))\s*[:\-]?\s*([^.!?]{1,500})", text, re.I)
    if required_clause:
        requirements["required_skills"] = sorted(extract_skills_from_text(required_clause[1]))
    graduation = re.search(r"graduat(?:ing|ion)\s+(?:year\s*:?\s*|in\s+)(20\d{2})(?:\s*(?:or|and|[-–])\s*(20\d{2}))?", text, re.I)
    if graduation:
        start, end = int(graduation[1]), int(graduation[2] or graduation[1])
        requirements["graduation_year"] = list(range(start, end + 1)) if re.search(r"[-–]", graduation[0]) and 0 <= end-start <= 10 else sorted({start,end})
    evidence = []
    def fact(field, value, hit, confidence=.95):
        requirements[field] = value
        evidence.append({"field":field,"quote":hit[0][:500],"confidence":confidence,"method":"explicit_source_text"})
    grad_range = re.search(r"graduat(?:ion|ing)[^.!?]{0,45}?between\s+(20\d{2})\s+and\s+(20\d{2})", text, re.I)
    if grad_range and 0 <= int(grad_range[2])-int(grad_range[1]) <= 10:
        fact("graduation_year",list(range(int(grad_range[1]),int(grad_range[2])+1)),grad_range)
    degree_clause = re.search(r"(?:pursuing|enrolled in|must have|requires?|minimum qualifications|minimum requirements|basic qualifications)[^.!?]{0,180}(?:bachelor|master|doctorate|phd|ph\.d)[^.!?]{0,180}", text, re.I)
    if degree_clause:
        degrees=[]
        for pattern,label in [(r"bachelor|b\.?(?:tech|eng|sc)|undergraduate","Bachelor"),(r"master|m\.?(?:tech|sc)|postgraduate","Master"),(r"ph\.?d|doctorate","PhD")]:
            if re.search(pattern,degree_clause[0],re.I):degrees.append(label)
        if degrees:fact("degree",degrees,degree_clause)
    hours = re.search(r"\b(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\s*(?:hours?|hrs?)\s*(?:per|a|/)\s*week",text,re.I)
    if hours:fact("hours_per_week",{"min":int(hours[1]),"max":int(hours[2] or hours[1])},hours)
    for field,yes,no in [("visa_sponsorship",r"(?:visa sponsorship|sponsorship) (?:is )?(?:available|provided|supported)",r"(?:no|without|not (?:provide|offer|available))[^.!?]{0,30}(?:visa sponsorship|sponsorship)"),("relocation_supported",r"relocation (?:assistance|support|package) (?:is )?(?:available|provided|offered)",r"(?:no|without) relocation (?:assistance|support)")]:
        hit=re.search(no,text,re.I)
        if hit:fact(field,False,hit)
        else:
            hit=re.search(yes,text,re.I)
            if hit:fact(field,True,hit)
    authorization=re.search(r"(?:must|require[sd] to) (?:be |have )?(?:legally )?(?:authorized|authorization|eligible) to work[^.!?]{0,140}",text,re.I)
    if authorization:fact("work_authorization_text",authorization[0],authorization)
    if duration_range:
        factor=52/12 if duration_range[3].lower().startswith("month") else 1
        requirements["duration_min_weeks"]=round(int(duration_range[1])*factor,2)
        requirements["duration_max_weeks"]=round(int(duration_range[2])*factor,2)
    requirements["extraction_evidence"] = evidence
    cgpa = re.search(r"(?:minimum\s+cgpa|cgpa\s+(?:of\s+)?at least)\s*[:\-]?\s*(\d(?:\.\d+)?)", text, re.I)
    if cgpa:
        requirements["minimum_cgpa"] = float(cgpa[1])
    if re.search(r"\bph\.?d\.?\b", title, re.I):
        requirements["degree"] = ["PhD", "Doctorate"]
    elif re.search(r"\bmaster'?s\b", title, re.I):
        requirements["degree"] = ["Master's", "Masters", "MSc", "MTech", "MS"]
    if re.search(r"\bpart.time\b", title, re.I):
        requirements["schedule"] = "PART_TIME"
    elif re.search(r"\bfull.time\b", text, re.I):
        requirements["schedule"] = "FULL_TIME"
    if item.opportunity_type == "CONTRACT" or re.search(r"\bcontract\s+intern(?:ship)?\b", title + " " + text, re.I):
        requirements["internship_format"] = "CONTRACT"
    if item.source_name in {"manual", "csv"}:
        result["verification_status"] = "USER_SUPPLIED"
        if result["compensation_status"] != "UNKNOWN":
            result["compensation_verification"] = "USER_REPORTED"
    return result


def monthly_inr(opp, prefs: Preferences) -> float | None:
    if opp.compensation_status != "DISCLOSED" or opp.compensation_min is None:
        return None
    amount = float(opp.compensation_min)
    rate = prefs.currency_rates_to_inr.get(opp.compensation_currency or "")
    if rate is None and opp.compensation_currency == "INR":
        rate = 1
    if rate is None:
        return None
    frequency = opp.compensation_frequency
    factors = {"MONTHLY": 1, "ANNUAL": 1 / 12, "WEEKLY": 52 / 12}
    if frequency == "HOURLY" and prefs.hours_per_week:
        factor = prefs.hours_per_week * 52 / 12
    elif frequency == "TOTAL" and opp.duration_weeks and opp.duration_weeks > 0:
        factor = 52 / 12 / opp.duration_weeks
    else:
        factor = factors.get(frequency)
    return round(amount * rate * factor, 2) if factor is not None else None


def remote_eligible(opp, prefs: Preferences) -> bool | None:
    # Explicit restrictions always win over a worldwide label.
    countries = opp.eligible_countries or []
    if countries:
        return prefs.residence_country.casefold() in {c.casefold() for c in countries}
    if opp.remote_scope == "WORLDWIDE":
        return True
    return None


def selected_type(opp, prefs):
    if opp.type in prefs.opportunity_types:
        return True
    if opp.type not in {"INTERNSHIP", "RESEARCH_INTERNSHIP"}:
        return False
    requirements = opp.requirements or {}
    options = {"REMOTE_INTERNSHIP": opp.arrangement == "REMOTE",
               "PART_TIME_INTERNSHIP": requirements.get("schedule") == "PART_TIME",
               "FULL_TIME_INTERNSHIP": requirements.get("schedule") == "FULL_TIME",
               "CONTRACT_INTERNSHIP": requirements.get("internship_format") == "CONTRACT"}
    return any(options.get(t, False) for t in prefs.opportunity_types)


def evaluate(opp, prefs: Preferences, company_name: str = "", now=None, company_industry=None) -> dict:
    now = now or datetime.now(timezone.utc)
    excluded, concerns = [], []
    if not selected_type(opp, prefs):
        excluded.append("Opportunity type is outside your selection")
    if opp.eligibility_status == "INELIGIBLE":
        excluded.append("Explicit eligibility mismatch")
    if opp.eligibility_status != "ELIGIBLE":
        concerns.append("Academic eligibility and work authorization need verification")
    requirements = opp.requirements or {}
    if requirements.get("duplicate_of"):
        excluded.append("Confirmed duplicate; review the canonical opportunity")
    if requirements.get("source_conflicts"):
        excluded.append("Conflicting source details require verification")
    def degree_key(value):
        value=str(value).casefold()
        if re.search(r"bachelor|b\.?\s*(?:tech|e\b|eng|sc)|undergrad",value):return "bachelor"
        if re.search(r"master|m\.?\s*(?:tech|sc|s\b)|postgrad",value):return "master"
        if re.search(r"ph\.?d|doctorate",value):return "phd"
        return value
    for field, actual in [("degree", prefs.degree), ("graduation_year", prefs.graduation_year)]:
        required = requirements.get(field)
        key = degree_key if field == "degree" else lambda v:str(v).casefold()
        if required and actual and key(actual) not in {key(v) for v in (required if isinstance(required, list) else [required])}:
            excluded.append(f"Required {field.replace('_', ' ')} does not match")
    if requirements.get("visa_sponsorship") is False and opp.country and opp.country not in prefs.work_authorization:
        concerns.append("No visa sponsorship is offered; confirm existing local work authorization")
    if requirements.get("work_authorization_text"):
        concerns.append(requirements["work_authorization_text"])
    if requirements.get("minimum_cgpa") and prefs.cgpa is not None and prefs.cgpa < requirements["minimum_cgpa"]:
        excluded.append("CGPA below requirement")
    if requirements.get("work_authorization") and requirements["work_authorization"] not in prefs.work_authorization:
        concerns.append("Required work authorization is not confirmed")
    if company_name.casefold() in {c.casefold() for c in prefs.excluded_companies}:
        excluded.append("Company excluded in preferences")
    if company_industry and company_industry.casefold() in {c.casefold() for c in prefs.excluded_industries}:
        excluded.append("Company industry excluded in preferences")
    if opp.deadline and opp.deadline.replace(tzinfo=opp.deadline.tzinfo or timezone.utc) < now:
        excluded.append("Application deadline has passed")
    if opp.archived:
        excluded.append("Archived")
    monthly = monthly_inr(opp, prefs)
    if (prefs.exclude_unpaid or prefs.payment == "PAID_ONLY") and opp.compensation_status in {"UNPAID", "COMMISSION_ONLY", "EQUITY_ONLY"}:
        excluded.append("Unpaid, commission-only or equity-only excluded")
    if monthly is not None and monthly < prefs.minimum_monthly_inr:
        excluded.append("Below minimum monthly stipend")
    if monthly is None:
        concerns.append("Monthly compensation threshold cannot be verified")
        if prefs.payment == "PAID_ONLY" and not prefs.allow_unknown_compensation:
            if opp.compensation_status != "PAID_UNDISCLOSED" or prefs.minimum_monthly_inr > 0:
                excluded.append("Paid amount above your minimum is not confirmed")
    if opp.arrangement not in prefs.arrangements:
        excluded.append("Work arrangement is outside your selection")
    if opp.arrangement == "REMOTE":
        eligibility = remote_eligible(opp, prefs)
        if eligibility is False:
            excluded.append(f"Remote role does not accept residents of {prefs.residence_country}")
        elif eligibility is None:
            concerns.append("Remote applicant country eligibility is unknown")
            if prefs.require_verified_remote_eligibility:
                excluded.append("Remote country eligibility needs verification")
    elif opp.country and opp.country != prefs.residence_country:
        concerns.append("Verify relocation, visa sponsorship and local work authorization")
        if not prefs.allow_international_onsite:
            excluded.append("International on-site opportunities disabled")
    if opp.joining_month and prefs.joining_months and opp.joining_month not in prefs.joining_months:
        excluded.append("Joining month outside selection")
    if not opp.joining_month:
        concerns.append("Exact joining month is not disclosed")
        if not prefs.allow_unknown_joining and not requirements.get("season"):
            excluded.append("Joining month required")
    if opp.duration_weeks is not None:
        if prefs.min_duration_weeks is not None and opp.duration_weeks < prefs.min_duration_weeks:
            excluded.append("Duration below minimum")
        if prefs.max_duration_weeks is not None and opp.duration_weeks > prefs.max_duration_weeks:
            excluded.append("Duration above maximum")
    elif not prefs.allow_unknown_duration:
        excluded.append("Duration must be disclosed")
    selected = prefs.departments + prefs.subdepartments + prefs.custom_interests
    department_fit = not selected or opp.department in selected or opp.subdepartment in selected or any(s.casefold() in opp.title.casefold() for s in prefs.custom_interests)
    if not department_fit:
        concerns.append("Department is outside your selected interests or unclassified")
    text = plain(opp.title + " " + (opp.description or "")).casefold()
    mentioned = extract_skills_from_text(text)
    matched = [s for s in prefs.skills if normalize_skill(s) in mentioned]
    required_skills = requirements.get("required_skills", [])
    missing = [s for s in required_skills if normalize_skill(s) not in {normalize_skill(x) for x in prefs.skills}]
    department_points = 20 if department_fit and opp.department else 0
    if prefs.department_priorities and department_points:
        department_points = max(12, 20 - (prefs.department_priorities.index(opp.department) if opp.department in prefs.department_priorities else len(prefs.department_priorities)))
    location_points = 10 if opp.arrangement == "REMOTE" and remote_eligible(opp, prefs) is True or opp.country == prefs.residence_country else 2
    priority_months = {r.months[0] for r in prefs.priority_rules[:4] if len(r.months) == 1}
    if opp.joining_month in priority_months and opp.arrangement != "REMOTE" and opp.country == prefs.residence_country:
        location_points = 10 if any(city.casefold() in (opp.location or "").casefold() for city in prefs.preferred_cities[:1]) else 8
    if opp.arrangement != "REMOTE" and prefs.preferred_countries and opp.country not in prefs.preferred_countries:
        concerns.append("Location is outside your preferred countries")
    elif opp.country in prefs.preferred_countries and location_points < 10:
        location_points = min(10, location_points + 2)
    if prefs.work_preferences and requirements.get("schedule") not in prefs.work_preferences:
        concerns.append("Schedule preference needs review")
    components = {
        "skills": round(22 * len(matched) / len(prefs.skills)) if prefs.skills else 0,
        "company": 3 if company_name.casefold() in {c.casefold() for c in prefs.preferred_companies} or company_industry and company_industry.casefold() in {c.casefold() for c in prefs.preferred_industries} else 0,
        "department": department_points,
        "compensation": 20 if monthly is not None and monthly >= prefs.minimum_monthly_inr else 8 if opp.compensation_status == "PAID_UNDISCLOSED" else 0,
        "timing": 15 if opp.joining_month in prefs.joining_months else 5 if requirements.get("season") == "SUMMER_2027" else 0,
        "location": location_points,
        "eligibility": 10 if opp.eligibility_status == "ELIGIBLE" else 0,
    }
    return dict(score=0 if excluded else sum(components.values()), components=components,
                recommended=not excluded and department_fit, exclusions=excluded, concerns=concerns,
                matched_skills=matched, missing_requirements=missing, normalized_monthly_inr=monthly,
                explanation="; ".join(excluded) if excluded else "Scored using your saved departments, skills, stipend, joining dates, actual work location and eligibility.")
