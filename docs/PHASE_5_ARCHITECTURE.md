# Phase 5 Architecture

The Relationships workspace joins existing company, opportunity, lead, campaign, application, message and reminder records. Migration `e705_recruiter_intelligence` adds the company research history table and nullable contact intelligence and message approval metadata. Interactions retain contact-source observations, corrections, verification decisions, opportunity links, exact approval history, delivery events and replies.

## Company and contact evidence

Research cards show the topic, publisher, URL, retrieval date and cited excerpt. A new observation appends history. The existing company board scheduler handles discovery checks. The official source budget governs automatic listing refresh and structured public company-page discovery. Manual entry and CSV capture the evidence submitted by the owner. Structured contacts require a relevant role and a named employer match. Duplicate records are matched within the company, and conflicting observations are retained.

Contact recommendations explain role, department, association, verification, contact channel and recency. A recommendation can suggest a point of contact without asserting responsibility for the vacancy. The contact timeline records owner associations as such.

## Drafting and delivery

The composer uses local templates, company evidence and selected claims from approved résumé versions. Source excerpts and manually entered wording stay data. Content preparation cannot approve, hand off or send a message. Approval stores a digest and the exact reviewed snapshot. The server independently recomputes the snapshot during readiness and delivery and checks suppression, the cooldown, duplicate identity and the rolling outreach cap.

Manual handoff exposes the approved email draft or LinkedIn profile after confirmation. The owner separately records any actual external send. SMTP uses validated STARTTLS and a durable attempt record. An interrupted or unconfirmed attempt blocks retries until the owner reconciles it. Campaigns group individual messages and report recorded statuses, reactions and reminders.
