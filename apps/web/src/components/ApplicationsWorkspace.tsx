"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { request } from "@/lib/api";

type Row = { id: number; role: string; company: string; status: string; preparation: string };
const filters = ["DRAFT", "PREPARING", "PENDING_APPROVAL", "APPROVED", "CONFIRMATION_PENDING", "TRACKING", "READY", "APPLIED", "ASSESSMENT", "INTERVIEW", "FINAL_ROUND", "OFFER", "ACCEPTED", "REJECTED", "WITHDRAWN", "ARCHIVED"];

export default function Applications({ opportunity }: { opportunity: string }) {
  const router = useRouter();
  const [rows, setRows] = useState<Row[]>([]);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [filtersByField, setFiltersByField] = useState<Record<string, string>>({});
  const [sort, setSort] = useState("recent");
  const [table, setTable] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [preparing, setPreparing] = useState(false);
  useEffect(() => {
    let active = true;
    const params = new URLSearchParams({ q: query, status, offset: String(offset), limit: "25", sort });
    for (const [field, value] of Object.entries(filtersByField)) if (value) {
      params.set(field, field === "deadline_before" ? new Date(value + "T23:59:59").toISOString()
        : field === "applied_after" ? new Date(value + "T00:00:00").toISOString() : value);
    }
    request<Row[]>("/application-workspace?" + params)
      .then(result => { if (active) { setRows(result); setError(""); } })
      .catch(e => { if (active) setError(e.message); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [query, status, offset, filtersByField, sort]);
  async function prepare() {
    setPreparing(true);
    setError("");
    try {
      const result = await request<{ application_id: number }>("/application-workspace/prepare/" + opportunity, { method: "POST" });
      router.push("/applications/" + result.application_id);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not prepare application"); }
    finally { setPreparing(false); }
  }
  const link = (row: Row) => <Link className="font-medium text-blue-700 underline break-words" href={"/applications/" + row.id}>{row.role}</Link>;
  return <div className="mx-auto max-w-6xl space-y-6">
    <header><h1 className="text-3xl font-semibold">Application Workspace</h1>
      <p className="mt-2 text-sm text-gray-500">Prepare your materials, review a saved packet, and track applications and interviews.</p></header>
    {opportunity && <button className="rounded-lg bg-blue-600 px-4 py-2 text-sm text-white" disabled={preparing} onClick={() => void prepare()}>Prepare selected opportunity</button>}
    <div className="flex flex-wrap items-end gap-3">
      <label className="text-sm">Company or role<input className="block rounded-lg border p-2" value={query} onChange={e => { setLoading(true); setQuery(e.target.value); setOffset(0); }} /></label>
      <label className="text-sm">Status<select className="block rounded-lg border p-2" value={status} onChange={e => { setLoading(true); setStatus(e.target.value); setOffset(0); }}>
        <option value="">All statuses</option>{filters.map(value => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}
      </select></label>
      <button className="rounded-lg border px-4 py-2 text-sm" onClick={() => setTable(!table)}>{table ? "Show cards" : "Show table"}</button>
      <label className="text-sm">Sort by<select className="block rounded-lg border p-2" value={sort}
        onChange={e => { setLoading(true); setSort(e.target.value); setOffset(0); }}>
        <option value="recent">Recently updated</option><option value="deadline">Deadline</option><option value="company">Company</option>
      </select></label>
    </div>
    <details className="rounded-xl border p-3">
      <summary className="cursor-pointer text-sm font-medium">More filters</summary>
      <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[["department", "Department"], ["kind", "Opportunity type"], ["location", "Location"],
          ["arrangement", "Work arrangement"], ["compensation", "Compensation status"], ["source", "Source"],
          ["deadline_before", "Deadline on or before"], ["applied_after", "Applied on or after"]].map(([field, label]) =>
          <label className="text-sm" key={field}>{label}
            <input className="block w-full rounded-lg border p-2" type={field.includes("_") ? "date" : "text"}
              value={filtersByField[field] || ""} onChange={e => {
                setLoading(true); setOffset(0); setFiltersByField(previous => ({ ...previous, [field]: e.target.value }));
              }} />
          </label>
        )}
      </div>
    </details>
    {error && <p role="alert" className="text-red-800">{error}</p>}
    {loading ? <p role="status">Loading applications…</p> : rows.length === 0 ? (
      <p className="rounded-xl border border-dashed p-6 text-sm">No applications match these filters. <Link href="/internships" className="underline">Explore opportunities</Link>.</p>
    ) : table ? <div className="overflow-x-auto"><table className="w-full text-left text-sm">
      <thead><tr>{["Role", "Company", "Preparation", "Tracker"].map(label => <th scope="col" className="p-3" key={label}>{label}</th>)}</tr></thead>
      <tbody>{rows.map(row => <tr className="border-t" key={row.id}><td className="p-3">{link(row)}</td><td className="p-3">{row.company}</td><td className="p-3">{row.preparation.replaceAll("_", " ")}</td><td className="p-3">{row.status.replaceAll("_", " ")}</td></tr>)}</tbody>
    </table></div> : <div className="grid gap-4 sm:grid-cols-2">{rows.map(row => <article className="space-y-2 rounded-xl border p-4" key={row.id}>
      <h2>{link(row)}</h2><p className="text-sm">{row.company}</p><p className="text-sm text-gray-500">{row.preparation.replaceAll("_", " ")} · {row.status.replaceAll("_", " ")}</p>
    </article>)}</div>}
    <nav aria-label="Application pages" className="flex gap-4 text-sm">
      <button className="disabled:opacity-40" disabled={!offset || loading} onClick={() => { setLoading(true); setOffset(offset - 25); }}>Previous</button>
      <span>Page {offset / 25 + 1}</span>
      <button className="disabled:opacity-40" disabled={rows.length < 25 || loading} onClick={() => { setLoading(true); setOffset(offset + 25); }}>Next</button>
    </nav>
  </div>;
}
