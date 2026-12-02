"use client";

import Link from "next/link";
import { FormEvent, ReactNode, useEffect, useState } from "react";
import { request } from "@/lib/api";

type Company = { id: number; name: string; industry?: string; description?: string; location?: string; company_size?: string;
  website?: string; careers_url?: string; watch_enabled: boolean };
type Contact = { id: number; company_id: number; name: string; title?: string; email?: string; linkedin_url?: string;
  location?: string; status: string; notes?: string; metadata: { verification?: string; department?: string; phone?: string;
    source_url?: string; verification_url?: string; verified_at?: string; watch?: boolean; tags?: string[];
    cooldown_days?: number; max_followups?: number; email_domain_syntax?: string; email_mx?: string;
    mailbox_deliverability?: string } };
type Research = { id: number; topic: string; source_url: string; source_title: string; excerpt: string;
  confidence: string; created_at: string };
type Job = { id: number; title: string; type: string; department?: string; archived?: boolean; source_url?: string };
type Dossier = { company: Company; research: Research[]; contacts: Contact[]; opportunities: Job[] };
type Entry = { id: number; subject: string; status: string; channel: string; managed: boolean };
type Profile = { contact: Contact; blocked: boolean; messages: Entry[];
  events: { id: number; type: string; content?: string; occurred_at: string;
    metadata?: { next_action?: string; application_id?: number; source?: string } }[];
  reminders: { id: number; status: string; scheduled_for: string }[];
  applications: { id: number; status: string }[];
  opportunities?: { id: number; title: string }[] };
type Claim = { id: number; text: string };
type Resume = { id: number; label: string; items: Claim[] };
type Draft = Entry & { body: string; contact: Contact; approval_current: boolean; smtp_available: boolean;
  digest?: string; issue?: string; handoff_at?: string; approved_at?: string; approved_digest?: string;
  review?: { destination: string; research?: { url: string; title: string }; evidence: { claim_id: number; text: string }[] } };
type Ranked = Contact & { score: number; reasons: string[]; uncertainty: string; association: string; recommended_approach: string };
type Save = (path: string, body: object, method?: string) => Promise<unknown>;
type CampaignSummary = { name: string; target_description?: string; states: Record<string, number>;
  responses: Record<string, number>; upcoming_followups: number };

const base = "/relationships";
const panel = "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6";
const input = "min-w-0 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm focus:outline-2 focus:outline-blue-600";
const primary = "rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:brightness-90 disabled:opacity-50";
const secondary = "rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold hover:bg-slate-50 disabled:opacity-50";
const link = "font-medium text-blue-700 underline decoration-blue-200 underline-offset-2";
const layout = "grid gap-3 sm:grid-cols-2";
const stages = ["DISCOVERED", "RESEARCHED", "NOT_CONTACTED", "CONTACTED", "CONNECTED", "REPLIED", "IN_CONVERSATION",
  "REFERRAL_DISCUSSION", "INTERVIEW_CONNECTED", "CLOSED", "DO_NOT_CONTACT"];
const outcomes = ["NOTE", "NO_RESPONSE", "POSITIVE", "NEGATIVE", "RESUME_REQUESTED", "INFORMATION_REQUESTED",
  "REFERRAL_OFFERED", "REFERRAL_DECLINED", "INTERVIEW_INVITATION", "APPLICATION_INVITATION", "FREELANCE_DISCUSSION",
  "MEETING_SCHEDULED", "OUT_OF_OFFICE", "BOUNCED"];
const human = (value: string) => value.toLowerCase().replaceAll("_", " ");
const date = (value: string) => new Date(value).toLocaleString();
const field = (form: FormData, key: string) => String(form.get(key) ?? "");
const number = (form: FormData, key: string) => Number(field(form, key)) || null;
const validHref = (value?: string) => {
  try { const url = new URL(value ?? ""); return url.protocol === "https:" && !url.username && !url.password ? url.href : undefined; }
  catch { return undefined; }
};

function Source({ url, children }: { url?: string; children: ReactNode }) {
  const href = validHref(url);
  return href ? <a className={link} href={href} target="_blank" rel="noreferrer">{children}</a> : null;
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return <label className="grid min-w-0 content-start gap-1 text-sm font-medium text-slate-700">{label}{children}</label>;
}

function Choices({ name, values, initial }: { name: string; values: string[]; initial?: string }) {
  return <select name={name} className={input} defaultValue={initial}>{values.map(value =>
    <option key={value} value={value}>{human(value)}</option>)}</select>;
}

function Fold({ title, children }: { title: string; children: ReactNode }) {
  return <details className="rounded-xl border border-slate-200 p-4">
    <summary className="cursor-pointer font-semibold text-gray-900">{title}</summary>
    <div className="mt-4">{children}</div>
  </details>;
}

function EvidenceFields({ url }: { url?: string }) {
  return <>
    <Field label="Public source URL"><input className={input} name="url" type="url" required defaultValue={url} /></Field>
    <Field label="Source title"><input className={input} name="title" required maxLength={250} /></Field>
    <div className="sm:col-span-2">
      <Field label="Exact public evidence excerpt"><textarea className={input} name="excerpt" required maxLength={6000} rows={3} /></Field>
    </div>
  </>;
}

const evidence = (form: FormData) => ({ url: field(form, "url"), title: field(form, "title"), excerpt: field(form, "excerpt") });

function start(event: FormEvent<HTMLFormElement>, execute: (form: FormData) => void) {
  event.preventDefault();
  execute(new FormData(event.currentTarget));
}

function ContactForm({ busy, save, target, contact }: { busy: boolean; save: Save; target: string; contact?: Contact }) {
  return <form className={layout} onSubmit={event => start(event, form => void save(target, {
    ...evidence(form), name: field(form, "name"), role: field(form, "role"), department: field(form, "department"),
    location: field(form, "location"), profile_url: field(form, "profile_url") || null, email: field(form, "email") || null,
    phone: field(form, "phone") || null, ...(contact ? { attested: form.has("attested") } : {})
  }, contact ? "PUT" : "POST"))}>
    <Field label="Full name"><input className={input} name="name" maxLength={200} required defaultValue={contact?.name} /></Field>
    <Field label="Professional role"><input className={input} name="role" maxLength={200} required defaultValue={contact?.title} /></Field>
    <Field label="Department"><input className={input} name="department" maxLength={100} defaultValue={contact?.metadata.department} /></Field>
    <Field label="Professional location"><input className={input} name="location" maxLength={200} defaultValue={contact?.location} /></Field>
    <Field label="Public profile URL"><input className={input} name="profile_url" type="url" defaultValue={contact?.linkedin_url} /></Field>
    <Field label="Public business email"><input className={input} name="email" type="email" defaultValue={contact?.email} /></Field>
    <Field label="Public business phone"><input className={input} name="phone" maxLength={40} defaultValue={contact?.metadata.phone} /></Field>
    <EvidenceFields url={contact?.metadata.source_url} />
    {contact && <label className="text-sm sm:col-span-2"><input type="checkbox" name="attested" required /> I reviewed this public source.</label>}
    <div><button className={primary} disabled={busy}>{contact ? "Save correction" : "Add professional contact"}</button></div>
  </form>;
}

function CompanyPanel({ dossier, opportunity, setOpportunity, ranked, busy, save, go }: {
  dossier: Dossier; opportunity: number; setOpportunity: (id: number) => void; ranked: Ranked[]; busy: boolean; save: Save;
  go: (contact: number) => string;
}) {
  const { company, research, contacts, opportunities } = dossier;
  const target = `${base}/companies/${company.id}`;
  return <div className="grid gap-5">
    <section className={panel}>
      <h2 className="text-xl font-bold">{company.name}</h2>
      <p className="mt-1 text-sm text-slate-600">{[company.industry, company.location, company.company_size].filter(Boolean).join(" · ")}</p>
      {company.description && <p className="mt-3 text-sm text-slate-700">{company.description}</p>}
      <div className="mt-3 flex flex-wrap gap-4 text-sm"><Source url={company.website}>Company website</Source>
        <Source url={company.careers_url}>Careers</Source><Link className={link} href="/watchlist">Company watchlist</Link>
        {company.watch_enabled && <span>Watching this company</span>}</div>
    </section>
    <section className={`${panel} space-y-4`}>
      <h2 className="text-lg font-bold">Research and hiring</h2>
      {research.length ? <ul className="grid gap-3">{research.map(item => <li key={item.id} className="rounded-xl bg-slate-50 p-4 text-sm">
        <p className="text-xs font-semibold text-slate-500">{human(item.topic)} · {human(item.confidence)} · {date(item.created_at)}</p>
        <Source url={item.source_url}>{item.source_title}</Source><p className="mt-1 whitespace-pre-wrap break-words">{item.excerpt}</p>
      </li>)}</ul> : <p className="text-sm text-slate-600">No company research has been saved.</p>}
      <Fold title="Save a cited company observation"><form className={layout} onSubmit={event => start(event, form =>
        void save(target + "/research", { ...evidence(form), topic: field(form, "topic") }))}>
        <Field label="Research topic"><Choices name="topic" values={["overview", "products", "engineering", "hiring", "locations", "programs", "recruitment"]} /></Field>
        <EvidenceFields /><div><button className={primary} disabled={busy}>Save source</button></div>
      </form></Fold>
      <Fold title="Refresh from a supported official listing"><form className={layout} onSubmit={event => start(event, form =>
        void save(target + "/refresh", { url: field(form, "url") }))}>
        <Field label="Official listing URL"><input name="url" type="url" required className={input} /></Field>
        <div className="self-end"><button className={secondary} disabled={busy}>Refresh research</button></div>
      </form></Fold>
      <Field label="Opportunity for contact recommendations"><select value={opportunity} className={input}
        onChange={event => setOpportunity(Number(event.target.value))}>
        <option value={0}>General company research</option>{opportunities.filter(job => !job.archived).map(job =>
          <option key={job.id} value={job.id}>{job.title} · {human(job.type)}</option>)}</select></Field>
      {opportunities.find(job => job.id === opportunity)?.source_url &&
        <Source url={opportunities.find(job => job.id === opportunity)?.source_url}>Original opportunity listing</Source>}
    </section>
    <section className={`${panel} space-y-4`}>
      <h2 className="text-lg font-bold">Professional contacts</h2>
      {opportunity > 0 && <div className="grid gap-3">
        {ranked.length ? ranked.map(item => <article key={item.id} className="rounded-xl border border-slate-200 p-4 text-sm">
          <Link href={go(item.id)} className={link}>{item.name}</Link> <span className="ml-2 font-semibold">{item.score}/100</span>
          <p>{item.title} · {human(item.association)}</p>
          <p className="my-1 text-slate-600">{item.reasons.join(" · ")}</p><p>{item.uncertainty}</p>
          <p className="mt-1 font-medium">{item.recommended_approach}</p>
        </article>) : <p className="text-sm text-slate-600">No eligible contacts are available for this company.</p>}
      </div>}
      {contacts.length > 0 && <ul className="divide-y divide-slate-100">{contacts.map(item => <li key={item.id}
        className="flex flex-wrap justify-between gap-2 py-2 text-sm">
        <Link className={link} href={go(item.id)}>{item.name}</Link><span>{item.title}</span>
        <span className="text-slate-600">{human(item.metadata.verification ?? "NOT_REVIEWED")}</span>
      </li>)}</ul>}
      <Fold title="Add a contact from a public source"><ContactForm target={target + "/contacts"} busy={busy} save={save} /></Fold>
      <Fold title="Discover from a supported company page">
        <form className={layout} onSubmit={event => start(event, form => void save(target + "/discover-official", { url: field(form, "url") }))}>
          <Field label="Official team or careers page URL"><input className={input} name="url" type="url" required /></Field>
          <div className="self-end"><button className={secondary} disabled={busy}>Look for public professional contacts</button></div>
        </form>
      </Fold>
      <Fold title="Import a cited contact CSV">
        <p className="mb-3 text-sm text-slate-600">Use up to 40 rows. Include name and role. Optional columns include department, location, profile_url, email and phone.</p>
        <form className={layout} onSubmit={event => start(event, form => void save(target + "/discover",
          { ...evidence(form), csv_text: field(form, "csv_text") }))}>
          <div className="sm:col-span-2"><Field label="CSV rows"><textarea className={input} name="csv_text" rows={4} required maxLength={24000} /></Field></div>
          <EvidenceFields /><div><button className={primary} disabled={busy}>Import contacts</button></div>
        </form>
      </Fold>
      <p className="text-sm text-slate-600">LinkedIn directory and inbox integrations require provider authorization. You can add a public profile URL and use manual handoff.</p>
    </section>
  </div>;
}

function Composer({ contact, dossier, opportunity, resumes, campaigns, busy, save, opened }: {
  contact: Contact; dossier?: Dossier; opportunity: number; resumes: Resume[]; campaigns: { id: number; name: string }[];
  busy: boolean; save: Save; opened: (id: number) => void;
}) {
  const [resume, setResume] = useState(0);
  return <section className={`${panel} space-y-3`}>
    <h2 className="text-lg font-bold">Prepare personalized outreach</h2>
    <p className="text-sm text-slate-600">Use company research and selected claims from an approved résumé. Review the resulting draft before approval.</p>
    <form className={layout} onSubmit={event => start(event, async form => {
      const result = await save(`${base}/contacts/${contact.id}/drafts`, {
        opportunity_id: number(form, "opportunity_id"), campaign_id: number(form, "campaign_id"),
        research_id: number(form, "research_id"), resume_id: resume || null, claim_ids: form.getAll("claim_ids").map(Number),
        channel: field(form, "channel"), kind: field(form, "kind"), tone: field(form, "tone"), length: field(form, "length"),
        motivation: field(form, "motivation"),
      }) as { id?: number } | undefined;
      if (result?.id) opened(result.id);
    })}>
      <Field label="Channel"><Choices name="channel" values={["EMAIL", "LINKEDIN"]} /></Field>
      <Field label="Message type"><Choices name="kind" values={["intro", "connection", "direct", "followup", "engineering", "research", "founder", "freelance"]} /></Field>
      <Field label="Tone"><Choices name="tone" values={["professional", "warm", "concise", "technical", "research", "startup", "formal"]} /></Field>
      <Field label="Length"><Choices name="length" values={["very_short", "short", "medium", "detailed"]} initial="short" /></Field>
      <Field label="Related opportunity"><select className={input} name="opportunity_id" defaultValue={opportunity}>
        <option value={0}>General outreach</option>{dossier?.opportunities.filter(job => !job.archived).map(job =>
          <option key={job.id} value={job.id}>{job.title}</option>)}
      </select></Field>
      <Field label="Campaign"><select className={input} name="campaign_id">
        <option value={0}>No campaign</option>{campaigns.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></Field>
      <Field label="Company research source"><select className={input} name="research_id">
        <option value={0}>No research quotation</option>{dossier?.research.map(item =>
          <option key={item.id} value={item.id}>{item.source_title}</option>)}
      </select></Field>
      <Field label="Approved résumé"><select className={input} value={resume} onChange={event => setResume(Number(event.target.value))}>
        <option value={0}>No résumé claims</option>{resumes.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
      </select></Field>
      {resume > 0 && <fieldset key={resume} className="grid gap-2 rounded-lg bg-slate-50 p-3 text-sm sm:col-span-2">
        <legend className="font-semibold">Approved claims to include</legend>
        {resumes.find(item => item.id === resume)?.items.map(item => <label key={item.id} className="flex gap-2">
          <input type="checkbox" name="claim_ids" value={item.id} /><span>{item.text}</span>
        </label>)}
      </fieldset>}
      <div className="sm:col-span-2"><Field label="Your reason for reaching out"><textarea className={input} name="motivation" maxLength={750} rows={3} /></Field></div>
      <div><button className={primary} disabled={busy}>Create draft</button></div>
    </form>
  </section>;
}

function DraftReview({ draft, busy, save }: { draft: Draft; busy: boolean; save: Save }) {
  const [confirmed, check] = useState(false);
  const [copyNote, setCopyNote] = useState("");
  const target = `${base}/messages/${draft.id}`;
  const canReview = Boolean(draft.digest && confirmed && !busy);
  const address = draft.review?.destination ?? "";
  const mailto = draft.channel === "EMAIL" && /^[^\s@]+@[^\s@]+$/.test(address)
    ? `mailto:${address.split("@").map(encodeURIComponent).join("@")}?subject=${encodeURIComponent(draft.subject || "")}&body=${encodeURIComponent(draft.body)}`
    : "";
  const act = (path: string, options = {}) => {
    check(false);
    void save(target + path, { digest: draft.digest, confirm: true, ...options });
  };
  const edit = ["DRAFT", "PENDING_APPROVAL", "APPROVED", "READY_TO_SEND"].includes(draft.status) && !draft.handoff_at;
  return <section className={`${panel} space-y-4`} aria-label="Outreach review">
    <div className="flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-bold">Outreach review</h2>
      <span data-testid="relationship-delivery-status" className="rounded-full bg-slate-100 px-3 py-1 text-sm font-semibold">{human(draft.status)}</span>
    </div>
    <dl className="grid gap-2 text-sm"><div><dt className="font-semibold">Recipient</dt><dd>{draft.contact.name}</dd></div>
      <div><dt className="font-semibold">Channel and destination</dt><dd className="break-all">{draft.channel} · {draft.review?.destination || "Verification required"}</dd></div>
      <div><dt className="font-semibold">Subject</dt><dd>{draft.subject || "No subject"}</dd></div>
      <div><dt className="font-semibold">Message body</dt><dd className="mt-1 whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3">{draft.body}</dd></div>
      <div><dt className="font-semibold">Attachments</dt><dd>None</dd></div>
      {draft.review?.research && <div><dt className="font-semibold">Company evidence</dt><dd>
        <Source url={draft.review.research.url}>{draft.review.research.title}</Source></dd></div>}
      {Boolean(draft.review?.evidence.length) && <div><dt className="font-semibold">Résumé evidence</dt><dd>
        <ul className="ml-5 list-disc">{draft.review?.evidence.map(item => <li key={item.claim_id}>{item.text}</li>)}</ul></dd></div>}
    </dl>
    {draft.issue && <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">{draft.issue}</p>}
    {draft.approved_at && <p className="text-sm">Approval recorded {date(draft.approved_at)}{!draft.approval_current && " · Review required again"}</p>}
    {edit && <Fold title="Edit draft">
      <form className="space-y-3" onSubmit={event => start(event, form =>
        void save(target, { subject: field(form, "subject"), body: field(form, "body") }, "PUT"))}>
        <Field label="Edit subject"><input name="subject" className={input} maxLength={200} defaultValue={draft.subject} /></Field>
        <Field label="Edit message"><textarea name="body" className={input} rows={6} maxLength={6000} defaultValue={draft.body} required /></Field>
        <button className={secondary} disabled={busy}>Save revised draft</button>
      </form>
    </Fold>}
    {edit && draft.status !== "DRAFT" && !draft.approval_current && draft.status !== "PENDING_APPROVAL" &&
      <p className="text-sm">Save revised wording to start a fresh approval.</p>}
    {["DRAFT", "PENDING_APPROVAL", "APPROVED", "READY_TO_SEND"].includes(draft.status) && <>
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={confirmed} onChange={event => check(event.target.checked)} />
        {draft.handoff_at ? "I sent this exact message myself outside OpportunityOS." : "I reviewed the exact recipient, content, and evidence for this action."}</label>
      <div className="flex flex-wrap gap-2">
        {draft.status === "DRAFT" && <button className={primary} disabled={!canReview} onClick={() => act("/decision/submit")}>Submit for review</button>}
        {draft.status === "PENDING_APPROVAL" && <>
          <button className={primary} disabled={!canReview} onClick={() => act("/decision/approve")}>Approve exact message</button>
          <button className={secondary} disabled={!canReview} onClick={() => act("/decision/reject")}>Reject draft</button>
        </>}
        {draft.status === "APPROVED" && <button className={primary} disabled={!canReview || !draft.approval_current}
          onClick={() => act("/decision/ready")}>Mark ready for delivery</button>}
        {draft.status === "READY_TO_SEND" && draft.handoff_at && <button className={primary} disabled={!canReview || !draft.approval_current}
          onClick={() => act("/manual-sent")}>Record manual send</button>}
        {draft.status === "READY_TO_SEND" && !draft.handoff_at && <>
          <button className={secondary} disabled={!canReview || !draft.approval_current}
            onClick={() => act("/delivery", { mode: "MANUAL" })}>Start manual handoff</button>
          {draft.channel === "EMAIL" && <button className={primary} disabled={!canReview || !draft.approval_current || !draft.smtp_available}
            onClick={() => act("/delivery", { mode: "SMTP" })}>Send via configured SMTP</button>}
        </>}
      </div>
    </>}
    {draft.handoff_at && draft.status === "READY_TO_SEND" && draft.approval_current && <div className="space-y-2 rounded-lg bg-blue-50 p-3 text-sm">
      <p>Handoff started. Send manually and return here to record it.</p>
      {draft.channel === "LINKEDIN" ? <Source url={draft.review?.destination}>Open professional profile</Source>
        : mailto && mailto.length < 1900 ? <a href={mailto} className={link}>Open email draft</a> : <p className="break-all">{address}</p>}
      <div><button className={secondary} onClick={async () => {
        try { await navigator.clipboard.writeText(draft.body); setCopyNote("Message copied."); }
        catch { setCopyNote("Select the text in the message preview to copy it."); }
      }}>Copy message body</button> <span role="status">{copyNote}</span></div>
    </div>}
    {["DELIVERY_STARTED", "DELIVERY_UNKNOWN"].includes(draft.status) &&
      <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">Check the provider before sending additional messages. Automatic retry is disabled.</p>}
    {(draft.status === "DELIVERY_UNKNOWN" || draft.status === "DELIVERY_STARTED" ||
      (draft.status === "READY_TO_SEND" && draft.handoff_at)) && <Fold title="Reconcile delivery status">
      <form className={layout} onSubmit={event => start(event, form => void save(target + "/reconcile", {
        digest: draft.approved_digest, confirm: form.has("confirmed"), outcome: field(form, "outcome"), note: field(form, "note"),
      }))}>
        <Field label="Observed outcome"><Choices name="outcome" values={["NOT_SENT", "SENT"]} /></Field>
        <Field label="What did you verify?"><input name="note" className={input} minLength={8} maxLength={500} required /></Field>
        <label className="text-sm sm:col-span-2"><input type="checkbox" name="confirmed" required /> I checked the sending service or my sent messages.</label>
        <div><button className={secondary} disabled={busy}>Record observed outcome</button></div>
      </form>
    </Fold>}
  </section>;
}

function ContactPanel({ profile, busy, save, opportunity, draftLink }: {
  profile: Profile; busy: boolean; save: Save; opportunity: number; draftLink: (id: number) => string;
}) {
  const { contact, messages, events, reminders, applications } = profile;
  const meta = contact.metadata;
  const target = `${base}/contacts/${contact.id}`;
  const sent = messages.filter(item => item.status === "SENT");
  const [responseChannel, setResponseChannel] = useState("EMAIL");
  return <div className="grid gap-5">
    <section className={`${panel} space-y-3`}>
      <h2 className="text-xl font-bold">{contact.name}</h2>
      <p className="text-sm text-slate-600">{[contact.title, meta.department, contact.location].filter(Boolean).join(" · ")}</p>
      <p className="text-sm font-semibold">{human(contact.status)} · {human(meta.verification ?? "NEEDS_VERIFICATION")}</p>
      {profile.blocked && <p className="rounded-lg bg-red-50 p-3 text-sm font-semibold text-red-800">Outreach is blocked for this contact.</p>}
      <div className="flex flex-wrap gap-3 text-sm"><Source url={contact.linkedin_url}>Professional profile</Source>
        <Source url={meta.source_url}>Discovery evidence</Source><Source url={meta.verification_url}>Verification evidence</Source></div>
      {profile.opportunities?.map(item => <Link key={item.id} className={`block text-sm ${link}`}
        href={`/relationships?company=${contact.company_id}&contact=${contact.id}&opportunity=${item.id}`}>{item.title}</Link>)}
      {meta.verified_at && <p className="text-sm">Reviewed {date(meta.verified_at)}</p>}
      {contact.email && <p className="break-all text-sm">{contact.email} · syntax {human(meta.email_domain_syntax || "UNKNOWN")} ·
        MX {human(meta.email_mx || "NOT_CHECKED")} · deliverability {human(meta.mailbox_deliverability || "NOT_CHECKED")}</p>}
      {contact.email && ["USER_CONFIRMED", "SOURCE_VERIFIED"].includes(meta.verification ?? "") && <div>
        <button className={secondary} disabled={busy} onClick={() => void save(target + "/mx", {})}>Check business email domain</button>
      </div>}
      {meta.phone && <p className="text-sm">Public business phone {meta.phone}</p>}
      <Fold title="Verify professional contact">
        <form className={layout} onSubmit={event => start(event, form => void save(target + "/verify", {
          state: field(form, "state"), attested: form.has("attested"), evidence: evidence(form),
        }))}>
          <Field label="Verification decision"><Choices name="state" values={["USER_CONFIRMED", "NEEDS_VERIFICATION", "OUTDATED",
            "CONFLICTING_INFORMATION", "INVALID", "ARCHIVED"]} /></Field>
          <EvidenceFields url={meta.source_url} />
          <label className="text-sm sm:col-span-2"><input name="attested" type="checkbox" required /> I reviewed the source and confirmed the name, role and contact details.</label>
          <div><button className={primary} disabled={busy}>Save verification</button></div>
        </form>
      </Fold>
      <Fold title="Correct contact information"><ContactForm busy={busy} save={save} target={target + "/details"} contact={contact} /></Fold>
      <Fold title="Edit relationship and contact rules">
        <form className={layout} onSubmit={event => start(event, form => void save(target + "/relationship", {
          stage: field(form, "stage"), notes: field(form, "notes"), tags: field(form, "tags").split(",").map(tag => tag.trim()).filter(Boolean),
          watch: form.has("watch"), cooldown_days: number(form, "cooldown_days"), max_followups: Number(field(form, "max_followups")),
        }, "PUT"))}>
          <Field label="Relationship stage"><Choices name="stage" values={stages.includes(contact.status) ? stages : [contact.status, ...stages]}
            initial={contact.status} /></Field>
          <Field label="Tags, comma separated"><input className={input} name="tags" defaultValue={meta.tags?.join(", ")} /></Field>
          <Field label="Cooldown days"><input className={input} name="cooldown_days" type="number" min={1} max={365} required defaultValue={meta.cooldown_days ?? 7} /></Field>
          <Field label="Maximum follow-up reminders"><input className={input} name="max_followups" type="number" min={0} max={5} required defaultValue={meta.max_followups ?? 2} /></Field>
          <div className="sm:col-span-2"><Field label="Private relationship notes"><textarea className={input} name="notes" defaultValue={contact.notes} maxLength={3000} rows={3} /></Field></div>
          <label className="text-sm"><input name="watch" type="checkbox" defaultChecked={meta.watch} /> Watch this contact</label>
          <div><button className={primary} disabled={busy}>Save relationship</button></div>
        </form>
      </Fold>
      {opportunity > 0 && <Fold title="Associate contact with selected opportunity">
        <form className={layout} onSubmit={event => start(event, form => void save(target + "/associate",
          { opportunity_id: opportunity, reason: field(form, "reason") }))}>
          <Field label="Reason or evidence"><input className={input} name="reason" required maxLength={500} /></Field>
          <div className="self-end"><button className={primary} disabled={busy}>Link opportunity</button></div>
        </form>
      </Fold>}
    </section>
    <section className={`${panel} space-y-3`}>
      <h2 className="text-lg font-bold">Messages and follow-ups</h2>
      {messages.length === 0 && <p className="text-sm text-slate-600">No messages recorded.</p>}
      {messages.map(item => <div key={item.id} className="flex flex-wrap justify-between gap-2 border-b border-slate-100 pb-2 text-sm">
        <Link className={link} href={item.managed ? draftLink(item.id) : "/outreach"}>{item.subject || "Untitled message"}</Link>
        <span>{human(item.channel)} · {human(item.status)}</span>
      </div>)}
      <Fold title="Record a response or note">
        <form className={layout} onSubmit={event => start(event, form => void save(target + "/responses", {
          message_id: number(form, "message_id"), application_id: number(form, "application_id"), outcome: field(form, "outcome"),
          channel: responseChannel, summary: field(form, "summary"),
          occurred_at: field(form, "occurred_at") ? new Date(field(form, "occurred_at")).toISOString() : null,
        }))}>
          <Field label="Response outcome"><Choices name="outcome" values={outcomes} /></Field>
          <Field label="Response channel"><select className={input} value={responseChannel} onChange={event => setResponseChannel(event.target.value)}>
            {["EMAIL", "LINKEDIN", "OTHER"].map(channel => <option key={channel}>{channel}</option>)}</select></Field>
          <Field label="Related sent message"><select className={input} name="message_id" key={responseChannel}>
            <option value={0}>No linked message</option>{sent.filter(item => item.channel === responseChannel).map(item =>
              <option key={item.id} value={item.id}>{item.subject}</option>)}
          </select></Field>
          <Field label="Response date and time"><input className={input} type="datetime-local" name="occurred_at" /></Field>
          {applications.length > 0 && <Field label="Linked application"><select name="application_id" className={input}>
            <option value={0}>No linked application</option>{applications.map(item => <option value={item.id} key={item.id}>
              Application {item.id} · {human(item.status)}
            </option>)}
          </select></Field>}
          <div className="sm:col-span-2"><Field label="Response summary"><textarea className={input} name="summary" required maxLength={2000} /></Field></div>
          <div><button className={primary} disabled={busy}>Save response</button></div>
        </form>
      </Fold>
      {sent.length > 0 && <Fold title="Schedule a follow-up reminder">
        <form className={layout} onSubmit={event => start(event, form => void save(target + "/followups",
          { message_id: number(form, "message_id"), business_days: number(form, "business_days") }))}>
          <Field label="Sent message"><select className={input} name="message_id">
            {sent.map(item => <option key={item.id} value={item.id}>{item.subject}</option>)}</select></Field>
          <Field label="Business days"><input className={input} name="business_days" type="number" min={1} max={60} defaultValue={7} required /></Field>
          <div><button className={primary} disabled={busy || profile.blocked}>Schedule reminder</button></div>
        </form>
      </Fold>}
      {reminders.map(item => <p className="text-sm" key={item.id}>{date(item.scheduled_for)} · {human(item.status)}</p>)}
      <div className="flex flex-wrap gap-3 text-sm"><Link className={link} href="/follow-ups">Follow-up queue</Link>
        <Link className={link} href="/campaigns">Campaigns</Link>
        {applications.map(item => <Link key={item.id} href={`/applications/${item.id}`} className={link}>Application · {human(item.status)}</Link>)}</div>
    </section>
    <section className={panel}><h2 className="text-lg font-bold">Relationship history</h2>
      {events.length === 0 ? <p className="mt-2 text-sm text-slate-600">No activity recorded.</p> :
        <ol className="mt-3 space-y-3">{events.map(item => <li key={item.id} className="border-l-2 border-blue-200 pl-3 text-sm">
          <p className="font-semibold">{human(item.type)}</p><p className="text-xs text-slate-500">{date(item.occurred_at)}</p>
          {item.content && <p className="mt-1 break-words whitespace-pre-wrap">{item.content}</p>}
          {item.metadata?.next_action && <p className="mt-1 font-semibold">{item.metadata.next_action}</p>}
          <Source url={item.metadata?.source}>Open source</Source>
          {item.metadata?.application_id && <Link className={link} href={`/applications/${item.metadata.application_id}`}>Open application</Link>}
        </li>)}</ol>}
    </section>
  </div>;
}

export default function RelationshipWorkspace({ companyId, contactId, messageId, opportunityId }: {
  companyId: number; contactId: number; messageId: number; opportunityId: number;
}) {
  const [companies, setCompanies] = useState<Company[]>([]);
  const [watched, setWatched] = useState<Contact[]>([]);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [dossier, setDossier] = useState<Dossier>();
  const [profile, setProfile] = useState<Profile>();
  const [draft, setDraft] = useState<Draft>();
  const [activeDraft, openDraft] = useState(messageId);
  const [opportunity, setOpportunity] = useState(opportunityId);
  const [ranked, setRanked] = useState<Ranked[]>([]);
  const [resumes, setResumes] = useState<Resume[]>([]);
  const [campaigns, setCampaigns] = useState<{ id: number; name: string }[]>([]);
  const [campaign, setCampaign] = useState(0);
  const [analytics, setAnalytics] = useState<CampaignSummary>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, reload] = useState(0);
  const currentContact = contactId || draft?.contact.id || 0;
  const currentCompany = companyId || profile?.contact.company_id || draft?.contact.company_id || 0;
  const company = dossier?.company.id === currentCompany ? dossier : undefined;
  const person = profile?.contact.id === currentContact ? profile : undefined;
  const failure = (value: unknown) => setError(value instanceof Error ? value.message : "The workspace request failed.");
  useEffect(() => {
    const controller = new AbortController();
    request<Company[]>(`${base}?q=${encodeURIComponent(query)}&offset=${page * 25}`, { signal: controller.signal })
      .then(setCompanies).catch(error => { if (!controller.signal.aborted) failure(error); });
    return () => controller.abort();
  }, [page, query]);
  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    const report = (error: unknown) => { if (!controller.signal.aborted) failure(error); };
    if (currentCompany) request<Dossier>(`${base}/companies/${currentCompany}`, options).then(setDossier).catch(report);
    if (currentContact) request<Profile>(`${base}/contacts/${currentContact}`, options).then(setProfile).catch(report);
    if (activeDraft) request<Draft>(`${base}/messages/${activeDraft}`, options).then(setDraft).catch(report);
    if (opportunity) request<Ranked[]>(`${base}/opportunities/${opportunity}/contacts`, options).then(setRanked).catch(report);
    return () => controller.abort();
  }, [activeDraft, currentContact, currentCompany, opportunity, revision]);
  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    if (currentContact) request<Resume[]>(base + "/evidence", options).then(setResumes).catch(() => {});
    request<{ campaigns: { id: number; name: string }[] }>("/campaigns", options).then(result => {
      setCampaigns(result.campaigns);
    }).catch(() => {});
    return () => controller.abort();
  }, [currentContact]);
  useEffect(() => {
    if (!campaign) return;
    const controller = new AbortController();
    request<CampaignSummary>(`${base}/campaigns/${campaign}`, { signal: controller.signal })
      .then(setAnalytics).catch(error => { if (!controller.signal.aborted) failure(error); });
    return () => controller.abort();
  }, [campaign, revision]);
  useEffect(() => {
    const controller = new AbortController();
    request<Contact[]>(base + "/watch", { signal: controller.signal }).then(setWatched).catch(() => {});
    return () => controller.abort();
  }, [revision]);
  const save: Save = async (path, body, method = "POST") => {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await request<unknown>(path, { method, body: JSON.stringify(body) });
      reload(value => value + 1);
      setNotice("Saved.");
      return result;
    } catch (error) {
      failure(error);
      reload(value => value + 1);
    } finally {
      setBusy(false);
    }
  };
  function location(contact?: number, message?: number) {
    const params = new URLSearchParams();
    if (currentCompany) params.set("company", String(currentCompany));
    if (contact) params.set("contact", String(contact));
    if (opportunity) params.set("opportunity", String(opportunity));
    if (message) params.set("message", String(message));
    return `${base}?${params}`;
  }
  return <div className="mx-auto max-w-[1440px] space-y-5 px-4 py-6 sm:px-7">
    <header>
      <h1 className="text-2xl font-bold tracking-tight sm:text-3xl">Company and recruiter intelligence</h1>
      <p className="mt-1 text-sm text-slate-600">Research companies, verify public professional contacts, and manage outreach.</p>
    </header>
    {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-sm text-red-800">{error}</p>}
    {notice && <p role="status" className="rounded-lg bg-blue-50 p-3 text-sm text-blue-900">{notice}</p>}
    <div className="grid items-start gap-5 xl:grid-cols-[235px_minmax(0,1fr)]">
      <section className={`${panel} space-y-3`}>
        <h2 className="font-bold">Find a company</h2>
        <form className="flex gap-2 xl:flex-col" onSubmit={event => { event.preventDefault(); setQuery(search); setPage(0); }}>
          <input className={input} aria-label="Search company name" value={search} onChange={event => setSearch(event.target.value)} maxLength={160} />
          <button className={`${primary} shrink-0 whitespace-nowrap`}>Search</button>
        </form>
        <ul className="grid max-h-60 gap-1 overflow-auto xl:max-h-none">{companies.map(item => <li key={item.id}>
          <Link href={`${base}?company=${item.id}`} aria-current={currentCompany === item.id ? "page" : undefined}
            className={`block break-words rounded-lg px-2 py-1.5 text-sm hover:bg-blue-50 ${currentCompany === item.id ? "bg-blue-100 font-semibold" : ""}`}
          >{item.name}</Link>
        </li>)}</ul>
        {companies.length === 0 && <p className="text-sm text-slate-600">No companies found.</p>}
        <div className="flex flex-wrap gap-2">{page > 0 && <button className={secondary} onClick={() => setPage(page - 1)}>Previous</button>}
          {companies.length === 25 && <button className={secondary} onClick={() => setPage(page + 1)}>Next</button>}</div>
        <div className="flex flex-wrap gap-3 text-sm"><Link href="/watchlist" className={link}>Company watchlist</Link>
          <Link href="/outreach" className={link}>Outreach queue</Link></div>
        {watched.length > 0 && <div className="border-t border-slate-100 pt-3 text-sm">
          <h3 className="font-semibold">Watched contacts</h3>
          <ul className="mt-2 grid gap-2">{watched.map(item => <li key={item.id}>
            <Link className={link} href={`/relationships?company=${item.company_id}&contact=${item.id}`}>{item.name}</Link>
          </li>)}</ul>
        </div>}
      </section>
      <div className="grid min-w-0 gap-5">
        {company && <CompanyPanel dossier={company} opportunity={opportunity} setOpportunity={setOpportunity}
          ranked={ranked} busy={busy} save={save} go={id => location(id)} />}
        {person && <ContactPanel key={person.contact.id} profile={person} busy={busy} save={save}
          opportunity={opportunity} draftLink={id => location(person.contact.id, id)} />}
        {person && !person.blocked && <Composer key={person.contact.id + ":" + opportunity} contact={person.contact} dossier={company}
          opportunity={opportunity} resumes={resumes} campaigns={campaigns} busy={busy} save={save} opened={openDraft} />}
        {draft?.id === activeDraft && <DraftReview key={`${draft.id}:${draft.digest}:${draft.status}:${draft.handoff_at}`} draft={draft} busy={busy} save={save} />}
        {!currentCompany && !currentContact && !activeDraft && <section className={panel}>
          <p className="text-sm text-slate-600">Select a company to view its opportunities, research sources, and professional contacts.</p>
        </section>}
        {campaigns.length > 0 && <section className={`${panel} space-y-3`}>
          <h2 className="text-lg font-bold">Campaign outreach analytics</h2>
          <Field label="View campaign"><select className={input} value={campaign} onChange={event => {
            setAnalytics(undefined); setCampaign(Number(event.target.value));
          }}><option value={0}>Select a campaign</option>{campaigns.map(item =>
            <option key={item.id} value={item.id}>{item.name}</option>)}</select></Field>
          {analytics && <div className="space-y-2 text-sm">
            {analytics.target_description && <p>{analytics.target_description}</p>}
            <p className="font-semibold">Message states</p>
            <p>{Object.entries(analytics.states).map(([state, count]) => `${human(state)} ${count}`).join(" · ") || "No messages"}</p>
            <p className="font-semibold">Response outcomes</p>
            <p>{Object.entries(analytics.responses).map(([state, count]) => `${human(state.replace(/^RESPONSE_/, ""))} ${count}`).join(" · ") || "No responses"}</p>
            <p>Upcoming reminders {analytics.upcoming_followups}</p>
          </div>}
        </section>}
      </div>
    </div>
  </div>;
}
