"""Database-backed internship search; existing Opportunity remains canonical."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, not_, case, func, select
from sqlalchemy.orm import Session

from app.models.company import Company
from app.models.opportunity import Opportunity as O
from app.models.opportunity_evidence import OpportunityEvidence
from app.models.profile import Profile
from app.schemas.preferences import Preferences
from app.services.internship_intelligence import evaluate, remote_eligible


def owner(db):
    return db.scalar(select(Profile).order_by(Profile.id).limit(1))


def preferences(db) -> Preferences:
    profile = owner(db)
    return Preferences.model_validate(profile.internship_preferences or {}) if profile else Preferences()


def refresh(db: Session, prefs: Preferences):
    """Bound memory and eager-join companies while updating preference-dependent scores."""
    cursor = 0
    while True:
        rows = db.execute(select(O, Company.name, Company.industry).join(Company).where(O.id > cursor, O.type.in_(["INTERNSHIP", "RESEARCH_INTERNSHIP"])).order_by(O.id).limit(250)).all()
        if not rows:
            break
        for opp, name, industry in rows:
            opp.intelligence = evaluate(opp, prefs, name, company_industry=industry)
            opp.match_score = opp.intelligence["score"]
            cursor = opp.id
        db.flush()


def remote_condition(prefs):
    # JSON contains is dialect-specific; compare encoded country lists via JSON text access.
    from sqlalchemy import String, cast
    countries = cast(O.eligible_countries, String)
    return or_(countries.ilike('%"' + prefs.residence_country + '"%'), and_(O.remote_scope == "WORLDWIDE", or_(O.eligible_countries.is_(None), countries == "[]", countries == "null")))


def rule_condition(rule, prefs):
    parts = []
    if rule.months:
        season = and_(O.requirements["season"].as_string() == "SUMMER_2027", O.joining_month.is_(None))
        parts.append(or_(O.joining_month.in_(rule.months), season) if set(rule.months) == {"2027-05", "2027-06", "2027-07", "2027-08"} else O.joining_month.in_(rule.months))
    if rule.arrangements:
        parts.append(O.arrangement.in_(rule.arrangements))
    if rule.cities:
        parts.append(or_(*(O.location.ilike("%" + city + "%") for city in rule.cities)))
    if rule.country:
        parts.append(O.country == rule.country)
    if rule.require_remote_eligibility:
        parts.append(remote_condition(prefs))
    if rule.domestic_onsite_or_eligible_remote:
        parts.append(or_(and_(O.arrangement == "REMOTE", remote_condition(prefs)), and_(O.arrangement.in_(["ONSITE", "HYBRID"]), O.country == prefs.residence_country)))
    return and_(*parts) if parts else O.id > 0


def group_definitions(prefs):
    """January has one dashboard group but retains separate on-site/remote ranking rules."""
    definitions = []
    january = [r for r in prefs.priority_rules if r.key in {"jan-onsite", "jan-remote"}]
    for r in prefs.priority_rules:
        if r.key == "jan-remote" and len(january) == 2:
            continue
        if r.key == "jan-onsite" and len(january) == 2:
            definitions.append(("january", "January 2027 — Remote and On-site", or_(*(rule_condition(j, prefs) for j in january))))
        else:
            definitions.append((r.key, r.label, rule_condition(r, prefs)))
    return definitions


def priority_expression(prefs):
    return case((O.intelligence["recommended"].as_boolean().is_(False), len(prefs.priority_rules) + 1), *[(rule_condition(r, prefs), i) for i, r in enumerate(prefs.priority_rules)], else_=len(prefs.priority_rules))


def monthly_expression(prefs):
    rate = case(*[(O.compensation_currency == c, v) for c, v in {"INR": 1, **prefs.currency_rates_to_inr}.items()], else_=None)
    cases = [(O.compensation_frequency == "MONTHLY", 1), (O.compensation_frequency == "WEEKLY", 52 / 12), (O.compensation_frequency == "ANNUAL", 1 / 12), (and_(O.compensation_frequency == "TOTAL", O.duration_weeks > 0), (52 / 12) / func.nullif(O.duration_weeks, 0))]
    if prefs.hours_per_week:
        cases.append((O.compensation_frequency == "HOURLY", prefs.hours_per_week * 52 / 12))
    return O.compensation_min * rate * case(*cases, else_=None)


def base_query(prefs, *, explore=False, freelance=False):
    now = datetime.now(timezone.utc)
    query = select(O, Company.name.label("company_name"), Company.website.label("company_website"), Company.industry.label("company_industry")).join(Company)
    query = query.where(Company.name != "Synthetic TestCo (workflow test)")
    types = ["FREELANCE", "CONTRACT", "PAID_PROJECT", "FREELANCE_CONTRACT"] if freelance else ["INTERNSHIP", "RESEARCH_INTERNSHIP"]
    query = query.where(O.type.in_(types), O.archived.is_(False), or_(O.deadline.is_(None), O.deadline >= now))
    if not explore and not freelance:
        type_conditions = [O.type.in_(prefs.opportunity_types)]
        if "REMOTE_INTERNSHIP" in prefs.opportunity_types:
            type_conditions.append(O.arrangement == "REMOTE")
        for value, key, expected in [("PART_TIME_INTERNSHIP", "schedule", "PART_TIME"), ("FULL_TIME_INTERNSHIP", "schedule", "FULL_TIME"), ("CONTRACT_INTERNSHIP", "internship_format", "CONTRACT")]:
            if value in prefs.opportunity_types:
                type_conditions.append(O.requirements[key].as_string() == expected)
        query = query.where(or_(*type_conditions))
        if prefs.exclude_unpaid or prefs.payment == "PAID_ONLY":
            query = query.where(or_(O.compensation_status.is_(None), O.compensation_status.not_in(["UNPAID", "COMMISSION_ONLY", "EQUITY_ONLY"])))
        normalized = monthly_expression(prefs)
        if prefs.payment == "PAID_ONLY" and not prefs.allow_unknown_compensation:
            query = query.where(or_(and_(O.compensation_status == "DISCLOSED", normalized >= prefs.minimum_monthly_inr), and_(O.compensation_status == "PAID_UNDISCLOSED", prefs.minimum_monthly_inr == 0)))
        else:
            query = query.where(or_(normalized.is_(None), normalized >= prefs.minimum_monthly_inr))
        query = query.where(or_(O.eligibility_status.is_(None), O.eligibility_status != "INELIGIBLE"))
        if prefs.require_verified_remote_eligibility:
            query = query.where(or_(O.arrangement != "REMOTE", remote_condition(prefs)))
        else:
            from sqlalchemy import cast, String
            countries = cast(O.eligible_countries, String)
            query = query.where(or_(O.arrangement != "REMOTE", remote_condition(prefs), O.remote_scope == "UNKNOWN", O.remote_scope.is_(None), countries == "[]"))
        query = query.where(O.arrangement.in_(prefs.arrangements))
        if not prefs.allow_international_onsite:
            query = query.where(or_(O.arrangement == "REMOTE", O.country == prefs.residence_country, O.country.is_(None)))
        if prefs.joining_months:
            cond = O.joining_month.in_(prefs.joining_months)
            query = query.where(or_(cond, O.joining_month.is_(None)) if prefs.allow_unknown_joining else cond)
        for val, comparison in [(prefs.min_duration_weeks, "min"), (prefs.max_duration_weeks, "max")]:
            if val is not None:
                cond = O.duration_weeks >= val if comparison == "min" else O.duration_weeks <= val
                query = query.where(or_(cond, O.duration_weeks.is_(None)) if prefs.allow_unknown_duration else cond)
        if not prefs.allow_unknown_duration:
            query = query.where(O.duration_weeks.is_not(None))
        interests = []
        if prefs.departments:
            interests.append(O.department.in_(prefs.departments))
        if prefs.subdepartments:
            interests.append(O.subdepartment.in_(prefs.subdepartments))
        interests.extend(O.title.ilike("%" + i + "%") for i in prefs.custom_interests)
        if interests:
            query = query.where(or_(*interests))
        if prefs.excluded_companies:
            query = query.where(func.lower(Company.name).not_in([c.lower() for c in prefs.excluded_companies]))
        if prefs.excluded_industries:
            query = query.where(or_(Company.industry.is_(None), func.lower(Company.industry).not_in([i.lower() for i in prefs.excluded_industries])))
        # Structured hard academic exclusions are computed on ingestion / preference save.
        query = query.where(or_(O.intelligence.is_(None), O.intelligence["recommended"].as_boolean().is_(True)))
    return query


def serialize(opp, name, website, prefs, industry=None):
    result = {column.name: getattr(opp, column.name) for column in O.__table__.columns}
    result.update(company_name=name, company_website=website, company_industry=industry, intelligence=evaluate(opp, prefs, name, company_industry=industry))
    result["priority_tier"] = next((i + 1 for i, r in enumerate(prefs.priority_rules) if python_rule(opp, r, prefs)), len(prefs.priority_rules) + 1)
    return result


def python_rule(opp, rule, prefs):
    season = (opp.requirements or {}).get("season") == "SUMMER_2027" and not opp.joining_month and set(rule.months) == {"2027-05", "2027-06", "2027-07", "2027-08"}
    return ((not rule.months or opp.joining_month in rule.months or season)
            and (not rule.arrangements or opp.arrangement in rule.arrangements)
            and (not rule.cities or any(c.casefold() in (opp.location or "").casefold() for c in rule.cities))
            and (not rule.country or opp.country == rule.country)
            and (not rule.require_remote_eligibility or remote_eligible(opp, prefs) is True)
            and (not rule.domestic_onsite_or_eligible_remote or (opp.arrangement == "REMOTE" and remote_eligible(opp, prefs) is True) or (opp.arrangement in {"ONSITE", "HYBRID"} and opp.country == prefs.residence_country)))


def search(db, prefs, *, q=None, group=None, department=None, joining_month=None, arrangement=None,
           payment=None, minimum=None, saved=False, verified=False, source=None, sort="relevance",
           page=1, page_size=24, explore=False, freelance=False, duration_min=None, duration_max=None,
           score_min=None, deadline_before=None, eligibility=None, subdepartment=None, location=None, country=None,
           score_max=None, start_after=None, start_before=None, opens_before=None, deadline_after=None):
    query = base_query(prefs, explore=explore, freelance=freelance)
    if q:
        query = query.where(or_(O.title.ilike("%" + q + "%"), Company.name.ilike("%" + q + "%"), O.description.ilike("%" + q + "%")))
    definitions = group_definitions(prefs)
    if group == "other":
        query = query.where(not_(or_(*(func.coalesce(cond, False) for _, _, cond in definitions))))
    elif group:
        condition = next((c for k, _, c in definitions if k == group), None)
        if condition is None:
            raise ValueError("Unknown dashboard group")
        query = query.where(condition)
    for column, value in [(O.department, department), (O.subdepartment, subdepartment), (O.country, country), (O.joining_month, joining_month), (O.arrangement, arrangement), (O.compensation_status, payment), (O.source_name, source), (O.eligibility_status, eligibility)]:
        if value:
            query = query.where(column.in_(value.split(",")))
    if location:
        query = query.where(O.location.ilike("%" + location + "%"))
    for value, column, lower in [(start_after, O.start_date, True), (start_before, O.start_date, False), (opens_before, O.application_opens_at, False), (deadline_after, O.deadline, True)]:
        if value:
            query = query.where(column >= value if lower else column <= value)
    if score_max is not None:
        query = query.where(O.match_score <= score_max)
    if minimum is not None:
        query = query.where(monthly_expression(prefs) >= minimum)
    if saved:
        query = query.where(O.saved.is_(True))
    if verified:
        query = query.where(O.verification_status == "OFFICIAL_SOURCE", O.last_verified_at >= datetime.now(timezone.utc) - timedelta(days=7))
    for value, cond in [(duration_min, O.duration_weeks >= (duration_min or 0)), (duration_max, O.duration_weeks <= (duration_max or 0)), (score_min, O.match_score >= (score_min or 0)), (deadline_before, O.deadline <= deadline_before if deadline_before else O.id > 0)]:
        if value is not None:
            query = query.where(cond)
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    sorts = {"newest": O.created_at.desc(), "stipend": monthly_expression(prefs).desc().nullslast(), "deadline": O.deadline.asc().nullslast(), "joining": O.joining_month.asc().nullslast(), "company": Company.name.asc(), "relevance": priority_expression(prefs)}
    rows = db.execute(query.order_by(sorts[sort], O.match_score.desc().nullslast(), O.id.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return dict(items=[serialize(o, n, w, prefs, industry) for o, n, w, industry in rows], total=total, page=page, page_size=page_size)


def dashboard(db, prefs):
    query = base_query(prefs).subquery()
    # Aggregate in the DB, and fetch only a handful of cards for each group.
    groups = []
    for key, label, _ in group_definitions(prefs):
        data = search(db, prefs, group=key, page_size=4)
        groups.append(dict(key=key, label=label, **data))
    groups.append(dict(key="other", label="Other Upcoming Opportunities", **search(db, prefs, group="other", page_size=4)))
    active = base_query(prefs, explore=True).subquery()
    now = datetime.now(timezone.utc)
    count = lambda cond: db.scalar(select(func.count()).select_from(active).where(cond))
    from app.services.profile_identity import present_profile
    profile = owner(db)
    all_interns = select(O).where(O.type.in_(["INTERNSHIP","RESEARCH_INTERNSHIP"]))
    deadlines = search(db,prefs,explore=True,deadline_before=now+timedelta(days=14),sort="deadline",page_size=4)["items"]
    return dict(groups=groups, owner=present_profile(profile) if profile else None, upcoming_deadlines=deadlines, stats={
        "active_internships": db.scalar(select(func.count()).select_from(active)),
        "matching_preferences": db.scalar(select(func.count()).select_from(query)),
        "paid": count(active.c.compensation_status.in_(["DISCLOSED", "PAID_UNDISCLOSED"])),
        "verified": count(and_(active.c.verification_status == "OFFICIAL_SOURCE",active.c.last_verified_at >= now-timedelta(days=7))),
        "above_minimum_stipend": db.scalar(select(func.count()).select_from(base_query(prefs,explore=True).where(monthly_expression(prefs)>=prefs.minimum_monthly_inr).subquery())),
        "eligible_recommendations": db.scalar(select(func.count()).select_from(base_query(prefs).where(O.eligibility_status=="ELIGIBLE").subquery())),
        "unknown_compensation": count(or_(active.c.compensation_status.is_(None),active.c.compensation_status=="UNKNOWN")),
        "expired": db.scalar(select(func.count()).select_from(all_interns.where(O.deadline<now).subquery())),
        "stale": count(or_(active.c.last_seen_at.is_(None),active.c.last_seen_at<now-timedelta(days=14))),
        "january_2027": count(active.c.joining_month == "2027-01"),
        "winter_2026": count(active.c.joining_month.in_(["2026-12", "2027-01", "2027-02"])),
        "summer_2027": count(or_(active.c.joining_month.in_(["2027-05", "2027-06", "2027-07", "2027-08"]), active.c.requirements["season"].as_string() == "SUMMER_2027")),
        "saved": count(active.c.saved.is_(True)),
        "new_this_week": count(active.c.created_at >= now - timedelta(days=7)),
        "closing_soon": count(active.c.deadline <= now + timedelta(days=7)),
        "needs_verification": count(or_(active.c.last_verified_at.is_(None), active.c.compensation_status.is_(None), active.c.compensation_status == "UNKNOWN", active.c.eligibility_status.is_(None), active.c.eligibility_status == "UNKNOWN")),
    })
