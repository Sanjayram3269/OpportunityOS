import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import ApplicationPacket from "@/components/ApplicationPacket";
import * as api from "@/lib/api";
import { checkProxyPath } from "@/lib/server/proxy";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const draft = {
  instructions: "", fields: [], motivation: "", letter: "", proposal: "", scope: "",
  pricing: "", deliverables: "", milestones: "", contract_status: "", resume_export_id: null,
  interviews: [], archived: false,
};
const packet = {
  status: "DRAFT", tracking_status: "NOT_APPLIED", draft, digest: "a".repeat(64), blockers: [],
  attachment_error: null, approved_at: null, submission: null, exports: [],
  snapshot: {
    role: "Fixture intern", company: "Isolated fixture", type: "INTERNSHIP", opportunity_id: 8,
    destination: "https://example.org/apply", requirements: [], eligibility: { deadline: "UNKNOWN" },
    fields: [], resume: null,
  },
};

it("requires fresh confirmation for review, approval and portal handoff", async () => {
  const call = vi.spyOn(api, "request").mockImplementation(async path => {
    if (path.endsWith("/timeline")) return { events: [] };
    if (path.endsWith("/review")) return { ...packet, status: "PENDING_APPROVAL" };
    if (path.endsWith("/approve")) return { ...packet, status: "APPROVED" };
    return packet;
  });
  render(<ApplicationPacket id="3" />);
  expect(await screen.findByRole("button", { name: "Request approval" })).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed/ }));
  fireEvent.click(screen.getByRole("button", { name: "Request approval" }));
  expect(await screen.findByRole("button", { name: "Approve this snapshot" })).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed/ }));
  fireEvent.click(screen.getByRole("button", { name: "Approve this snapshot" }));
  expect(await screen.findByRole("button", { name: "Confirm manual portal handoff" })).toBeDisabled();
  expect(call).toHaveBeenCalledWith("/application-workspace/3/approve", expect.objectContaining({
    body: JSON.stringify({ digest: packet.digest, confirm: true }),
  }));
});

it("blocks review when a required field is unresolved", async () => {
  vi.spyOn(api, "request").mockImplementation(async path => path.endsWith("/timeline")
    ? { events: [] } : { ...packet, blockers: ["Work authorization"] });
  render(<ApplicationPacket id="3" />);
  await screen.findByText("Work authorization");
  fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed/ }));
  await waitFor(() => expect(screen.getByRole("button", { name: "Request approval" })).toBeDisabled());
});

it("allowlists only expected preparation operations", () => {
  expect(checkProxyPath("POST", ["application-workspace", "3", "handoff"]).allowed).toBe(true);
  expect(checkProxyPath("GET", ["application-workspace", "3", "handoff"]).allowed).toBe(false);
  expect(checkProxyPath("POST", ["application-workspace", "3", "submit"]).allowed).toBe(false);
});
