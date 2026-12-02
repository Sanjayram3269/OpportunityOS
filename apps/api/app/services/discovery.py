from __future__ import annotations

import logging
from datetime import datetime, timezone
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.discovery.deduplicator import deduplicate
from app.discovery.enrichment import EnrichedOpportunity, enrich_all
from app.discovery.location import LocationInfo
from app.discovery.models import IngestionResult, RawOpportunity
from app.discovery.normalizer import NormalizedOpportunity, normalize_all
from app.discovery.registry import (
    create_adapter,
    is_auth_required,
    list_source_names,
)
from app.models.company import Company
from app.models.opportunity import Opportunity
from app.models.opportunity_evidence import OpportunityEvidence
from app.services.internship_intelligence import extract, evaluate

logger = logging.getLogger(__name__)


# ── Company resolution ────────────────────────────────────────────────────


def resolve_company(
    db: Session,
    company_name: str,
) -> Company:
    """Find an existing company by normalized name, or create a new one.

    Company name uniqueness is enforced at the DB level, so we do a
    read-then-create pattern here.  If the company already exists (even
    under slight name variations that survived normalization), we reuse it.
    """
    statement = select(Company).where(Company.name == company_name)
    company = db.scalar(statement)

    if company is not None:
        return company

    company = Company(name=company_name)
    try:
        with db.begin_nested():
            db.add(company)
            db.flush()
    except IntegrityError:
        # Race condition: another request created the same company.
        company = db.scalar(statement)
        if company is None:
            raise  # genuinely failed — re-raise

    db.refresh(company)
    return company


# ── Duplicate detection (database) ────────────────────────────────────────


def _find_duplicate(db: Session, item: NormalizedOpportunity) -> Opportunity | None:
    """Resolve stable identity, then conservative cross-source copied listings.

    Different requisitions on one company board must stay separate. Text-based
    association across sources requires the same explicit joining month, work
    location, company, title and complete normalized description.
    """
    from sqlalchemy import func, or_
    from app.services.internship_intelligence import plain
    if item.external_id:
        existing = db.scalar(select(Opportunity).join(OpportunityEvidence).where(
            OpportunityEvidence.source == item.source_name,
            OpportunityEvidence.evidence_type == "external_id",
            OpportunityEvidence.content == item.external_id).limit(1))
        if existing:
            return existing
    if item.canonical_source_url:
        aliases = select(OpportunityEvidence.opportunity_id).where(
            OpportunityEvidence.evidence_type == "source_url",
            OpportunityEvidence.content == item.canonical_source_url)
        existing = db.scalar(select(Opportunity).where(or_(
            Opportunity.source_url == item.canonical_source_url,
            Opportunity.id.in_(aliases))).limit(1))
        if existing:
            return existing
    facts = extract(item)
    if facts.get("joining_month") and item.normalized_location and item.description:
        candidates = db.scalars(select(Opportunity).join(Company).where(
            func.lower(Company.name) == item.normalized_company_name.casefold(),
            func.lower(Opportunity.title) == item.normalized_title.casefold(),
            func.lower(Opportunity.location) == item.normalized_location.casefold(),
            Opportunity.joining_month == facts["joining_month"],
            Opportunity.source_name != item.source_name).limit(10))
        for existing in candidates:
            if plain(existing.description).casefold() == plain(item.description).casefold():
                return existing
    return None


def _is_duplicate(db: Session, item: NormalizedOpportunity) -> bool:
    """Shared by actual ingestion and read-only automation previews."""
    return _find_duplicate(db, item) is not None


# ── Single-item ingestion ─────────────────────────────────────────────────


def _ingest_one(
    db: Session,
    item: NormalizedOpportunity,
) -> bool:
    """Persist a single normalized opportunity.

    Returns ``True`` if ingested, ``False`` if skipped (duplicate).
    """
    existing = _find_duplicate(db, item)
    if existing is not None:
        old_compensation = (existing.compensation_status, existing.compensation_min, existing.compensation_max, existing.compensation_currency, existing.compensation_frequency)
        old_details = (existing.description, existing.location, existing.joining_month, existing.deadline, existing.eligibility_text)
        existing.last_seen_at = datetime.now(timezone.utc)
        # Refresh live data only from the same source, preserving user notes/saves.
        if existing.source_name == item.source_name or not existing.source_name:
            for key, value in extract(item).items():
                setattr(existing, key, value)
            existing.description = item.description
            if item.canonical_source_url:
                existing.source_url = item.canonical_source_url
            existing.deadline = item.deadline
            if item.metadata.get("official_source"):
                existing.verification_status = "OFFICIAL_SOURCE"
                existing.last_verified_at = existing.last_seen_at
            from app.services.internships import preferences
            company = db.get(Company, existing.company_id)
            existing.intelligence = evaluate(existing, preferences(db), company.name, company_industry=company.industry)
            existing.match_score = existing.intelligence["score"]
            new_compensation = (existing.compensation_status, existing.compensation_min, existing.compensation_max, existing.compensation_currency, existing.compensation_frequency)
            new_details = (existing.description, existing.location, existing.joining_month, existing.deadline, existing.eligibility_text)
            if old_compensation != new_compensation:
                _record_change(db, existing, "COMPENSATION_UPDATED", "Compensation information changed")
            if old_details != new_details:
                _record_change(db, existing, "OPPORTUNITY_UPDATED", "Opportunity information changed")
        for evidence_type, content in [("source_url", item.canonical_source_url), ("external_id", item.external_id)]:
            if content and not db.scalar(select(OpportunityEvidence.id).where(OpportunityEvidence.opportunity_id == existing.id, OpportunityEvidence.source == item.source_name, OpportunityEvidence.evidence_type == evidence_type, OpportunityEvidence.content == content).limit(1)):
                db.add(OpportunityEvidence(opportunity_id=existing.id, source=item.source_name, evidence_type=evidence_type, content=content))
        from app.services.provenance import record
        record(db,existing,item)
        return False

    # Resolve company
    company = resolve_company(db, item.normalized_company_name)

    # Create opportunity
    opportunity = Opportunity(
        company_id=company.id,
        type=item.opportunity_type,
        title=item.normalized_title,
        description=item.description,
        source_url=item.canonical_source_url,
        status="DISCOVERED",
        priority="MEDIUM",
        deadline=item.deadline,
    )
    for key, value in extract(item).items():
        setattr(opportunity, key, value)
    if item.metadata.get("official_source"):
        opportunity.verification_status = "OFFICIAL_SOURCE"
        opportunity.last_verified_at = opportunity.last_seen_at
    from app.services.internships import preferences
    opportunity.intelligence = evaluate(opportunity, preferences(db), company.name, company_industry=company.industry)
    if opportunity.type in {"INTERNSHIP", "RESEARCH_INTERNSHIP"}:
        opportunity.match_score = opportunity.intelligence["score"]
    db.add(opportunity)
    db.flush()  # get opportunity.id
    import json
    db.add(OpportunityEvidence(opportunity_id=opportunity.id, source=item.source_name,
                              evidence_type="source_metadata", content=json.dumps(item.metadata)))

    # Record evidence: external_id
    if item.external_id is not None:
        evidence = OpportunityEvidence(
            opportunity_id=opportunity.id,
            source=item.source_name,
            evidence_type="external_id",
            content=item.external_id,
        )
        db.add(evidence)

    # Record evidence: source_url (if present and different from opportunity.source_url)
    if item.canonical_source_url is not None:
        evidence = OpportunityEvidence(
            opportunity_id=opportunity.id,
            source=item.source_name,
            evidence_type="source_url",
            content=item.canonical_source_url,
        )
        db.add(evidence)

    db.flush()
    from app.services.provenance import record,possible_duplicates
    record(db,opportunity,item)
    possible_duplicates(db,opportunity,item)
    return True


def _record_change(db, opportunity, kind, title):
    """Update one attention record per changed fact; identical refreshes are quiet."""
    from app.models.notification import Notification
    from app.services.notifications import _create_notification
    notification = db.scalar(select(Notification).where(Notification.notification_type == kind, Notification.source_type == "opportunity", Notification.source_id == opportunity.id).limit(1))
    if notification:
        notification.read_at = None
        notification.dismissed_at = None
        notification.snoozed_until = None
        notification.created_at = datetime.now(timezone.utc)
    else:
        _create_notification(db, notification_type=kind, title=f"{title}: {opportunity.title}", message=f"Review the latest source evidence at /internships/{opportunity.id}.", severity="MEDIUM", source_type="opportunity", source_id=opportunity.id)
    db.add(OpportunityEvidence(opportunity_id=opportunity.id, source=opportunity.source_name or "unknown", evidence_type=kind.lower(), content=f"Source refresh changed stored facts at {datetime.now(timezone.utc).isoformat()}"))


# ── Batch ingestion ───────────────────────────────────────────────────────


def ingest(
    db: Session,
    items: list[NormalizedOpportunity],
    *, commit: bool = True,
) -> IngestionResult:
    """Ingest a batch of normalized opportunities into the database.

    Steps:
      1. Deduplicate within the batch
      2. For each item, check database for existing duplicates
      3. Resolve/create companies
      4. Persist new opportunities + evidence records

    Returns an ``IngestionResult`` summary.
    """
    # Serialize concurrent ingestion transactions so URL/external-ID checks are atomic.
    if db.get_bind().dialect.name == "postgresql":
        from sqlalchemy import text
        db.execute(text("SELECT pg_advisory_xact_lock(7340192027)"))
    # Deduplicate within batch first
    unique_items = deduplicate(items)

    source_name = unique_items[0].source_name if unique_items else "unknown"
    raw_count = len(items)
    ingested = 0
    duplicates_skipped = len(items) - len(unique_items)
    companies_created = 0
    errors: list[str] = []

    for item in unique_items:
        try:
            # Check if company already existed
            existing_company = db.scalar(
                select(Company).where(Company.name == item.normalized_company_name)
            )
            was_new_company = existing_company is None

            with db.begin_nested():
                ingested_item = _ingest_one(db, item)

            if ingested_item:
                ingested += 1
                if was_new_company:
                    companies_created += 1
            else:
                duplicates_skipped += 1

        except Exception:
            logger.exception("Ingestion failed for source %s", item.source_name)
            errors.append(f"Could not store a record from {item.source_name}")

    try:
        db.commit() if commit else db.flush()
    except IntegrityError:
        db.rollback()
        errors.append("Failed to commit batch — integrity error")

    return IngestionResult(
        source_name=source_name,
        raw_count=raw_count,
        ingested=ingested,
        duplicates_skipped=duplicates_skipped,
        companies_created=companies_created,
        errors=errors,
    )


# ── Source-driven discovery ───────────────────────────────────────────────


def _run_source(
    db: Session,
    source_name: str,
    company_id: int | None = None,
) -> IngestionResult:
    """Run a registered source adapter, normalize, deduplicate, and ingest.

    This is the main entry point for source-driven discovery:
      1. Instantiate the adapter by source name
      2. Call adapter.discover() to fetch raw opportunities
      3. Normalize → deduplicate → ingest

    The adapter handles its own HTTP/network concerns and should
    never raise — failures are logged and return an empty result.

    Args:
        db: Database session.
        source_name: Registered source name (e.g. 'remotive').

    Returns:
        An ``IngestionResult`` summary.
    """
    # Gracefully handle auth-required stubs
    if is_auth_required(source_name):
        return IngestionResult(
            source_name=source_name,
            raw_count=0,
            ingested=0,
            duplicates_skipped=0,
            companies_created=0,
            errors=[f"Source '{source_name}' requires authorized integration"],
        )

    try:
        from app.services.source_control import adapter_for
        from app.discovery.control import SourceUnavailable,metrics
        adapter = adapter_for(db,source_name,company_id)
        watched_ids=getattr(adapter,"watched_company_ids",None)
        if isinstance(watched_ids,list):metrics()["company_ids"]=watched_ids
    except SourceUnavailable:
        raise
    except ValueError as exc:
        return IngestionResult(
            source_name=source_name,
            raw_count=0,
            ingested=0,
            duplicates_skipped=0,
            companies_created=0,
            errors=[str(exc)],
        )

    # Fetch raw opportunities from the adapter
    try:
        raw_items = adapter.discover()
    except SourceUnavailable:
        raise
    except NotImplementedError as exc:
        return IngestionResult(
            source_name=source_name,
            raw_count=0,
            ingested=0,
            duplicates_skipped=0,
            companies_created=0,
            errors=[f"Source not yet implemented: {exc!s}"],
        )
    except Exception as exc:
        return IngestionResult(
            source_name=source_name,
            raw_count=0,
            ingested=0,
            duplicates_skipped=0,
            companies_created=0,
            errors=[f"Adapter discover() failed: {exc!s}"],
        )

    from app.discovery.control import metrics
    metrics().update(adapter.report())
    if not raw_items:
        return IngestionResult(
            source_name=source_name,
            raw_count=0,
            ingested=0,
            duplicates_skipped=0,
            companies_created=0,
            errors=getattr(adapter, "errors", []),
        )

    # Normalize → ingest
    normalized = normalize_all(raw_items)
    result = ingest(db, normalized)
    result.errors.extend(getattr(adapter, "errors", []))
    return result


def run_source(db: Session, source_name: str, company_id: int | None = None) -> IngestionResult:
    """Persist manual/scheduled source executions in the existing run-history table."""
    from datetime import datetime, timezone
    from uuid import uuid4
    import json
    from app.models.automation_run import AutomationRun
    started = datetime.now(timezone.utc)
    from app.discovery.control import controlled, SourceUnavailable, ensure_source
    from datetime import timedelta
    collected={}; execution_state="FAILED"
    try:
        with controlled(db,source_name) as context:
            collected=context.metrics
            result = _run_source(db, source_name, company_id)
            execution_state=collected.get("state") or ("COMPLETED" if not result.errors else "FAILED")
    except SourceUnavailable as exc:
        execution_state=exc.state
        result=IngestionResult(source_name=source_name,raw_count=0,ingested=0,duplicates_skipped=0,companies_created=0,errors=[str(exc)])
    row=ensure_source(db,source_name) if source_name in list_source_names() else None
    deferred=execution_state in {"DISABLED","RUNNING","RATE_LIMITED","NOT_CONFIGURED","NOT_DUE","AUTHENTICATION_REQUIRED"}
    if row and not deferred:
        if result.errors:
            row.failures+=1;row.last_failure_at=datetime.now(timezone.utc);row.last_error="; ".join(result.errors)[:2000]
            if row.failures>=row.failure_threshold:row.cooldown_until=datetime.now(timezone.utc)+timedelta(seconds=row.recovery_seconds)
        else:
            row.failures=0;row.last_success_at=datetime.now(timezone.utc);row.last_error=None;row.cooldown_until=None
    collected["state"]=execution_state
    if company_id is not None:collected["company_id"]=company_id
    if not deferred:
        watched=select(Company).where(Company.watch_enabled.is_(True),Company.board_provider==source_name)
        if "company_ids" in collected:watched=watched.where(Company.id.in_(collected["company_ids"]))
        if company_id is not None:watched=watched.where(Company.id==company_id)
        for company in db.scalars(watched):
            company.last_checked_at=datetime.now(timezone.utc)
            company.last_check_error="; ".join(result.errors) or None
            if not result.errors:company.last_success_at=company.last_checked_at
    run = AutomationRun(run_id=uuid4().hex[:16], trigger="DISCOVERY", source_key=source_name, metrics=collected,
                        status="RATE_LIMITED" if execution_state=="RATE_LIMITED" else "SKIPPED" if deferred else "COMPLETED" if not result.errors else "PARTIAL" if result.ingested else "FAILED",
                        started_at=started, completed_at=datetime.now(timezone.utc),
                        sources_attempted=1, sources_succeeded=int(not result.errors),
                        sources_failed=int(bool(result.errors) and not deferred), opportunities_seen=result.raw_count,
                        opportunities_created=result.ingested, opportunities_deduplicated=result.duplicates_skipped,
                        error_summary=json.dumps({"source": source_name, "errors": result.errors}))
    db.add(run)
    db.flush()
    from app.services.notifications import _create_notification
    if result.errors and not deferred:
        import hashlib
        source_id = int(hashlib.sha256(source_name.encode()).hexdigest()[:7], 16)
        _create_notification(db, notification_type="DISCOVERY_SOURCE_FAILURE", title=f"Discovery source needs review: {source_name}", message="; ".join(result.errors), severity="HIGH", source_type="discovery_source", source_id=source_id)
    elif result.ingested:
        _create_notification(db, notification_type="DISCOVERY_COMPLETED", title=f"Discovery completed: {source_name}", message=f"{result.ingested} new source records. Review eligibility and compensation before applying.", severity="LOW", source_type="discovery_run", source_id=run.id)
    db.commit()
    return result


# ── Enriched discovery (read-only, no persistence) ────────────────────────


@dataclass
class EnrichedDiscoveryResult:
    """Result of enriched discovery — includes intelligence metadata."""

    source_name: str
    raw_count: int
    enriched_count: int
    enriched_items: list[EnrichedOpportunity] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    # Aggregate stats
    remote_count: int = 0
    worldwide_count: int = 0
    countries: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    all_skills: list[str] = field(default_factory=list)


def discover_enriched(
    source_name: str,
    db: Session | None = None,
) -> EnrichedDiscoveryResult:
    """Run a source adapter and return enriched results WITHOUT persisting.

    This is a read-only operation useful for:
      - Previewing what a source would produce
      - Showing intelligence metadata in the frontend
      - Testing adapter output

    Returns enriched opportunity data with location intelligence,
    skill extraction, and type classification.
    """
    # Gracefully handle auth-required stubs
    if is_auth_required(source_name):
        return EnrichedDiscoveryResult(
            source_name=source_name,
            raw_count=0,
            enriched_count=0,
            errors=[f"Source '{source_name}' requires authorized integration"],
        )

    try:
        if db is not None:
            from app.services.source_control import adapter_for
            adapter = adapter_for(db,source_name)
        else:
            adapter = create_adapter(source_name)
    except ValueError as exc:
        return EnrichedDiscoveryResult(
            source_name=source_name,
            raw_count=0,
            enriched_count=0,
            errors=[str(exc)],
        )

    # Fetch
    try:
        raw_items = adapter.discover()
    except NotImplementedError as exc:
        return EnrichedDiscoveryResult(
            source_name=source_name,
            raw_count=0,
            enriched_count=0,
            errors=[f"Source not yet implemented: {exc!s}"],
        )
    except Exception as exc:
        return EnrichedDiscoveryResult(
            source_name=source_name,
            raw_count=0,
            enriched_count=0,
            errors=[f"Adapter discover() failed: {exc!s}"],
        )

    if not raw_items:
        return EnrichedDiscoveryResult(
            source_name=source_name,
            raw_count=0,
            enriched_count=0,
        )

    # Normalize → enrich (no persistence)
    normalized = normalize_all(raw_items)
    enriched = enrich_all(normalized)

    # Compute aggregate stats
    countries_set: set[str] = set()
    categories_set: set[str] = set()
    all_skills_set: set[str] = set()
    remote_count = 0
    worldwide_count = 0

    for item in enriched:
        if item.is_remote:
            remote_count += 1
        if item.is_worldwide:
            worldwide_count += 1
        if item.country:
            countries_set.add(item.country)
        if item.category:
            categories_set.add(item.category)
        all_skills_set |= item.extracted_skills

    return EnrichedDiscoveryResult(
        source_name=source_name,
        raw_count=len(raw_items),
        enriched_count=len(enriched),
        enriched_items=enriched,
        errors=[],
        remote_count=remote_count,
        worldwide_count=worldwide_count,
        countries=sorted(countries_set),
        categories=sorted(categories_set),
        all_skills=sorted(all_skills_set),
    )
