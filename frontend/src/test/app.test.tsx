import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { api, ApiError } from "../api/client";
import type { Service, Summary } from "../types/api";

const scheduler = { state: "disabled", monitoring_enabled: false, scheduler_enabled: false, scheduler_running: false, allowlist_configured: false, last_successful_cycle: null, last_error_category: null, in_flight_checks: 0, max_concurrent_checks: 4, poll_seconds: 5, retention_days: 30 };
const service = (id: number): Service => ({ id, name: `Service ${id}`, target_url: `https://service${id}.example.com`, description: null, environment: id % 2 ? "production" : "staging", check_interval_seconds: 60, request_timeout_seconds: 10, expected_status_code: 200, is_active: true, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z", monitoring_status: "unknown", monitoring_is_stale: null, latest_check_outcome: null, latest_check_is_current: null, last_checked_at: null, last_observed_at: null, last_response_time_ms: null, last_http_status_code: null, last_error_category: null });
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

function mockBackend(initial: Service[] = [], summaryOverride: Partial<Summary> = {}) {
  let items = [...initial];
  let rejectCreate = false;
  let rejectDelete = false;
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = init?.method ?? "GET";
    if (url.pathname.endsWith("/health/live")) return json({ status: "live" });
    if (url.pathname.endsWith("/health/ready")) return json({ status: "ready", database: "available" });
    if (url.pathname.endsWith("/monitoring/scheduler/status")) return json(scheduler);
    if (url.pathname.endsWith("/monitoring/summary")) return json({ window_hours: 24, total_checks: 0, successful_checks: 0, failed_checks: 0, observed_uptime_percent: null, average_response_time_ms: null, latest_check: null, total_services: items.length, active_services: items.filter((s) => s.is_active).length, paused_services: 0, up_services: 0, down_services: 0, unknown_services: items.length, stale_services: 0, ...summaryOverride });
    if (url.pathname.endsWith("/services") && method === "GET") {
      const filtered = items.filter((item) => (!url.searchParams.get("environment") || item.environment === url.searchParams.get("environment")) && (!url.searchParams.get("is_active") || String(item.is_active) === url.searchParams.get("is_active")));
      const offset = Number(url.searchParams.get("offset") ?? 0), limit = Number(url.searchParams.get("limit") ?? 10);
      return json({ items: filtered.slice(offset, offset + limit), total: filtered.length, offset, limit });
    }
    if (url.pathname.endsWith("/services") && method === "POST") {
      if (rejectCreate) return json({ detail: [{ loc: ["body", "target_url"], msg: "Value error, target not allowed" }] }, 422);
      const body = JSON.parse(String(init?.body)) as Partial<Service>;
      const created = { ...service(items.length + 1), ...body };
      items = [...items, created];
      return json(created, 201);
    }
    const match = url.pathname.match(/\/services\/(\d+)$/);
    if (match) {
      const id = Number(match[1]);
      const existing = items.find((item) => item.id === id);
      if (!existing) return json({ detail: "Not found" }, 404);
      if (method === "GET") return json(existing);
      if (method === "PATCH") {
        const updated = { ...existing, ...JSON.parse(String(init?.body)) } as Service;
        items = items.map((item) => item.id === id ? updated : item);
        return json(updated);
      }
      if (method === "DELETE") {
        if (rejectDelete) return json({ detail: "unavailable" }, 503);
        items = items.filter((item) => item.id !== id);
        return new Response(null, { status: 204 });
      }
    }
    return json({}, 404);
  });
  vi.stubGlobal("fetch", fetchMock);
  return { fetchMock, setRejectCreate: (value: boolean) => { rejectCreate = value; }, setRejectDelete: (value: boolean) => { rejectDelete = value; } };
}

beforeEach(() => { window.history.pushState({}, "", "/"); });

describe("API client", () => {
  it("uses same-origin requests and returns typed data", async () => {
    const { fetchMock } = mockBackend([service(1)]);
    expect((await api.service(1)).name).toBe("Service 1");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/services/1");
  });
  it("reports safe validation and network errors", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValueOnce(json({ detail: [{ loc: ["body", "name"], msg: "Value error, invalid" }] }, 422)).mockRejectedValueOnce(new TypeError("private detail")));
    await expect(api.createService({ name: "", target_url: "https://example.com", description: null, environment: "other", check_interval_seconds: 60, request_timeout_seconds: 10, expected_status_code: 200, is_active: true })).rejects.toMatchObject({ status: 422, fields: { name: "invalid" } });
    await expect(api.live()).rejects.toBeInstanceOf(ApiError);
  });
});

describe("workspace", () => {
  it("shows an explicit overview loading state", () => {
    vi.stubGlobal("fetch", vi.fn((_url: string, init: RequestInit) => new Promise<Response>((_resolve, reject) => {
      init.signal?.addEventListener("abort", () => reject(new DOMException("Aborted", "AbortError")), { once: true });
    })));
    render(<App />);
    expect(screen.getByText("Loading overview…")).toBeInTheDocument();
  });
  it("renders the empty overview without invented statistics", async () => {
    mockBackend(); render(<App />);
    expect(await screen.findByText("No services yet")).toBeInTheDocument();
    expect(screen.getByText("OBSERVED UPTIME").closest("article")).toHaveTextContent("—");
    expect(screen.getByText("Scheduler disabled")).toBeInTheDocument();
  });
  it("renders real summary values and navigates to settings", async () => {
    const user = userEvent.setup(); mockBackend([service(1)]); render(<App />);
    expect(await screen.findByText("Service 1")).toBeInTheDocument();
    expect(screen.getByText("TOTAL SERVICES").closest("article")).toHaveTextContent("1");
    await user.click(screen.getByRole("link", { name: "Settings" }));
    expect(await screen.findByRole("heading", { name: "Settings" })).toBeInTheDocument();
    expect(screen.getByText("Outbound monitoring").parentElement).toHaveTextContent("Disabled");
    expect(screen.getByText("Allowlist configured").parentElement).toHaveTextContent("No");
  });
  it("renders observed metrics and labels stale status", async () => {
    mockBackend([{ ...service(1), monitoring_status: "up", monitoring_is_stale: true }], { observed_uptime_percent: 97.5, average_response_time_ms: 132, stale_services: 1, up_services: 1 });
    render(<App />);
    expect(await screen.findByText("97.5%")).toBeInTheDocument();
    expect(screen.getByText("132 ms")).toBeInTheDocument();
    expect(screen.getByText("Stale observation")).toBeInTheDocument();
  });
  it("filters and paginates the service list", async () => {
    const user = userEvent.setup(); mockBackend(Array.from({ length: 11 }, (_, i) => service(i + 1))); window.history.pushState({}, "", "/services"); render(<App />);
    expect(await screen.findByText("Service 1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("Service 11")).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText("Environment filter"), "staging");
    expect(await screen.findByText("Service 2")).toBeInTheDocument();
    expect(screen.queryByText("Service 1")).not.toBeInTheDocument();
    await user.type(screen.getByLabelText("Search this page"), "not found");
    expect(screen.getByText(/No matches on this page/)).toBeInTheDocument();
  });
  it("validates and creates a service", async () => {
    const user = userEvent.setup(); mockBackend(); window.history.pushState({}, "", "/services"); render(<App />);
    await screen.findByText("No services yet");
    await user.click(screen.getAllByRole("button", { name: /add service/i })[0]);
    const dialog = within(screen.getByRole("dialog"));
    await user.click(dialog.getByRole("button", { name: "Add service" }));
    expect(dialog.getByText(/Enter a name between/)).toBeInTheDocument();
    await user.type(dialog.getByLabelText(/Service name/), "Payments");
    await user.type(dialog.getByLabelText(/Target URL/), "https://payments.example.com");
    await user.click(dialog.getByRole("button", { name: "Add service" }));
    expect(await screen.findByText("Payments")).toBeInTheDocument();
    expect(await screen.findByText("Service added successfully.")).toBeInTheDocument();
  });
  it("retains inputs and displays server validation errors", async () => {
    const user = userEvent.setup(); const backend = mockBackend(); backend.setRejectCreate(true); window.history.pushState({}, "", "/services"); render(<App />);
    await screen.findByText("No services yet"); await user.click(screen.getAllByRole("button", { name: /add service/i })[0]);
    const dialog = within(screen.getByRole("dialog"));
    await user.type(dialog.getByLabelText(/Service name/), "Payments");
    await user.type(dialog.getByLabelText(/Target URL/), "https://payments.example.com");
    await user.click(dialog.getByRole("button", { name: "Add service" }));
    expect(await dialog.findByText("target not allowed")).toBeInTheDocument();
    expect(dialog.getByLabelText(/Service name/)).toHaveValue("Payments");
  });
  it("edits, pauses and resumes after successful responses", async () => {
    const user = userEvent.setup(); const backend = mockBackend([{ ...service(1), description: "old" }]); window.history.pushState({}, "", "/services"); render(<App />);
    await screen.findByText("Service 1"); await user.click(screen.getByRole("button", { name: "Edit Service 1" }));
    const dialog = within(await screen.findByRole("dialog"));
    await user.clear(dialog.getByLabelText(/Description/));
    await user.click(dialog.getByRole("button", { name: "Save changes" }));
    await screen.findByText("Service updated successfully.");
    const patch = backend.fetchMock.mock.calls.find(([url, init]) => String(url).endsWith("/services/1") && init?.method === "PATCH");
    expect(JSON.parse(String(patch?.[1]?.body))).toEqual({ description: null });
    await user.click(await screen.findByRole("button", { name: "Pause Service 1" }));
    expect(await screen.findByRole("button", { name: "Resume Service 1" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Resume Service 1" }));
    expect(await screen.findByRole("button", { name: "Pause Service 1" })).toBeInTheDocument();
  });
  it("requires confirmation and keeps the service when deletion fails", async () => {
    const user = userEvent.setup(); const backend = mockBackend([service(1)]); backend.setRejectDelete(true); window.history.pushState({}, "", "/services"); render(<App />);
    await screen.findByText("Service 1"); await user.click(screen.getByRole("button", { name: "Delete Service 1" }));
    const dialog = within(screen.getByRole("dialog"));
    expect(dialog.getByText(/permanently deletes its associated monitoring history/)).toBeInTheDocument();
    expect(backend.fetchMock.mock.calls.some(([, init]) => init?.method === "DELETE")).toBe(false);
    await user.click(dialog.getByRole("button", { name: "Delete service" }));
    expect(await dialog.findByRole("alert")).toHaveTextContent("unavailable");
    expect(screen.getByRole("button", { name: "Delete Service 1" })).toBeInTheDocument();
    backend.setRejectDelete(false);
    await user.click(dialog.getByRole("button", { name: "Delete service" }));
    await waitFor(() => expect(screen.queryByText("Service 1")).not.toBeInTheDocument());
  });
  it("labels planned pages and supports navigation", async () => {
    const user = userEvent.setup(); mockBackend(); render(<App />);
    await user.click(screen.getByRole("link", { name: /Incidents/ }));
    expect(await screen.findByText("Incidents is not available yet")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Go to services" }));
    expect(await screen.findByRole("heading", { name: "Services" })).toBeInTheDocument();
  });
});
