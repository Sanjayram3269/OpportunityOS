"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { request } from "@/lib/api";

const control = "w-full rounded-lg border border-slate-300 p-2 text-sm";
const button = "rounded-lg border border-slate-300 px-3 py-2 text-sm font-medium disabled:opacity-40";
const primary = "rounded-lg bg-blue-600 px-3 py-2 text-sm font-medium text-white disabled:opacity-40";
const kinds = ["text", "email", "phone", "date", "number", "select", "multi-select", "checkbox", "radio", "file", "long-text"];

type FormField = { label: string; kind: string; required: boolean; options: string[]; answer: string };
type Interview = { scheduled_at: string; kind: string; interviewer: string; notes: string; feedback: string; outcome: string };
type Draft = {
  instructions: string; fields: FormField[]; motivation: string; letter: string; proposal: string;
  scope: string; pricing: string; deliverables: string; milestones: string; contract_status: string;
  resume_export_id: number | null; interviews: Interview[]; archived: boolean;
};
type Packet = {
  status: string; tracking_status: string; draft: Draft; digest: string; blockers: string[];
  attachment_error: string | null; approved_at: string | null;
  submission: { status: string; packet: { destination: string; fields: FormField[] }; receipt: { reference: string } | null } | null;
  exports: Array<{ id: number; version_id: number; label: string; template: string; format: string }>;
  snapshot: {
    role: string; company: string; destination: string | null; opportunity_id: number; type: string;
    provider?: string;
    requirements: Array<{ field: string; value: unknown; source: string | null; status: string }>;
    eligibility: Record<string, string>;
    fields: Array<FormField & { suggestion: string | number | null }>;
    resume: { id: number; version_id: number; hash: string } | null;
  };
};
type Event = { id: number; label: string; occurred_at: string };

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
    <h2 className="text-lg font-semibold">{title}</h2>{children}
  </section>;
}

export default function ApplicationPacket({ id }: { id: string }) {
  const path = "/application-workspace/" + id;
  const [data, setData] = useState<Packet>();
  const [draft, setDraft] = useState<Draft>();
  const [events, setEvents] = useState<Event[]>([]);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const [receipt, setReceipt] = useState("");
  const [formFile, setFormFile] = useState<File>();
  const [style, setStyle] = useState("professional");
  const [length, setLength] = useState("medium");
  const [reminderKind, setReminderKind] = useState("recruiter");
  const [reminderDate, setReminderDate] = useState("");
  useEffect(() => {
    let active = true;
    Promise.all([request<Packet>(path), request<{ events: Event[] }>("/applications/" + id + "/timeline")])
      .then(([packet, timeline]) => {
        if (!active) return;
        setData(packet);
        setDraft(packet.draft);
        setEvents(timeline.events);
      }).catch(e => { if (active) setError(e.message); });
    return () => { active = false; };
  }, [path, id]);
  const sameDraft = !!data && JSON.stringify(data.draft) === JSON.stringify(draft);
  function update<K extends keyof Draft>(field: K, value: Draft[K]) {
    setDraft(current => current && { ...current, [field]: value });
    setConfirm(false);
  }
  function changeField(index: number, patch: Partial<FormField>) {
    if (draft) update("fields", draft.fields.map((field, i) => i === index ? { ...field, ...patch } : field));
  }
  async function run(work: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try { await work(); } catch (e) { setError(e instanceof Error ? e.message : "Request failed"); }
    finally { setBusy(false); }
  }
  async function refresh(packet: Packet) {
    setData(packet);
    setDraft(packet.draft);
    setConfirm(false);
    setEvents((await request<{ events: Event[] }>("/applications/" + id + "/timeline")).events);
  }
  function mutate(action: string, body: unknown, method = "POST") {
    return request<Packet>(path + action, { method, body: JSON.stringify(body) });
  }
  const textArea = (key: "instructions" | "motivation" | "letter" | "proposal" | "scope" | "pricing" | "deliverables" | "milestones" | "contract_status", label: string) => (
    <label className="block text-sm font-medium">{label}
      <textarea className={control} rows={key === "letter" || key === "proposal" ? 7 : 3}
        value={draft?.[key] || ""} onChange={e => update(key, e.target.value)} />
    </label>
  );
  async function generate(kind: "answer" | "letter" | "proposal", index?: number) {
    const result = await request<{ text: string; evidence: string[]; missing?: string }>(path + "/generate", {
      method: "POST", body: JSON.stringify({ kind, style, length, question: index === undefined ? "" : draft?.fields[index].label }),
    });
    if (!result.text) { setNotice(result.missing || "More evidence is needed."); return; }
    if (kind === "answer" && index !== undefined) changeField(index, { answer: result.text });
    else if (kind !== "answer") update(kind, result.text);
    setNotice("Draft generated for review. Evidence: " + result.evidence.join(", "));
  }
  async function extractForm() {
    if (!draft) return;
    const body = new FormData();
    body.set("pasted", draft.instructions);
    if (formFile) body.set("file", formFile);
    const response = await fetch("/api/bff" + path + "/form", { method: "POST", body });
    if (!response.ok) throw new Error("Form import failed. Check the file type and the 2 MB limit.");
    const result: { fields: FormField[]; instructions: string; source: string; warnings: string[] } = await response.json();
    const labels = new Set(draft.fields.map(field => field.label.toLowerCase()));
    const fields = result.fields.filter(field => !labels.has(field.label.toLowerCase()));
    setDraft({ ...draft, instructions: result.instructions, fields: [...draft.fields, ...fields].slice(0, 40) });
    setConfirm(false);
    setNotice([result.source + " · " + fields.length + " new field candidates. Review their labels and required status.", ...result.warnings].join(" "));
  }
  if (!data || !draft) return <p role={error ? "alert" : "status"}>{error || "Loading application…"}</p>;

  const canEdit = !data.submission;
  const canReview = canEdit && ["NOT_APPLIED", "READY"].includes(data.tracking_status) && !draft.archived;
  const snapshot = data.snapshot;
  return <div className="mx-auto max-w-5xl space-y-5 min-w-0">
    <Link className="text-blue-700 underline text-sm" href="/applications">All applications</Link>
    <header className="space-y-2">
      <p className="text-sm text-gray-500">{snapshot.company}</p>
      <h1 className="text-3xl font-semibold break-words">{snapshot.role}</h1>
      <p className="text-sm">Preparation: {data.status.replaceAll("_", " ")} · Tracker: {data.tracking_status.replaceAll("_", " ")}</p>
      <Link className="text-sm text-blue-700 underline" href={"/internships/" + snapshot.opportunity_id}>Opportunity details and lifecycle tracker</Link>
    </header>
    {error && <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-800">{error}</p>}
    {notice && <p role="status" className="rounded-lg bg-blue-50 p-3 text-blue-800 break-words">{notice}</p>}
    <Section title="Requirements and eligibility">
      {snapshot.destination && <a className="underline text-sm text-blue-700" href={snapshot.destination} target="_blank" rel="noopener noreferrer">Inspect the recorded employer portal ↗</a>}
      <ul className="grid gap-2 sm:grid-cols-2 text-sm">{Object.entries(snapshot.eligibility).map(([key, value]) =>
        <li key={key}>{key.replaceAll("_", " ")} · {value.replaceAll("_", " ")}</li>)}</ul>
      <details><summary className="cursor-pointer text-sm font-medium">Requirements and sources ({snapshot.requirements.length})</summary>
        <ul className="space-y-2 mt-3 text-sm">{snapshot.requirements.map((item, index) => <li className="break-words" key={index}>
          <strong>{item.field.replaceAll("_", " ")}</strong> · {typeof item.value === "string" ? item.value : JSON.stringify(item.value)}
          <p className="text-xs text-gray-500 break-all">{item.status} · {item.source || "Source unavailable"}</p>
        </li>)}</ul>
      </details>
    </Section>
    <fieldset disabled={busy || !canEdit} className="space-y-5 min-w-0">
      <Section title="Résumé attachment">
        {data.attachment_error && <p className="text-red-700 text-sm">{data.attachment_error}</p>}
        <label className="block text-sm">Approved résumé export
          <select className={control} value={draft.resume_export_id || ""} onChange={e => update("resume_export_id", Number(e.target.value) || null)}>
            <option value="">Choose an approved export</option>
            {data.exports.map(item => <option key={item.id} value={item.id}>{item.label} · {item.template} · {item.format.toUpperCase()} · v{item.version_id}</option>)}
          </select>
        </label>
        <Link className="text-blue-700 text-sm underline" href={"/resumes?opportunity=" + snapshot.opportunity_id}>Open Resume Workspace</Link>
        {snapshot.resume && <a className="block text-sm underline" href={"/api/bff/resumes/exports/" + snapshot.resume.id}>Download saved résumé attachment</a>}
      </Section>
      <Section title="Form preparation and application answers">
        <p className="text-sm text-gray-500">Copy instructions and questions from the employer’s portal. Review profile suggestions before using them.</p>
        {textArea("instructions", "Application instructions")}
        <label className="block text-sm">Optional form file (PDF, DOCX or CSV)
          <input className={control} type="file" accept=".pdf,.docx,.csv" onChange={e => setFormFile(e.target.files?.[0])} />
        </label>
        <button className={button} disabled={!formFile && !draft.instructions.trim()}
          onClick={() => void run(extractForm)}>Extract candidate form fields</button>
        <label className="block text-sm">Draft length
          <select className={control} value={length} onChange={e => setLength(e.target.value)}>
            <option value="short">Short</option><option value="medium">Medium</option><option value="detailed">Detailed</option>
          </select>
        </label>
        {draft.fields.map((field, index) => {
          const previous = snapshot.fields[index];
          const suggestion = previous?.label === field.label ? previous.suggestion : null;
          return <div key={index} className="space-y-2 rounded-lg border border-slate-200 p-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <label className="text-sm">Question or field label<input className={control} value={field.label} onChange={e => changeField(index, { label: e.target.value })} /></label>
              <label className="text-sm">Field type<select className={control} value={field.kind} onChange={e => changeField(index, { kind: e.target.value })}>{kinds.map(kind => <option key={kind}>{kind}</option>)}</select></label>
            </div>
            {["select", "multi-select", "radio"].includes(field.kind) && <label className="block text-sm">Options, separated by commas
              <input className={control} value={field.options.join(",")} onChange={e => changeField(index, { options: e.target.value.split(",") })} />
            </label>}
            <label className="flex gap-2 text-sm"><input type="checkbox" checked={field.required} onChange={e => changeField(index, { required: e.target.checked })} /> Required</label>
            <label className="block text-sm">Reviewed value<textarea className={control} value={field.answer} onChange={e => changeField(index, { answer: e.target.value })} /></label>
            <div className="flex flex-wrap gap-2">
              {suggestion != null && <button className={button} onClick={() => changeField(index, { answer: String(suggestion) })}>Use saved profile value</button>}
              <button className={button} disabled={!sameDraft} onClick={() => void run(() => generate("answer", index))}>Draft from evidence</button>
              <button className={button} disabled={!field.answer} onClick={() => void run(async () => {
                await navigator.clipboard.writeText(field.answer); setNotice("Field value copied.");
              })}>Copy field value</button>
              <button className={button} onClick={() => update("fields", draft.fields.filter((_, i) => i !== index))}>Remove field</button>
            </div>
          </div>;
        })}
        <button className={button} disabled={draft.fields.length >= 40} onClick={() => update("fields", [...draft.fields, { label: "", kind: "text", required: true, options: [], answer: "" }])}>Add form field</button>
      </Section>
      <Section title="Cover letter">
        {textArea("motivation", "Your reason for applying")}
        <label className="block text-sm">Letter style<select className={control} value={style} onChange={e => setStyle(e.target.value)}>
          <option value="professional">Professional</option><option value="technical">Technical</option><option value="research">Research</option>
          <option value="startup">Startup</option><option value="concise">Concise</option>
        </select></label>
        <button className={button} disabled={!sameDraft} onClick={() => void run(() => generate("letter"))}>Generate cover letter</button>
        {textArea("letter", "Cover letter text")}
      </Section>
      {["FREELANCE", "CONTRACT"].includes(snapshot.type) && <Section title="Freelance proposal">
        {textArea("scope", "Scope and timeline")}{textArea("deliverables", "Deliverables")}{textArea("milestones", "Milestones")}
        {textArea("pricing", "Budget and payment terms")}{textArea("contract_status", "Contract status")}
        <button className={button} disabled={!sameDraft} onClick={() => void run(() => generate("proposal"))}>Generate proposal</button>
        {textArea("proposal", "Proposal text")}
      </Section>}
    </fieldset>
    <Section title="Review, approval and portal handoff">
      <p className="text-sm break-all">{snapshot.provider || "Employer portal"} · Manual submission · {snapshot.destination || "No HTTPS destination recorded"}</p>
      {data.blockers.length > 0 && <ul className="list-disc pl-5 text-sm text-amber-800">{data.blockers.map((item, i) => <li key={i}>{item}</li>)}</ul>}
      <details><summary className="cursor-pointer text-sm font-medium">Inspect the exact saved review snapshot</summary>
        <pre className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-xs">{JSON.stringify(snapshot, null, 2)}</pre>
      </details>
      {!sameDraft && <p className="text-sm text-amber-800">Save your changes to update the review snapshot.</p>}
      {canReview && <label className="flex gap-2 text-sm"><input type="checkbox" checked={confirm} onChange={e => setConfirm(e.target.checked)} />
        {data.status === "APPROVED" ? "I confirm this exact approved packet for manual completion in the portal." : "I reviewed the current packet, destination and unresolved eligibility information."}
      </label>}
      <div className="flex flex-wrap gap-2">
        {canReview && data.status !== "APPROVED" && <button className={primary} disabled={busy || !sameDraft || !confirm || data.blockers.length > 0}
          onClick={() => void run(async () => refresh(await mutate(data.status === "PENDING_APPROVAL" ? "/approve" : "/review", { digest: data.digest, confirm })))}>
          {data.status === "PENDING_APPROVAL" ? "Approve this snapshot" : "Request approval"}
        </button>}
        {canReview && data.status === "APPROVED" && <button className={primary} disabled={busy || !sameDraft || !confirm} onClick={() => void run(async () => {
          await mutate("/handoff", { digest: data.digest, confirm, key: crypto.randomUUID() });
          await refresh(await request<Packet>(path));
        })}>Confirm manual portal handoff</button>}
        {data.approved_at && draft.letter && ["pdf", "docx"].map(format => <a className={button} key={format} href={"/api/bff" + path + "/letter/" + format}>Download letter {format.toUpperCase()}</a>)}
        {data.submission && <a className={button} href={data.submission.packet.destination} target="_blank" rel="noopener noreferrer">Open approved employer portal ↗</a>}
      </div>
      {data.submission && <details>
        <summary className="cursor-pointer text-sm font-medium">Approved field-by-field guide</summary>
        <dl className="mt-3 space-y-3 text-sm">{data.submission.packet.fields.map((field, index) =>
          <div className="rounded-lg border p-3" key={index}>
            <dt className="font-medium">{field.label}</dt>
            <dd className="whitespace-pre-wrap break-words">{field.answer || "Use the approved attachment or leave optional field blank"}</dd>
            {field.answer && <button className={button} onClick={() => void run(async () => {
              await navigator.clipboard.writeText(field.answer); setNotice("Approved field value copied.");
            })}>Copy approved value</button>}
          </div>
        )}</dl>
      </details>}
      {data.submission?.status === "CONFIRMATION_PENDING" && <form className="space-y-3" onSubmit={e => {
        e.preventDefault(); void run(async () => refresh(await mutate("/receipt", { confirm: true, reference: receipt })));
      }}>
        <p className="text-sm">Verify acceptance in the employer portal or its confirmation email before recording a receipt.</p>
        <label className="block text-sm">Confirmation reference<input required className={control} value={receipt} onChange={e => setReceipt(e.target.value)} /></label>
        <button className={primary} disabled={busy || !receipt.trim()}>Confirm portal accepted and record receipt</button>
      </form>}
      {data.submission?.receipt && <p className="text-sm break-words">User-reported receipt: {data.submission.receipt.reference}</p>}
    </Section>
    <Section title="Interviews and tracking">
      <div className="grid items-end gap-3 sm:grid-cols-3">
        <label className="text-sm">Reminder type
          <select className={control} value={reminderKind} onChange={e => setReminderKind(e.target.value)}>
            {["recruiter", "interview", "assessment", "offer", "confirmation"].map(kind => <option key={kind}>{kind}</option>)}
          </select>
        </label>
        <label className="text-sm">Reminder time<input className={control} type="datetime-local" value={reminderDate} onChange={e => setReminderDate(e.target.value)} /></label>
        <button className={button} disabled={busy || !reminderDate} onClick={() => void run(async () => {
          const reminder = await request<{ location: string }>(path + "/reminders", { method: "POST", body: JSON.stringify({
            kind: reminderKind, scheduled_at: new Date(reminderDate).toISOString(),
          }) });
          setEvents((await request<{ events: Event[] }>("/applications/" + id + "/timeline")).events);
          setNotice(reminder.location === "ACTION_CENTER" ? "Reminder saved in the Action Center." : "Reminder saved in Follow-ups and the Action Center.");
        })}>Schedule reminder</button>
      </div>
      {draft.interviews.map((interview, index) => <div key={index} className="space-y-2 rounded-lg border p-3">
        {(["scheduled_at", "kind", "interviewer", "notes", "feedback", "outcome"] as const).map(field => <label className="block text-sm" key={field}>
          {field === "scheduled_at" ? "Date and time with timezone (ISO 8601)" : field}
          <input className={control} value={interview[field]} onChange={e => update("interviews", draft.interviews.map((item, i) => i === index ? { ...item, [field]: e.target.value } : item))} />
        </label>)}
        <button className={button} onClick={() => update("interviews", draft.interviews.filter((_, i) => i !== index))}>Remove round</button>
      </div>)}
      <button className={button} onClick={() => update("interviews", [...draft.interviews, { scheduled_at: "", kind: "", interviewer: "", notes: "", feedback: "", outcome: "" }])}>Add interview round</button>
      <label className="flex gap-2 text-sm"><input type="checkbox" checked={draft.archived} onChange={e => update("archived", e.target.checked)} /> Archive application</label>
      <ol className="space-y-2 text-sm">{events.map(event => <li key={event.id}>{new Date(event.occurred_at).toLocaleString()} · {event.label}</li>)}</ol>
    </Section>
    <div className="sticky bottom-0 flex items-center gap-3 rounded-xl border bg-white p-3">
      <button className={primary} disabled={busy || sameDraft} onClick={() => void run(async () => {
        await refresh(await mutate("", draft, "PUT")); setNotice("Application preparation saved.");
      })}>Save application preparation</button>
      <span className="text-sm text-gray-500">{busy ? "Working…" : sameDraft ? "Saved" : "Unsaved changes"}</span>
    </div>
  </div>;
}
