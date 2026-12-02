import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import RelationshipWorkspace from "@/components/RelationshipWorkspace";
import * as api from "@/lib/api";
import { checkProxyPath } from "@/lib/server/proxy";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

const contact = { id: 4, company_id: 1, name: "Fixture Recruiter", title: "Technical Recruiter", status: "RESEARCHED", metadata: {} };
const approved = { id: 3, subject: "Internship question", body: "A message under review.", channel: "LINKEDIN",
  contact, status: "DRAFT", approval_current: false, smtp_available: false, digest: "a".repeat(64),
  review: { destination: "https://www.linkedin.com/in/fixture-profile/", evidence: [] } };

function setup(initial = approved) {
  let draft = initial;
  const call = vi.spyOn(api, "request").mockImplementation(async (path, options) => {
    if (path.startsWith("/relationships?") || path === "/relationships/watch" || path.endsWith("/evidence")) return [];
    if (path === "/campaigns") return { campaigns: [] };
    if (path === "/relationships/companies/1") return { company: {id: 1, name: "Isolated fixture" },
      research: [], contacts: [], opportunities: [] };
    if (path === "/relationships/contacts/4") return { contact, messages: [], reminders: [], events: [], applications: [] };
    if (options?.method === "POST") {
      const transitions: Record<string, string> = {
        submit: "PENDING_APPROVAL", approve: "APPROVED", ready: "READY_TO_SEND", "manual-sent": "SENT",
      };
      const step = path.split("/").at(-1) ?? "";
      draft = { ...draft, status: transitions[step] ?? draft.status,
        approval_current: draft.approval_current || step === "approve",
        ...(step === "delivery" ? { handoff_at: "2026-11-21T06:00:00Z" } : {}) };
    }
    return draft;
  });
  render(<RelationshipWorkspace companyId={1} contactId={4} messageId={3} opportunityId={0} />);
  return call;
}

it("requires separate confirmation for review, approval, readiness, manual handoff, and sent status", async () => {
  const call = setup();
  const steps = ["Submit for review", "Approve exact message", "Mark ready for delivery", "Start manual handoff", "Record manual send"];
  for (const name of steps) {
    const action = await screen.findByRole("button", { name });
    expect(action).toBeDisabled();
    const checkbox = screen.getByRole("checkbox", { name: /I (reviewed the exact recipient|sent this exact message)/ });
    fireEvent.click(checkbox);
    fireEvent.click(action);
  }
  await waitFor(() => expect(screen.getByTestId("relationship-delivery-status")).toHaveTextContent(/^sent$/));
  expect(call).toHaveBeenCalledWith("/relationships/messages/3/delivery", expect.objectContaining({
    body: JSON.stringify({ digest: approved.digest, confirm: true, mode: "MANUAL" }),
  }));
  expect(call).toHaveBeenCalledWith("/relationships/messages/3/manual-sent", expect.objectContaining({
    body: JSON.stringify({ digest: approved.digest, confirm: true }),
  }));
});

it("keeps delivery controls disabled for stale approval", async () => {
  setup({ ...approved, status: "READY_TO_SEND" });
  const action = await screen.findByRole("button", { name: "Start manual handoff" });
  fireEvent.click(screen.getByRole("checkbox", { name: /I reviewed the exact recipient/ }));
  expect(action).toBeDisabled();
});

it("rejects incorrect methods and arbitrary relationship proxy destinations", () => {
  expect(checkProxyPath("POST", ["relationships", "messages", "42", "decision", "approve"]).allowed).toBe(true);
  expect(checkProxyPath("GET", ["relationships", "messages", "42", "delivery"]).allowed).toBe(false);
  expect(checkProxyPath("POST", ["relationships", "messages", "42", "decision", "send"]).allowed).toBe(false);
  expect(checkProxyPath("POST", ["relationships", "messages", "..", "delivery"]).allowed).toBe(false);
});
