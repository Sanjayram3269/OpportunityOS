"""Adapter registry — maps source names to adapter classes.

To register a new adapter:
  1. Create a new module in ``app/discovery/adapters/``
  2. Subclass ``SourceAdapter``
  3. Add an entry to the ``ADAPTERS`` dict below

The registry is a plain dict for simplicity.  Adapters are instantiated
lazily (per call) so no global state is held.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.discovery.adapters.base import SourceAdapter


# ── Active adapters (public, no auth required) ─────────────────────────────

def _lazy_remotive() -> type["SourceAdapter"]:
    from app.discovery.adapters.remotive import RemotiveAdapter
    return RemotiveAdapter

def _lazy_arbeitnow() -> type["SourceAdapter"]:
    from app.discovery.adapters.arbeitnow import ArbeitnowAdapter
    return ArbeitnowAdapter

def _lazy_himalayas() -> type["SourceAdapter"]:
    from app.discovery.adapters.himalayas import HimalayasAdapter
    return HimalayasAdapter


def _lazy_greenhouse() -> type["SourceAdapter"]:
    from app.discovery.adapters.greenhouse import GreenhouseAdapter
    return GreenhouseAdapter


def _lazy_official_pages() -> type["SourceAdapter"]:
    from app.discovery.adapters.official_pages import OfficialPagesAdapter
    return OfficialPagesAdapter

def _lazy_lever():
    from app.discovery.adapters.company_boards import LeverAdapter
    return LeverAdapter

def _lazy_ashby():
    from app.discovery.adapters.company_boards import AshbyAdapter
    return AshbyAdapter

def _lazy_smartrecruiters():
    from app.discovery.adapters.company_boards import SmartRecruitersAdapter
    return SmartRecruitersAdapter

def _lazy_workable():
    from app.discovery.adapters.company_boards import WorkableAdapter
    return WorkableAdapter

def _lazy_public_feed():
    from app.discovery.adapters.public_feed import PublicFeedAdapter
    return PublicFeedAdapter


# ── Stub adapters (require authorized integration) ──────────────────────────

def _lazy_linkedin() -> type["SourceAdapter"]:
    from app.discovery.adapters.linkedin import LinkedInAdapter
    return LinkedInAdapter

def _lazy_handshake() -> type["SourceAdapter"]:
    from app.discovery.adapters.handshake import HandshakeAdapter
    return HandshakeAdapter

def _lazy_jobstep() -> type["SourceAdapter"]:
    from app.discovery.adapters.jobstep import JobStepAdapter
    return JobStepAdapter


# source_name → factory that returns the adapter class (lazy import)
_ADAPTER_FACTORIES: dict[str, callable] = {
    "lever": _lazy_lever, "ashby": _lazy_ashby, "smartrecruiters": _lazy_smartrecruiters,
    "workable": _lazy_workable, "public_feed": _lazy_public_feed,
    "greenhouse": _lazy_greenhouse,
    "official_pages": _lazy_official_pages,
    "arbeitnow": _lazy_arbeitnow,
    "himalayas": _lazy_himalayas,
    "remotive": _lazy_remotive,
    "linkedin": _lazy_linkedin,
    "handshake": _lazy_handshake,
    "jobstep": _lazy_jobstep,
}

# Sources that require authorized integration (will raise NotImplementedError)
_AUTH_REQUIRED_SOURCES: set[str] = {"linkedin", "handshake", "jobstep"}


def get_adapter_class(source_name: str) -> type["SourceAdapter"] | None:
    """Return the adapter class for the given source name, or None."""
    factory = _ADAPTER_FACTORIES.get(source_name.lower())
    if factory is None:
        return None
    return factory()


def list_source_names() -> list[str]:
    """Return all registered source names."""
    return sorted(_ADAPTER_FACTORIES.keys())


def list_active_source_names() -> list[str]:
    """Return source names that are actively fetchable (no auth required)."""
    return sorted(
        name for name in _ADAPTER_FACTORIES
        if not is_auth_required(name)
    )


def is_auth_required(source_name: str) -> bool:
    """Check if a source requires authorized integration."""
    if source_name.lower()=="workable":
        from app.core.config import get_settings
        return not bool(get_settings().workable_api_token)
    return source_name.lower() in _AUTH_REQUIRED_SOURCES


def create_adapter(
    source_name: str,
    **kwargs: object,
) -> "SourceAdapter":
    """Instantiate an adapter by source name.

    Raises ``ValueError`` if the source name is not registered.
    """
    cls = get_adapter_class(source_name)
    if cls is None:
        available = ", ".join(list_source_names())
        raise ValueError(
            f"Unknown source: {source_name!r}. "
            f"Available sources: {available}"
        )
    return cls(**kwargs)
