"""Separate preserved legacy verification fixtures from an actual owner identity."""
from app.schemas.profile import ProfileRead


def is_legacy_demo(profile):
    return bool(profile and (profile.email or "").casefold() == "demo@example.com"
                and (profile.name or "").casefold() == "demo user"
                and "demo profile for workflow verification" in (profile.bio or "").casefold())


def present_profile(profile):
    data = {c.name: getattr(profile, c.name) for c in profile.__table__.columns if c.name != "internship_preferences"}
    if is_legacy_demo(profile):
        # Preserve the row and its foreign keys. Never send fixture identity to the live UI.
        data = {k: v if k in {"id", "created_at", "updated_at"} else None for k, v in data.items()}
    fields = ["name", "email", "headline", "degree", "institution", "graduation_year", "skills_summary", "current_city"]
    missing = [f for f in fields if not data.get(f)]
    data.update(needs_setup=not data.get("name") or not data.get("email"), missing_fields=missing,
                completion=round(100 * (len(fields) - len(missing)) / len(fields)))
    return ProfileRead.model_validate(data)
