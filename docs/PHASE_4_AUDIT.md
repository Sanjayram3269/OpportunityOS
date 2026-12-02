# Phase 4 audit

The existing single-owner app already provides authenticated opportunity discovery, source evidence, eligibility ranking, application stages and timeline events, follow-ups, notifications and approved résumé versions. The current applications screen lists tracker entries. Its “Mark as applied” action records a user action and does not transmit an application.

The missing layer is persistent preparation between discovery and tracking. Phase 4 adds a preparation record keyed by the existing application, immutable review snapshots, and durable submission attempt/receipt records. It uses the canonical opportunity, source evidence, profile and approved résumé exports. It keeps opportunity ranking and lifecycle transitions in their existing services.

The browser uses the existing signed session, CSRF check and explicit BFF allowlist. FastAPI retains bearer authentication. A preparation URL is data and never fetched by the application server. The initial submission capability is an explicit manual handoff followed by a user-reported receipt. Portal automation requires a provider-specific authorization path.
