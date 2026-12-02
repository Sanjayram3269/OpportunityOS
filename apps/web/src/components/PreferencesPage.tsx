"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useApi } from "@/lib/hooks";
import { internships, type InternshipPreferences, type PriorityRule } from "@/lib/internships";
import { Button, Card, CardContent, ErrorState, Spinner } from "./ui";

const inputClass = "w-full rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm focus:border-blue-500 focus:outline-none";
const split = (value: string) => value.split(",").map(s => s.trim()).filter(Boolean);

export function PreferencesPage() {
  const data = useApi(async () => {
    const [settings, taxonomy] = await Promise.all([internships.preferences(), internships.taxonomy()]);
    return { ...settings, taxonomy };
  }, []);
  if (data.loading) return <Spinner />;
  if (data.error) return <ErrorState message={data.error} onRetry={data.refetch} />;
  if (!data.data) return null;
  return <PreferenceEditor initial={data.data.preferences} defaults={data.data.defaults} taxonomy={data.data.taxonomy} profileId={data.data.profile_id} />;
}

export function PreferenceEditor({ initial, defaults, taxonomy, profileId }: {
  initial: InternshipPreferences; defaults: InternshipPreferences; taxonomy: Record<string, string[]>; profileId: number | null;
}) {
  const [prefs, setPrefs] = useState(initial);
  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const update = (key: string, value: unknown) => { setPrefs(p => ({...p, [key]: value})); setStatus("Unsaved changes"); };
  const toggle = (key: string, value: string) => {
    const values = prefs[key] as string[];
    update(key, values.includes(value) ? values.filter(v => v !== value) : [...values, value]);
  };
  const save = async () => {
    setBusy(true); setError(""); setStatus("");
    try { setPrefs(await internships.savePreferences(prefs)); setStatus("Preferences saved. Recommendations have been recalculated."); }
    catch (e) { setError(e instanceof Error ? e.message : "Unable to save preferences"); }
    finally { setBusy(false); }
  };
  const textList = (key: string, label: string, help?: string) => <label className="block space-y-1" key={key}><span className="text-sm font-medium">{label}</span><ListInput value={prefs[key] as string[] || []} onChange={v => update(key, v)} />{help && <span className="block text-xs text-gray-500">{help}</span>}</label>;
  const check = (key: string, label: string) => <label className="flex items-center gap-2 text-sm" key={key}><input type="checkbox" checked={Boolean(prefs[key])} onChange={e => update(key, e.target.checked)} />{label}</label>;
  const choices = (key: string, label: string, options: [string, string][]) => <fieldset className="space-y-2"><legend className="text-sm font-medium mb-2">{label}</legend><div className="grid grid-cols-2 gap-2">{options.map(([value,name]) => <label key={value} className="flex gap-2 text-sm items-start"><input type="checkbox" checked={(prefs[key] as string[] || []).includes(value)} onChange={() => toggle(key,value)} />{name}</label>)}</div></fieldset>;
  const number = (key: string, label: string, max?: number) => <label className="block space-y-1" key={key}><span className="text-sm font-medium">{label}</span><input className={inputClass} type="number" min="0" max={max} step="any" value={prefs[key] == null ? "" : String(prefs[key])} onChange={e => update(key, e.target.value === "" ? null : Number(e.target.value))} /></label>;
  const updateRule = (i: number, values: Partial<PriorityRule>) => update("priority_rules", prefs.priority_rules.map((r, index) => index === i ? {...r, ...values} : r));
  const moveRule = (i: number, offset: number) => {
    const rules = [...prefs.priority_rules]; [rules[i], rules[i + offset]] = [rules[i + offset], rules[i]]; update("priority_rules", rules);
  };
  return <div className="max-w-5xl mx-auto space-y-6 pb-10">
    <div><p className="text-xs font-semibold uppercase tracking-widest text-blue-600">Your search, your priorities</p><h1 className="text-3xl font-semibold mt-2">Internship preferences</h1><p className="text-gray-500 mt-2">December in Chennai comes first. Worldwide remote and Summer across India stay in view.</p></div>
    {!profileId && <p role="alert" className="bg-amber-50 p-4 rounded-lg">Create a <Link href="/profile" className="underline">profile</Link> before saving your preferences.</p>}
    <Section title="Departments and interests" description="Select several fields. Expand a category to choose specializations.">
      <label className="block"><span className="text-sm font-medium">Search departments</span><input className={inputClass + " mt-1"} value={search} onChange={e => setSearch(e.target.value)} placeholder="Search engineering, security, research…" /></label>
      <div className="flex items-center justify-between text-sm"><span>{prefs.departments.length} departments · {prefs.subdepartments.length} specializations selected</span><Button variant="ghost" onClick={() => {update("departments", []); update("subdepartments", []);}}>Clear selections</Button></div>
      <div className="grid md:grid-cols-2 gap-3">{Object.entries(taxonomy).filter(([parent, children]) => [parent, ...children].some(s => s.toLowerCase().includes(search.toLowerCase()))).map(([parent, children]) => <details className="border border-gray-200 rounded-lg p-3" key={parent} open={search ? true : undefined}>
        <summary className="cursor-pointer font-medium text-sm">{parent} {prefs.departments.includes(parent) ? "✓" : ""}</summary>
        <div className="mt-3 space-y-2"><label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={prefs.departments.includes(parent)} onChange={() => toggle("departments", parent)} />Entire department</label>
          <Button size="sm" variant="ghost" onClick={() => update("subdepartments", [...new Set([...prefs.subdepartments, ...children])])}>Select all specializations</Button>
          {children.filter(c => !search || parent.toLowerCase().includes(search.toLowerCase()) || c.toLowerCase().includes(search.toLowerCase())).map(child => <label key={child} className="flex items-center gap-2 text-sm text-gray-600"><input type="checkbox" checked={prefs.subdepartments.includes(child)} onChange={() => toggle("subdepartments", child)} />{child}</label>)}</div>
      </details>)}</div>
      {textList("custom_interests", "Custom interests", "Separate interests with commas.")}
      {textList("department_priorities", "Preferred department order", "List selected departments from highest to lowest priority.")}
      {textList("skills", "Your skills", "Used to explain skill matches and gaps; separate with commas.")}
    </Section>
    <div className="grid lg:grid-cols-2 gap-6">
      <Section title="Compensation" description="Unknown amounts never count as confirmed pay.">
        <label className="block text-sm font-medium">Payment preference<select className={inputClass + " mt-1"} value={prefs.payment} onChange={e => update("payment", e.target.value)}><option value="PAID_ONLY">Paid only</option><option value="PAID_PREFERRED">Paid preferred</option><option value="ANY">Any payment type</option></select></label>
        <label className="block text-sm font-medium">Stipend presets<select className={inputClass + " mt-1"} value={[0,1000,2500,5000,7500,10000,12000,15000,20000,25000,30000,40000,50000,75000,100000].includes(prefs.minimum_monthly_inr) ? prefs.minimum_monthly_inr : "custom"} onChange={e => e.target.value !== "custom" && update("minimum_monthly_inr", Number(e.target.value))}><option value="custom">Custom amount</option>{[0,1000,2500,5000,7500,10000,12000,15000,20000,25000,30000,40000,50000,75000,100000].map(n => <option value={n} key={n}>{n ? `₹${n.toLocaleString("en-IN")}/month` : "Any paid amount"}</option>)}</select></label>
        {number("minimum_monthly_inr", "Minimum monthly stipend (INR)")}
        {check("exclude_unpaid", "Exclude unpaid, commission-only and equity-only opportunities")}
        {check("allow_unknown_compensation", "Include pay that still needs verification")}
        {number("hours_per_week", "Hours per week for hourly pay conversion", 168)}
        <CurrencyRates rates={prefs.currency_rates_to_inr} onChange={rates => update("currency_rates_to_inr", rates)} />
      </Section>
      <Section title="Location and eligibility" description="A company's headquarters never decides your eligibility.">
        <label className="block text-sm font-medium">Country of residence<input className={inputClass + " mt-1"} value={prefs.residence_country} onChange={e => update("residence_country", e.target.value)} /></label>
        {textList("preferred_cities", "Preferred cities")}{textList("preferred_countries", "Preferred countries", "Leave blank for worldwide discovery.")}
        {check("allow_international_onsite", "Discover international on-site opportunities")}
        {check("require_verified_remote_eligibility", "Require confirmed applicant country eligibility for remote recommendations")}
        <p className="text-xs text-gray-500">International on-site listings always flag relocation, visa and work authorization for verification.</p>
        {textList("work_authorization", "Countries where you have work authorization")}
        {choices("arrangements", "Work arrangements", [["REMOTE","Remote"],["HYBRID","Hybrid"],["ONSITE","On-site"],["UNKNOWN","Not disclosed"]])}
      </Section>
      <Section title="Timing and duration" description="Joining dates and application deadlines are separate.">
        {textList("joining_months", "Joining months", "Use YYYY-MM, separated by commas. January 2027 is its own intake.")}
        {check("allow_unknown_joining", "Keep opportunities with an undisclosed joining date discoverable")}
        {number("min_duration_weeks", "Minimum duration in weeks")}{number("max_duration_weeks", "Maximum duration in weeks")}
        {check("allow_unknown_duration", "Allow undisclosed duration")}
        {choices("work_preferences", "Schedule preferences", [["PART_TIME","Part-time"],["FULL_TIME","Full-time"],["FLEXIBLE","Flexible hours"],["WEEKENDS","Weekends"],["DAY_SHIFT","Day shift"],["NIGHT_SHIFT","Night shift"]])}
        {choices("opportunity_types", "Opportunity types", [["INTERNSHIP","Internship"],["RESEARCH_INTERNSHIP","Research internship"],["REMOTE_INTERNSHIP","Remote internship"],["PART_TIME_INTERNSHIP","Part-time internship"],["FULL_TIME_INTERNSHIP","Full-time internship"],["CONTRACT_INTERNSHIP","Contract internship"],["FREELANCE","Freelance project"],["CONTRACT","Freelance contract"],["RESEARCH","Research collaboration"],["PAID_PROJECT","Paid project"]])}
      </Section>
      <Section title="Education and company interests" description="Only supplied requirements can affect eligibility.">
        {([ ["degree", "Your degree"], ["education_level", "Education level"] ] as const).map(([key,label]) => <label key={key} className="block text-sm font-medium">{label}<input className={inputClass + " mt-1"} value={String(prefs[key] || "")} onChange={e => update(key, e.target.value || null)} /></label>)}
        {number("graduation_year", "Graduation year", 2050)}{number("cgpa", "CGPA (out of 10)", 10)}
        {textList("preferred_companies", "Preferred companies")}{textList("excluded_companies", "Excluded companies")}
        {textList("preferred_industries", "Preferred industries")}{textList("excluded_industries", "Excluded industries")}
      </Section>
    </div>
    <Section title="Priority order and dashboard groups" description="Move rules to change ranking. Edit each rule's joining window and location; other relevant opportunities remain discoverable.">
      {prefs.priority_rules.map((rule, i) => <div className="border border-gray-200 rounded-xl p-4 space-y-3" key={rule.key}>
        <div className="flex gap-2 items-center"><span className="text-blue-600 font-semibold">{i + 1}.</span><label className="flex-1"><span className="sr-only">Group label {i+1}</span><input className={inputClass} value={rule.label} onChange={e => updateRule(i, {label: e.target.value})} /></label><Button variant="ghost" disabled={i === 0} onClick={() => moveRule(i, -1)}>↑</Button><Button variant="ghost" disabled={i === prefs.priority_rules.length-1} onClick={() => moveRule(i, 1)}>↓</Button></div>
        <div className="grid md:grid-cols-2 gap-3">{([ ["months", "Joining months"], ["arrangements", "Arrangements"], ["cities", "Cities (blank = all)"] ] as const).map(([key,label]) => <label className="text-xs text-gray-500" key={key}>{label}<ListInput value={rule[key]} onChange={value => updateRule(i, {[key]: value})} /></label>)}<label className="text-xs text-gray-500">Country (blank = worldwide)<input className={inputClass} value={rule.country || ""} onChange={e => updateRule(i, {country: e.target.value || null})} /></label></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={rule.require_remote_eligibility} onChange={e => updateRule(i, {require_remote_eligibility: e.target.checked})} />Require remote applicant country eligibility in this group</label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={rule.domestic_onsite_or_eligible_remote} onChange={e => updateRule(i, {domestic_onsite_or_eligible_remote: e.target.checked})} />Group Indian on-site and eligible worldwide remote roles</label>
      </div>)}
    </Section>
    <Section title="Official company discovery" description="Company boards publish their actual open roles through the public Greenhouse API.">{textList("greenhouse_boards", "Company board tokens", "For example: stripe, rubrik. Invalid or unavailable boards appear as source failures.")}{textList("official_career_urls", "Official internship page URLs", "Supported company hosts: Amazon.jobs, stripe.com and www.alehar.com. Use specific job pages.")}</Section>
    <div className="sticky bottom-0 bg-white/95 border border-gray-200 rounded-xl px-4 py-3 flex flex-wrap gap-3 items-center shadow-sm">
      <Button onClick={save} loading={busy} disabled={!profileId}>Save preferences</Button><Button variant="secondary" onClick={() => {setPrefs(defaults); setStatus("Defaults restored locally. Save to apply.");}}>Reset to your defaults</Button>
      <p role="status" className="text-sm text-green-700">{status}</p>{error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    </div>
  </div>;
}

function ListInput({value, onChange}: {value: string[]; onChange: (value: string[]) => void}) {
  // Keep raw typing locally so trailing commas/spaces don't disappear mid-entry.
  const [draft, setDraft] = useState(value.join(", "));
  const [previous, setPrevious] = useState(value.join(", "));
  if (value.join(", ") !== previous) { setPrevious(value.join(", ")); setDraft(value.join(", ")); }
  return <input className={inputClass} value={draft} onChange={e => {setDraft(e.target.value);}} onBlur={() => onChange(split(draft))} />;
}

function CurrencyRates({rates, onChange}: {rates: Record<string, number>; onChange: (rates: Record<string, number>) => void}) {
  const [currency, setCurrency] = useState("USD");
  const [amount, setAmount] = useState("");
  return <div className="space-y-2"><p className="text-sm font-medium">Your currency conversion rates (INR per unit)</p><p className="text-xs text-gray-500">Foreign amounts remain unconverted until you supply a rate. These rates are manually entered.</p>
    <div className="flex gap-2"><input aria-label="Currency code" className={inputClass} maxLength={3} value={currency} onChange={e => setCurrency(e.target.value.toUpperCase())} /><input aria-label="INR per currency unit" className={inputClass} type="number" min="0.001" step="any" value={amount} onChange={e => setAmount(e.target.value)} /><Button variant="secondary" disabled={!/^[A-Z]{3}$/.test(currency) || Number(amount) <= 0 || currency === "INR"} onClick={() => onChange({...rates, [currency]: Number(amount)})}>Set</Button></div>
    {Object.entries(rates).map(([code, rate]) => <div className="flex justify-between text-xs" key={code}><span>{code}: ₹{rate}</span>{code !== "INR" && <button type="button" className="text-red-600" onClick={() => onChange(Object.fromEntries(Object.entries(rates).filter(([c]) => c !== code)))}>Remove</button>}</div>)}
  </div>;
}

function Section({title, description, children}: {title: string; description: string; children: React.ReactNode}) {
  return <Card><CardContent><h2 className="text-lg font-semibold">{title}</h2><p className="text-sm text-gray-500 mt-1 mb-5">{description}</p><div className="space-y-4">{children}</div></CardContent></Card>;
}
