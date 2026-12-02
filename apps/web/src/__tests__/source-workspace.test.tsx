import {render,screen,fireEvent,waitFor} from "@testing-library/react";
import {beforeEach,describe,it,expect,vi} from "vitest";
import {SourceWorkspace} from "@/components/SourceWorkspace";
import * as api from "@/lib/api";
const source={key:"lever",display_name:"Lever company boards",description:"Approved public boards",state:"HEALTHY",enabled:true,requests_per_minute:20,requests_per_hour:300,timeout_seconds:25,retries:2,last_success_at:null,last_failure_at:null,last_error:null,cooldown_until:null,records_created:4,duplicates:3,requests:1,invalid_records:0,rate_limit_events:0,recent_runs:1,health_window:"Most recent 100 source runs"};
const row={title:"Fixture Intern",company_name:"Isolated component fixture",source_url:"https://example.com/job"};
const batch={id:7,kind:"URL",status:"PREVIEW",rows:[row],errors:[],summary:{},created_at:"2026-11-03T00:00:00Z"};
beforeEach(()=>vi.restoreAllMocks());
describe("Source workspace interactions",()=>{
 it("checks the selected source and enables/disables persistent configuration",async()=>{
  const call=vi.spyOn(api,"request").mockImplementation(async(path,options)=>path==="/sources"?[source]:options?.method==="POST"?{errors:[],ingested:0}:{});
  render(<SourceWorkspace view="sources"/>);
  fireEvent.click(await screen.findByRole("button",{name:"Check now"}));
  await waitFor(()=>expect(call).toHaveBeenCalledWith("/sources/lever/check",{method:"POST"}));
  await waitFor(()=>expect(screen.getByRole("button",{name:"Disable"})).toBeEnabled());
  fireEvent.click(screen.getByRole("button",{name:"Disable"}));
  await waitFor(()=>expect(call).toHaveBeenCalledWith("/sources/lever",{method:"PATCH",body:'{"enabled":false}'}));
 });
 it("saves edited source policy through the authenticated API",async()=>{
  const call=vi.spyOn(api,"request").mockImplementation(async path=>path==="/sources"?[source]:{});
  render(<SourceWorkspace view="sources"/>);fireEvent.click(await screen.findByRole("button",{name:"Configure"}));
  fireEvent.change(screen.getByLabelText(/timeout seconds/i),{target:{value:"40"}});
  fireEvent.click(screen.getByRole("button",{name:"Save policy"}));
  await waitFor(()=>expect(call).toHaveBeenCalledWith("/sources/lever",expect.objectContaining({method:"PATCH",body:expect.stringContaining('"timeout_seconds":40')})));
 });
 it("previews a URL without saving and confirms only after the user action",async()=>{
  const call=vi.spyOn(api,"request").mockImplementation(async(path)=>path==="/imports"?[]:path==="/imports/preview"?batch:{...batch,status:"CONFIRMED"});
  render(<SourceWorkspace view="imports"/>);
  await screen.findByText("No imports yet.");
  fireEvent.change(screen.getByLabelText(/Public Greenhouse/),{target:{value:"https://jobs.lever.co/fixture/job"}});
  fireEvent.click(screen.getByRole("button",{name:"Preview import"}));
  await screen.findByText(/Review import #7/);
  expect(call.mock.calls.some(([path])=>path.endsWith('/confirm'))).toBe(false);
  fireEvent.click(screen.getByRole("button",{name:"Confirm and save 1 records"}));
  await waitFor(()=>expect(call).toHaveBeenCalledWith("/imports/7/confirm",{method:"POST"}));
 });
 it("blocks confirmation for invalid rows and shows the row error",async()=>{
  vi.spyOn(api,"request").mockImplementation(async path=>path==="/imports"?[]:{...batch,errors:[{row:2,message:"A real company is required"}]});
  render(<SourceWorkspace view="imports"/>);await screen.findByText("No imports yet.");
  fireEvent.change(screen.getByLabelText(/Public Greenhouse/),{target:{value:"https://jobs.lever.co/fixture/job"}});fireEvent.click(screen.getByRole("button",{name:"Preview import"}));
  expect(await screen.findByText("Row 2: A real company is required")).toBeInTheDocument();expect(screen.getByRole("button",{name:"Confirm and save 1 records"})).toBeDisabled();
 });
 it("submits CSV header mapping for review and does not save immediately",async()=>{
  const call=vi.spyOn(api,"request").mockImplementation(async path=>path==="/imports"?[]:batch);
  render(<SourceWorkspace view="imports"/>);await screen.findByText("No imports yet.");
  fireEvent.change(screen.getByLabelText("Import method"),{target:{value:"CSV"}});
  fireEvent.change(screen.getByLabelText("CSV content"),{target:{value:"Role,Employer\nIntern,Fixture\n"}});
  fireEvent.change(screen.getByLabelText("Map Role"),{target:{value:"title"}});
  fireEvent.change(screen.getByLabelText("Map Employer"),{target:{value:"company_name"}});
  fireEvent.click(screen.getByRole("button",{name:"Preview import"}));
  await waitFor(()=>expect(call).toHaveBeenCalledWith("/imports/preview",expect.objectContaining({body:expect.stringContaining('"Role":"title"')})));
  expect(call.mock.calls.some(([path])=>path.endsWith('/confirm'))).toBe(false);
 });
 it("shows a meaningful API error and retries loading",async()=>{
  const call=vi.spyOn(api,"request").mockRejectedValueOnce(new Error("Database unavailable")).mockResolvedValue([]);
  render(<SourceWorkspace view="watchlist"/>);expect(await screen.findByRole("alert")).toHaveTextContent("Database unavailable");
  fireEvent.click(screen.getByRole("button",{name:"Reload data"}));await screen.findByText(/No companies configured yet/);expect(call).toHaveBeenCalledTimes(2);
 });
});
