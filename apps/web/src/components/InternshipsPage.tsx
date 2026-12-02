"use client";
import {SourceReferences} from "./SourceReferences";

import React, { useState } from "react";
import Link from "next/link";
import { useApi } from "@/lib/hooks";
import { internships, type Internship } from "@/lib/internships";
import { applications } from "@/lib/api";
import { Badge, Button, Card, CardContent, ErrorState, Spinner } from "./ui";

const inputClass = "rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm min-w-0";
const date = (value: string | null) => value ? new Date(value).toLocaleDateString("en-IN", {timeZone: "Asia/Kolkata"}) : "Not disclosed";
const safeUrl = (value: string | null) => value && /^https?:\/\//i.test(value) ? value : undefined;
const factLabel = (value: unknown) => typeof value === "string" && /^[A-Z]+(?:_[A-Z]+)*$/.test(value) ? ({ONSITE:"On-site",SOURCE_EXTRACTED:"Published source evidence",USER_REPORTED:"User supplied",COUNTRY_RESTRICTED:"Country restricted",PAID_UNDISCLOSED:"Paid · amount unknown",DISCLOSED:"Amount disclosed",UNKNOWN:"Unknown"} as Record<string,string>)[value] || value.toLowerCase().replaceAll("_"," ") : value == null ? "" : String(value);

export function InternshipCard({opportunity: o, onChange}: {opportunity: Internship; onChange?: () => void}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const save = async () => {
    setBusy(true); setError("");
    try { await internships.track(o.id, {saved: !o.saved}); onChange?.(); }
    catch (e) {setError(e instanceof Error ? e.message : "Unable to save");}
    finally {setBusy(false);}
  };
  return <Card><CardContent><div className="flex items-start justify-between gap-3"><div><p className="text-xs font-semibold uppercase tracking-wide text-gray-500">{o.company_name}</p><Link href={`/internships/${o.id}`} className="block text-lg font-semibold leading-snug mt-2 hover:text-blue-700">{o.title}</Link></div><Badge className="shrink-0" variant={o.intelligence.recommended ? "success" : "warning"}>{o.intelligence.score}/100</Badge></div>
    <p className="text-sm text-gray-500 mt-2">{o.department || "Department needs verification"}</p>
    <div className="flex flex-wrap gap-2 mt-4"><Badge>{o.arrangement === "ONSITE" ? "On-site" : o.arrangement === "REMOTE" ? "Remote" : o.arrangement === "HYBRID" ? "Hybrid" : "Arrangement unknown"}</Badge>{o.arrangement === "REMOTE" && <Badge variant="info">{o.remote_scope === "WORLDWIDE" ? "Worldwide remote" : (o.eligible_countries || []).includes("India") ? "India-eligible remote" : o.remote_scope === "COUNTRY_RESTRICTED" ? `Country-restricted remote: ${(o.eligible_countries || []).join(", ") || "check source"}` : "Country eligibility needs review"}</Badge>}<Badge variant={o.compensation_status === "DISCLOSED" ? "success" : "warning"}>{({DISCLOSED:"Pay disclosed",PAID_UNDISCLOSED:"Paid · amount unknown",UNPAID:"Unpaid",UNKNOWN:"Pay unknown",COMMISSION_ONLY:"Commission only",EQUITY_ONLY:"Equity only"} as Record<string,string>)[o.compensation_status || "UNKNOWN"] || "Pay needs review"}</Badge></div>
    <p className="text-sm font-medium mt-4">{o.compensation_text || "Compensation not disclosed"}</p>
    {o.intelligence.normalized_monthly_inr !== null && <p className="text-xs text-gray-500">₹{o.intelligence.normalized_monthly_inr.toLocaleString("en-IN")}/month equivalent</p>}
    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs mt-4"><div><dt className="text-gray-400">Location</dt><dd>{o.location || "Not disclosed"}</dd></div><div><dt className="text-gray-400">Joining</dt><dd>{o.joining_month || "Not disclosed"}</dd></div><div><dt className="text-gray-400">Duration</dt><dd>{o.duration_weeks ? `${o.duration_weeks} weeks` : o.requirements?.duration_text || "Not disclosed"}</dd></div><div><dt className="text-gray-400">Apply by</dt><dd>{date(o.deadline)}</dd></div></dl>
    {!o.intelligence.recommended && <p className="text-xs text-amber-800 bg-amber-50 rounded-lg p-2 mt-3">{o.intelligence.exclusions[0] || "Review department relevance"}</p>}
    <div className="border-t border-gray-100 mt-4 pt-3 flex items-center justify-between gap-2"><span className="text-[11px] text-gray-500">{({official_pages:"Company careers",greenhouse:"Greenhouse",himalayas:"Himalayas",remotive:"Remotive",arbeitnow:"Arbeitnow"} as Record<string,string>)[o.source_name || ""] || o.source_name || "Manual record"} · {o.verification_status === "OFFICIAL_SOURCE" ? "Company source checked" : "Needs verification"}<br />Updated {date(o.updated_at)}</span><Button size="sm" variant="secondary" loading={busy} onClick={save}>{o.saved ? "Unsave" : "Save"}</Button></div>{error && <p className="text-xs text-red-700 mt-2" role="alert">{error}</p>}
  </CardContent></Card>;
}

export function InternshipDashboard() {
  const data = useApi(() => internships.dashboard(), []);
  if (data.loading) return <Spinner />;
  if (data.error) return <ErrorState message={data.error} onRetry={data.refetch} />;
  if (!data.data) return null;
  const {stats, groups} = data.data;
  return <div className="max-w-7xl mx-auto space-y-7">
    <div className="flex flex-wrap gap-4 justify-between items-end"><div><p className="text-xs font-semibold tracking-widest text-blue-600 uppercase">Your next chapter</p><h1 className="text-3xl font-semibold mt-2">{data.data.owner?.name ? `Welcome, ${data.data.owner.name.split(" ")[0]}` : "Your next opportunity starts here"}</h1><p className="text-sm text-gray-500 mt-2">Paid opportunities, actual joining windows, and clear eligibility.</p></div><div className="flex gap-3"><Link className="text-sm text-gray-500 underline" href="/preferences">Edit preferences</Link><Link className="text-sm text-blue-700 underline" href="/internships">Explore internships →</Link></div></div>
    <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">{Object.entries(stats).filter(([key]) => ["active_internships","verified","paid","above_minimum_stipend","matching_preferences","needs_verification"].includes(key)).map(([key,value]) => <div key={key} className="bg-white border border-gray-200 rounded-xl px-4 py-3"><p className="text-2xl font-semibold">{value}</p><p className="text-xs text-gray-500 mt-1 capitalize">{({active_internships:"Active internships",matching_preferences:"Preference matches",paid:"Confirmed paid",verified:"Company-verified",above_minimum_stipend:"Above your minimum",needs_verification:"Needs verification"} as Record<string,string>)[key] || key.replaceAll("_", " ")}</p></div>)}</div>
    {data.data.owner?.needs_setup && <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">Complete your actual profile to improve skill and academic matching. <Link href="/profile" className="underline font-medium">Set up your profile →</Link></div>}
    <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-gray-500"><span>Eligible and confirmed: {stats.eligible_recommendations ?? 0}</span><span>Unknown compensation: {stats.unknown_compensation ?? 0}</span><span>Expired: {stats.expired ?? 0}</span><span>Stale or never checked: {stats.stale ?? 0}</span><Link href="/discover" className="text-blue-700 underline">Review discovery activity</Link></div>
    {(data.data.upcoming_deadlines || []).length > 0 && <section><h2 className="text-lg font-semibold mb-4">Upcoming deadlines</h2><div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">{data.data.upcoming_deadlines!.map(o => <InternshipCard key={o.id} opportunity={o} onChange={data.refetch}/>)}</div></section>}
    {stats.matching_preferences === 0 && <div className="p-5 rounded-xl border border-blue-100 bg-blue-50 text-sm text-blue-900">No verified opportunities meet all your saved preferences yet. <Link href="/discover" className="underline">Run discovery</Link> or <Link href="/internships" className="underline">explore listings needing verification</Link>. Unconfirmed pay and country eligibility stay clearly marked.</div>}
    {groups.some(g => g.items.length > 0) && <section><h2 className="text-lg font-semibold mb-4">Priority opportunities</h2><div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">{groups.flatMap(g=>g.items).slice(0,3).map(o=><InternshipCard key={o.id} opportunity={o} onChange={data.refetch}/>)}</div></section>}
    <div className="grid md:grid-cols-2 gap-4">{groups.map(group => <section key={group.key} className={`space-y-3 rounded-xl border border-gray-200 bg-white p-5 ${group.items.length ? "md:col-span-2" : ""}`}><div className="flex justify-between items-center gap-3"><h2 className="text-lg font-semibold">{group.label} <span className="text-sm text-gray-400 ml-2">{group.total}</span></h2><Link href={`/internships?group=${group.key}`} className="text-sm text-blue-700">View group →</Link></div>{group.items.length ? <div className="grid md:grid-cols-2 xl:grid-cols-4 gap-4">{group.items.map(o => <InternshipCard key={o.id} opportunity={o} onChange={data.refetch} />)}</div> : <p className="border border-dashed border-gray-200 rounded-xl p-5 text-sm text-gray-500">No matching records in this window. Discovery will populate this group when source evidence and your saved preferences match.</p>}</section>)}</div>
  </div>;
}

type Filters = Record<string, string>;
export function InternshipsPage({savedOnly = false, freelance = false, initialGroup = ""}: {savedOnly?: boolean; freelance?: boolean; initialGroup?: string}) {
  const [filters, setFilters] = useState<Filters>({sort: "relevance", group: initialGroup});
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const [list, setList] = useState(false);
  const [explore, setExplore] = useState(false);
  const [message, setMessage] = useState("");
  const data = useApi(() => internships.search({...filters, page, page_size: 24, saved: savedOnly, freelance, explore}), [JSON.stringify(filters), page, savedOnly, freelance, explore]);
  const settings = useApi(() => internships.preferences(), []);
  const taxonomy = useApi(() => internships.taxonomy(), []);
  const change = (key: string, value: string) => {setFilters(f => ({...f, [key]: value})); setPage(1);};
  const saveSearch = async () => {
    if (!settings.data) return;
    setMessage("");
    try { await internships.savePreferences({...settings.data.preferences, saved_searches: [...settings.data.preferences.saved_searches, {...filters, name: q || `Search ${settings.data.preferences.saved_searches.length+1}`} ]}); settings.refetch(); setMessage("Search saved."); }
    catch(e) {setMessage(e instanceof Error ? e.message : "Unable to save search");}
  };
  return <div className="max-w-7xl mx-auto space-y-6">
    <div className="flex justify-between gap-3"><div><h1 className="text-3xl font-semibold">{freelance ? "Freelance opportunities" : savedOnly ? "Saved internships" : "Internship discovery"}</h1><p className="text-sm text-gray-500 mt-2">{freelance ? "Contracts and paid projects have their own pipeline." : "Search real records. Review the evidence before applying."}</p></div><Link href="/discover" className="text-sm text-blue-700">Sources & import →</Link></div>
    <Card><CardContent><form className="flex gap-2 mb-4" onSubmit={e => {e.preventDefault(); change("q", q);}}><input aria-label="Search opportunities" className={inputClass + " flex-1"} value={q} onChange={e => setQ(e.target.value)} placeholder="Role, company, or skill" /><Button type="submit">Search</Button></form>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <label className="text-xs text-gray-500">Departments (select several)<select multiple className={inputClass + " w-full mt-1"} value={(filters.department || "").split(",").filter(Boolean)} onChange={e => change("department", Array.from(e.target.selectedOptions).map(o => o.value).join(","))}>{Object.keys(taxonomy.data || {}).map(d => <option key={d}>{d}</option>)}</select></label>
        <label className="text-xs text-gray-500">Specializations<select multiple className={inputClass + " w-full mt-1"} value={(filters.subdepartment || "").split(",").filter(Boolean)} onChange={e => change("subdepartment", Array.from(e.target.selectedOptions).map(o => o.value).join(","))}>{Object.values(taxonomy.data || {}).flat().map(d => <option key={d}>{d}</option>)}</select></label>
        <label className="text-xs text-gray-500">Work location<input className={inputClass + " w-full mt-1"} value={filters.location || ""} onChange={e => change("location",e.target.value)} placeholder="City or region" /></label>
        <label className="text-xs text-gray-500">Joining month<input aria-label="Joining month" className={inputClass + " w-full mt-1"} type="month" value={filters.joining_month || ""} onChange={e => change("joining_month", e.target.value)} /></label>
        <label className="text-xs text-gray-500">Minimum monthly stipend (INR)<input className={inputClass + " w-full mt-1"} type="number" min="0" value={filters.minimum || ""} onChange={e => change("minimum", e.target.value)} /></label>
        {([ ["arrangement", "Arrangement", ["REMOTE", "HYBRID", "ONSITE"]], ["payment", "Compensation", ["DISCLOSED", "PAID_UNDISCLOSED", "UNKNOWN", "UNPAID", "COMMISSION_ONLY", "EQUITY_ONLY"]], ["sort", "Sort", ["relevance", "newest", "stipend", "deadline", "joining", "company"]], ["eligibility", "Eligibility", ["ELIGIBLE", "UNKNOWN", "INELIGIBLE"]] ] as [string,string,string[]][]).map(([key,label,options]) => <label key={key} className="text-xs text-gray-500">{label}<select className={inputClass + " w-full mt-1"} value={filters[key] || ""} onChange={e => change(key, e.target.value)}>{key !== "sort" && <option value="">Any</option>}{options.map(value => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></label>)}
        <label className="text-xs text-gray-500">Source<input className={inputClass + " w-full mt-1"} value={filters.source || ""} onChange={e => change("source", e.target.value)} placeholder="greenhouse, remotive…" /></label>
        <label className="text-xs text-gray-500">Apply before<input className={inputClass + " w-full mt-1"} type="date" value={filters.deadline_before?.slice(0,10) || ""} onChange={e => change("deadline_before", e.target.value ? `${e.target.value}T23:59:59+05:30` : "")} /></label>
        <label className="text-xs text-gray-500">Minimum score<input className={inputClass + " w-full mt-1"} type="number" min="0" max="100" value={filters.score_min || ""} onChange={e => change("score_min", e.target.value)} /></label>
        <label className="text-xs text-gray-500">Minimum weeks<input className={inputClass + " w-full mt-1"} type="number" min="0" value={filters.duration_min || ""} onChange={e => change("duration_min", e.target.value)} /></label>
        <label className="text-xs text-gray-500">Maximum weeks<input className={inputClass + " w-full mt-1"} type="number" min="0" value={filters.duration_max || ""} onChange={e => change("duration_max", e.target.value)} /></label>
      </div>
      <div className="flex flex-wrap gap-4 items-center mt-4"><label className="text-sm flex gap-2"><input type="checkbox" checked={explore} onChange={e => {setExplore(e.target.checked); setPage(1);}} />Explore outside my preferences, including unverified listings</label><label className="text-sm flex gap-2"><input type="checkbox" checked={filters.verified === "true"} onChange={e => change("verified", String(e.target.checked))} />Company source checked in last 7 days</label><Button variant="ghost" onClick={() => {setFilters({sort: "relevance"}); setQ(""); setExplore(false); setPage(1);}}>Clear filters</Button><Button variant="secondary" onClick={saveSearch} disabled={!settings.data?.profile_id}>Save search</Button><Button variant="ghost" onClick={() => setList(!list)}>{list ? "Grid view" : "List view"}</Button></div>
      {settings.data?.preferences.saved_searches.length ? <div className="flex gap-2 flex-wrap mt-3">{settings.data.preferences.saved_searches.map((s, i) => <button className="text-xs border rounded-full px-3 py-1 text-blue-700" key={i} onClick={() => {const f = Object.fromEntries(Object.entries(s).filter(([key]) => key !== "name")); setFilters(f); setPage(1);}}>{s.name}</button>)}</div> : null}<p role="status" className="text-sm mt-2">{message}</p>
    </CardContent></Card>
    {data.loading ? <Spinner /> : data.error ? <ErrorState message={data.error} onRetry={data.refetch} /> : <><p className="text-sm text-gray-500">{data.data?.total || 0} records · {explore ? "Exploring all active records" : "Using saved preferences"}</p>{data.data?.items.length ? <div className={list ? "space-y-3" : "grid md:grid-cols-2 xl:grid-cols-3 gap-4"}>{data.data.items.map(o => <InternshipCard key={o.id} opportunity={o} onChange={data.refetch} />)}</div> : <div className="text-center rounded-xl border border-dashed border-gray-300 py-14"><h2 className="font-semibold">No opportunities match these filters</h2><p className="text-sm text-gray-500 mt-2">Run a company source, broaden your filters, or explore listings needing verification.</p></div>}<div className="flex justify-center gap-4 items-center pb-6"><Button variant="secondary" disabled={page === 1} onClick={() => setPage(p => p-1)}>Previous</Button><span className="text-sm">Page {page}</span><Button variant="secondary" disabled={page * 24 >= (data.data?.total || 0)} onClick={() => setPage(p => p+1)}>Next</Button></div></>}
  </div>;
}

export function InternshipDetails({id}: {id: number}) {
  const data = useApi(() => internships.details(id), [id]);
  const [note, setNote] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const prepare = async (markApplied = false) => {
    let app = data.data?.application;
    if (!app) app = await applications.create({opportunity_id: id, application_url: data.data?.source_url || undefined});
    if (markApplied) {
      if (app.status === "NOT_APPLIED") app = await applications.transition(app.id, "ready");
      if (app.status === "READY") await applications.transition(app.id, "apply");
    }
  };
  const act = async (action: () => Promise<unknown>, success: string) => {
    setBusy(true); setMessage("");
    try {await action(); setMessage(success); data.refetch();} catch(e) {setMessage(e instanceof Error ? e.message : "Action failed");} finally {setBusy(false);}
  };
  if (data.loading) return <Spinner />;
  if (data.error) return <ErrorState message={data.error} onRetry={data.refetch} />;
  const o = data.data;
  if (!o) return null;
  return <div className="max-w-5xl mx-auto space-y-6"><Link href="/internships" className="text-sm text-blue-700">← Internship discovery</Link><div><p className="text-sm text-gray-500">{o.company_name}</p><h1 className="text-3xl font-semibold mt-2">{o.title}</h1><p className="text-sm text-gray-500 mt-3">{o.department || "Unclassified"} · {o.location || "Location unknown"} · {o.type} · Application: {o.application?.status || "Not prepared"}</p></div>
    <div className="flex flex-wrap gap-2">{safeUrl(o.source_url) && <a className="rounded-lg bg-blue-600 px-4 py-2 text-white text-sm" href={safeUrl(o.source_url)} target="_blank" rel="noopener noreferrer">Open original application ↗</a>}<Button variant="secondary" disabled={busy} onClick={() => act(() => internships.track(id,{saved: !o.saved}), o.saved ? "Removed from saved." : "Saved.")}>{o.saved ? "Unsave" : "Save"}</Button><Button variant="secondary" disabled={busy} onClick={() => act(() => internships.track(id,{interesting: !o.interesting}), "Interest updated.")}>{o.interesting ? "Interested ✓" : "Mark interesting"}</Button><Button variant="secondary" disabled={busy} onClick={() => act(() => internships.track(id,{archived: !o.archived}), "Archive updated.")}>{o.archived ? "Unarchive" : "Archive"}</Button><Link className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-blue-700" href={`/applications?opportunity=${id}`}>Prepare application</Link><Link className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-blue-700" href={`/resumes?opportunity=${id}`}>Tailor resume</Link>{o.company_id && <Link className="rounded-lg border border-slate-300 px-4 py-2 text-sm text-blue-700" href={`/relationships?company=${o.company_id}&opportunity=${id}`}>Research company and contacts</Link>}<Button variant="secondary" disabled={busy || Boolean(o.application && !["NOT_APPLIED", "READY"].includes(o.application.status))} onClick={() => act(() => prepare(true), "Application marked as applied in your tracker.")}>Mark as applied</Button>{["greenhouse", "official_pages"].includes(o.source_name || "") && <Button variant="ghost" disabled={busy} onClick={() => act(() => internships.reverify(id), "Company record checked again.")}>Re-verify source</Button>}</div><p role="status" className="text-sm text-blue-800">{message}</p>
    <div className="grid md:grid-cols-2 gap-5"><Card><CardContent><h2 className="font-semibold mb-4">Opportunity facts</h2><dl className="grid grid-cols-2 gap-4 text-sm">{Object.entries({"Compensation":o.compensation_text, "Payment status":o.compensation_status, "Pay evidence":o.compensation_verification, "Work arrangement":o.arrangement, "Remote scope":o.remote_scope, "Applicant countries":o.eligible_countries?.join(", "), "Joining month":o.joining_month, "Start date":date(o.start_date), "End date":date(o.end_date), "Application opens":date(o.application_opens_at), "Application deadline":date(o.deadline), "Duration":o.duration_weeks ? `${o.duration_weeks} weeks` : o.requirements?.duration_text || null, "Eligibility":o.eligibility_status, "Source":o.source_name, "Last company check":date(o.last_verified_at), "Last seen":date(o.last_seen_at)}).map(([k,v]) => <div key={k}><dt className="text-xs text-gray-400">{k}</dt><dd className="mt-1 break-words">{factLabel(v) || "Not disclosed"}</dd></div>)}</dl>{safeUrl(o.company_website) && <a href={safeUrl(o.company_website)} target="_blank" rel="noopener noreferrer" className="text-sm text-blue-700 underline block mt-4">Company website</a>}</CardContent></Card>
      <Card><CardContent><h2 className="font-semibold">Why this matches · {o.intelligence.score}/100</h2><p className="text-sm text-gray-600 mt-3">{o.intelligence.explanation}</p><div className="space-y-2 mt-4">{Object.entries(o.intelligence.components).map(([key,value]) => <div key={key} className="flex justify-between text-sm border-b border-gray-100 pb-2"><span className="capitalize">{key}</span><span>{value} points</span></div>)}</div><p className="text-sm mt-3">Matched skills: {o.intelligence.matched_skills.join(", ") || "No supplied skills matched"}</p><p className="text-sm mt-2">Missing requirements: {o.intelligence.missing_requirements.join(", ") || "No confirmed skill gaps identified"}</p>{[...o.intelligence.exclusions, ...o.intelligence.concerns].map((c,i) => <p key={i} className="text-xs text-amber-900 bg-amber-50 p-2 rounded mt-2">{c}</p>)}</CardContent></Card></div>
    <Card><CardContent><h2 className="font-semibold mb-3">Company overview</h2><p className="text-sm text-gray-600 mb-5">{o.company_overview || "Company overview is not supplied. Review the official company source below."}</p><h2 className="font-semibold mb-3">Role description</h2><p className="text-sm text-gray-600 whitespace-pre-wrap leading-7">{o.description || "No description provided by the source."}</p><h3 className="font-semibold mt-5 mb-2">Eligibility evidence</h3><p className="text-sm text-gray-600">{o.eligibility_text || "Not disclosed. Confirm academic requirements and work authorization with the employer."}</p></CardContent></Card>
    <Card><CardContent><label className="font-semibold block">Your notes<textarea className={inputClass + " block w-full h-28 mt-3"} value={note ?? o.user_notes ?? ""} maxLength={20000} onChange={e => setNote(e.target.value)} /></label><Button className="mt-3" loading={busy} onClick={() => act(() => internships.track(id,{user_notes:note ?? o.user_notes}), "Notes saved.")}>Save notes</Button></CardContent></Card>
    <SourceReferences id={id}/><Card><CardContent><h2 className="font-semibold mb-3">Source and verification history</h2>{o.evidence?.map((e,i) => <div className="text-xs border-b border-gray-100 py-3 break-words" key={i}><p className="font-medium">{e.source} · {e.type} · {date(e.recorded_at)}</p><p className="text-gray-500 mt-1">{e.content}</p></div>)}</CardContent></Card>
  </div>;
}
