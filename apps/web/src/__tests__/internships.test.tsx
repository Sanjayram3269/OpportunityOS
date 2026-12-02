import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { PreferenceEditor } from "@/components/PreferencesPage";
import { InternshipCard, InternshipDashboard, InternshipsPage, InternshipDetails } from "@/components/InternshipsPage";
import { internships, type Internship, type InternshipPreferences } from "@/lib/internships";
import { checkProxyPath } from "@/lib/server/proxy";

const prefs = {
  opportunity_types:["INTERNSHIP"], departments:["Software Engineering"], subdepartments:[],
  custom_interests:[], department_priorities:[], skills:[], payment:"PAID_ONLY", exclude_unpaid:true,
  minimum_monthly_inr:10000, allow_unknown_compensation:false, residence_country:"India",
  worldwide_discovery:true, allow_international_onsite:true, require_verified_remote_eligibility:true,
  preferred_cities:["Chennai"], preferred_countries:[], arrangements:["REMOTE","ONSITE"], joining_months:["2027-01"],
  allow_unknown_joining:true,min_duration_weeks:null,max_duration_weeks:null,allow_unknown_duration:true,
  priority_rules:[],greenhouse_boards:["stripe"],currency_rates_to_inr:{INR:1},saved_searches:[],
} satisfies InternshipPreferences;
const opportunity = {
  id:10,title:"Software Intern",type:"INTERNSHIP",company_name:"Source Company",company_website:null,
  description:"A real source description",department:"Software Engineering",subdepartment:null,
  location:"Remote",country:null,arrangement:"REMOTE",remote_scope:"UNKNOWN",eligible_countries:[],
  eligibility_status:"UNKNOWN",eligibility_text:null,joining_month:null,start_date:null,end_date:null,
  application_opens_at:null,deadline:null,duration_weeks:null,compensation_text:null,compensation_status:"UNKNOWN",
  compensation_currency:null,compensation_min:null,compensation_max:null,compensation_frequency:null,compensation_verification:null,
  source_name:"greenhouse",source_url:"https://example.org/job",last_verified_at:null,last_seen_at:null,
  verification_status:null,created_at:"2026-11-02T00:00:00Z",updated_at:"2026-11-02T00:00:00Z",
  saved:false,archived:false,interesting:false,user_notes:null,priority_tier:8,
  intelligence:{score:0,recommended:false,components:{skills:0},exclusions:["Pay needs verification"],concerns:[],matched_skills:[],missing_requirements:[],normalized_monthly_inr:null,explanation:"Pay needs verification"},
} satisfies Internship;

beforeEach(() => {vi.restoreAllMocks();});
function editor() {return render(<PreferenceEditor initial={prefs} defaults={prefs} taxonomy={{"Software Engineering":["Backend Development"],Cybersecurity:["Cloud Security"]}} profileId={1} />);}

describe("Internship preferences", () => {
  it("saves custom stipend, multiple departments and custom interests", async () => {
    const save=vi.spyOn(internships,"savePreferences").mockResolvedValue(prefs);
    editor();
    fireEvent.change(screen.getByLabelText("Minimum monthly stipend (INR)"),{target:{value:"12500"}});
    const departments=screen.getAllByLabelText("Entire department");fireEvent.click(departments[1]);
    const interest=screen.getByLabelText(/Custom interests/);fireEvent.change(interest,{target:{value:"Quantum chips, Distributed storage"}});fireEvent.blur(interest);
    fireEvent.click(screen.getByText("Save preferences"));
    await waitFor(() => expect(save).toHaveBeenCalledWith(expect.objectContaining({minimum_monthly_inr:12500, departments:["Software Engineering","Cybersecurity"], custom_interests:["Quantum chips","Distributed storage"]})));
    expect(await screen.findByText(/Preferences saved/)).toBeInTheDocument();
  });
  it("searches departments and clears selections", () => {
    editor();fireEvent.change(screen.getByLabelText("Search departments"),{target:{value:"Cloud Security"}});
    expect(screen.queryByText("Backend Development")).not.toBeInTheDocument();
    expect(screen.getByText("Cloud Security")).toBeInTheDocument();
    fireEvent.click(screen.getByText("Clear selections"));expect(screen.getByText(/0 departments/)).toBeInTheDocument();
  });
  it("reports save errors and restores defaults", async () => {
    vi.spyOn(internships,"savePreferences").mockRejectedValue(new Error("Unable to reach database"));
    editor();fireEvent.click(screen.getByText("Save preferences"));expect(await screen.findByRole("alert")).toHaveTextContent("Unable to reach database");
    fireEvent.click(screen.getByText("Reset to your defaults"));expect(screen.getByRole("status")).toHaveTextContent("Defaults restored locally");
  });
});

describe("Internship records and dashboard", () => {
  it("shows unknown pay and country eligibility without claiming paid or worldwide", () => {
    render(<InternshipCard opportunity={opportunity} />);
    expect(screen.getByText("Compensation not disclosed")).toBeInTheDocument();
    expect(screen.getByText("Country eligibility needs review")).toBeInTheDocument();
    expect(screen.queryByText("Worldwide remote")).not.toBeInTheDocument();
  });
  it("saves a card through the API", async () => {
    const track=vi.spyOn(internships,"track").mockResolvedValue({...opportunity,saved:true});
    const changed=vi.fn();render(<InternshipCard opportunity={opportunity} onChange={changed}/>);
    fireEvent.click(screen.getByText("Save"));await waitFor(() => expect(track).toHaveBeenCalledWith(10,{saved:true}));expect(changed).toHaveBeenCalled();
  });
  it("renders actual counts and empty groups from the API", async () => {
    vi.spyOn(internships,"dashboard").mockResolvedValue({stats:{active_internships:42,matching_preferences:0},groups:[{key:"jan",label:"January 2027 — Remote and On-site",total:0,items:[],page:1,page_size:4}]});
    render(<InternshipDashboard/>);expect(await screen.findByText("42")).toBeInTheDocument();expect(screen.getByText(/No matching records/)).toBeInTheDocument();
  });
  it("reports dashboard errors with retry", async () => {
    vi.spyOn(internships,"dashboard").mockRejectedValue(new Error("Discovery unavailable"));
    render(<InternshipDashboard/>);expect(await screen.findByText("Discovery unavailable")).toBeInTheDocument();
  });
  it("applies joining and payment filters server-side", async () => {
    const search=vi.spyOn(internships,"search").mockResolvedValue({items:[],total:0,page:1,page_size:24});
    vi.spyOn(internships,"preferences").mockResolvedValue({profile_id:1,preferences:prefs,defaults:prefs});
    vi.spyOn(internships,"taxonomy").mockResolvedValue({"Software Engineering":[]});
    render(<InternshipsPage initialGroup="january"/>);
    await screen.findByText("No opportunities match these filters");
    fireEvent.change(screen.getByLabelText("Joining month"),{target:{value:"2027-01"}});
    fireEvent.change(screen.getByLabelText("Compensation"),{target:{value:"DISCLOSED"}});
    await waitFor(() => expect(search).toHaveBeenLastCalledWith(expect.objectContaining({joining_month:"2027-01",payment:"DISCLOSED",group:"january"})));
  });
  it("renders details, attribution and saves notes", async () => {
    vi.spyOn(internships,"details").mockResolvedValue(opportunity);
    const track=vi.spyOn(internships,"track").mockResolvedValue(opportunity);
    render(<InternshipDetails id={10}/>);
    await screen.findByText("Software Intern");
    fireEvent.change(screen.getByLabelText("Your notes"),{target:{value:"Verify semester availability"}});
    fireEvent.click(screen.getByText("Save notes"));await waitFor(() => expect(track).toHaveBeenCalledWith(10,{user_notes:"Verify semester availability"}));
    expect(screen.getByText("Open original application ↗")).toHaveAttribute("href","https://example.org/job");
  });
});

it("allows only the intended BFF internship endpoints", () => {
  for (const [method,path] of [["GET","preferences"],["PUT","preferences"],["GET","departments"],["GET","internships/dashboard"],["POST","internships/import-url"],["POST","internships/10/reverify"]]) expect(checkProxyPath(method,path.split("/"))).toEqual({allowed:true});
  expect(checkProxyPath("DELETE",["preferences"]).allowed).toBe(false);
});
