import { request, qs } from "./api";

export interface PriorityRule {
  key: string; label: string; months: string[]; arrangements: string[];
  cities: string[]; country: string | null; require_remote_eligibility: boolean;
  domestic_onsite_or_eligible_remote: boolean;
}
export interface InternshipPreferences {
  [key: string]: unknown;
  opportunity_types: string[]; departments: string[]; subdepartments: string[];
  custom_interests: string[]; department_priorities: string[]; skills: string[];
  payment: string; exclude_unpaid: boolean; minimum_monthly_inr: number;
  allow_unknown_compensation: boolean; residence_country: string;
  worldwide_discovery: boolean; allow_international_onsite: boolean;
  require_verified_remote_eligibility: boolean; preferred_cities: string[];
  preferred_countries: string[]; arrangements: string[]; joining_months: string[];
  allow_unknown_joining: boolean; min_duration_weeks: number | null;
  max_duration_weeks: number | null; allow_unknown_duration: boolean;
  priority_rules: PriorityRule[]; greenhouse_boards: string[];
  currency_rates_to_inr: Record<string, number>; saved_searches: Record<string, string>[];
}
export interface Intelligence {
  score: number; recommended: boolean; components: Record<string, number>;
  exclusions: string[]; concerns: string[]; matched_skills: string[];
  missing_requirements: string[]; normalized_monthly_inr: number | null; explanation: string;
}
export interface Internship {
  id: number; title: string; type: string; company_id?: number; company_name: string; company_website: string | null;
  company_overview?: string | null; company_industry?: string | null;
  description: string | null; department: string | null; subdepartment: string | null;
  location: string | null; country: string | null; arrangement: string | null;
  remote_scope: string | null; eligible_countries: string[] | null;
  eligibility_status: string | null; eligibility_text: string | null;
  requirements?: {duration_text?: string; required_skills?: string[]; season?: string} | null;
  joining_month: string | null; start_date: string | null; end_date: string | null;
  application_opens_at: string | null; deadline: string | null; duration_weeks: number | null;
  compensation_text: string | null; compensation_status: string | null;
  compensation_currency: string | null; compensation_min: string | null;
  compensation_max: string | null; compensation_frequency: string | null;
  compensation_verification: string | null; source_name: string | null;
  source_url: string | null; last_verified_at: string | null; last_seen_at: string | null;
  verification_status: string | null; created_at: string; updated_at: string;
  saved: boolean; archived: boolean; interesting: boolean; user_notes: string | null;
  intelligence: Intelligence; priority_tier: number;
  evidence?: {source: string; type: string; content: string; recorded_at: string}[];
  application?: {id: number; status: string} | null;
}
export interface InternshipResults {items: Internship[]; total: number; page: number; page_size: number}
export interface InternshipDashboard {
  owner?: import("./types").Profile | null;
  upcoming_deadlines?: Internship[];
  stats: Record<string, number>;
  groups: (InternshipResults & {key: string; label: string})[];
}
export const internships = {
  preferences: () => request<{profile_id: number | null; preferences: InternshipPreferences; defaults: InternshipPreferences}>("/preferences"),
  savePreferences: (data: InternshipPreferences) => request<InternshipPreferences>("/preferences", {method: "PUT", body: JSON.stringify(data)}),
  taxonomy: () => request<Record<string, string[]>>("/departments"),
  dashboard: () => request<InternshipDashboard>("/internships/dashboard"),
  search: (filters: Record<string, string | number | boolean | null | undefined>) => request<InternshipResults>("/internships" + qs(filters)),
  details: (id: number) => request<Internship>(`/internships/${id}`),
  track: (id: number, data: Record<string, unknown>) => request<Internship>(`/internships/${id}`, {method: "PATCH", body: JSON.stringify(data)}),
  importUrl: (url: string) => request<{ingested: number; duplicates_skipped: number; errors: string[]}>("/internships/import-url", {method: "POST", body: JSON.stringify({url})}),
  importCsv: (content: string) => request<{ingested: number; duplicates_skipped: number; errors: string[]}>("/internships/import-csv", {method: "POST", body: JSON.stringify({content})}),
  reverify: (id: number) => request<{ingested: number; duplicates_skipped: number; errors: string[]}>(`/internships/${id}/reverify`, {method: "POST"}),
};
