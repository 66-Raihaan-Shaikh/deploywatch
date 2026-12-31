import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { api, ApiError } from "../api/client";
import type { Service, Summary } from "../types/api";
import { Availability } from "../components/monitoring/Charts";

const scheduler = { state: "disabled", monitoring_enabled: false, scheduler_enabled: false, scheduler_running: false, allowlist_configured: false, last_successful_cycle: null, last_error_category: null, in_flight_checks: 0, max_concurrent_checks: 4, poll_seconds: 5, retention_days: 30 };
const service = (id: number): Service => ({ id, name: `Service ${id}`, target_url: `https://service${id}.example.com`, description: null, environment: id % 2 ? "production" : "staging", check_interval_seconds: 60, request_timeout_seconds: 10, expected_status_code: 200, is_active: true, created_at: "2026-01-01T00:00:00Z", updated_at: "2026-01-01T00:00:00Z", monitoring_status: "unknown", monitoring_is_stale: null, latest_check_outcome: null, latest_check_is_current: null, last_checked_at: null, last_observed_at: null, last_response_time_ms: null, last_http_status_code: null, last_error_category: null });
const json = (data: unknown, status = 200) => new Response(JSON.stringify(data), { status, headers: { "Content-Type": "application/json" } });

function mockBackend(initial: Service[] = [], summaryOverride: Partial<Summary> = {}) {
  let items = [...initial];
  let rejectCreate = false;
  let rejectDelete = false;
  let deployments: Array<Record<string, unknown>> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input), "http://localhost");
    const method = init?.method ?? "GET";
    if (url.pathname.endsWith("/health/live")) return json({ status: "live" });
    if (url.pathname.endsWith("/health/ready")) return json({ status: "ready", database: "available" });
    if (url.pathname.endsWith("/monitoring/scheduler/status")) return json(scheduler);
    if (url.pathname.endsWith("/monitoring/timeseries")) return json({ window_hours: Number(url.searchParams.get("hours")), buckets: [] });
    if (url.pathname.endsWith("/monitoring/recent")) return json([]);
    if (url.pathname.endsWith("/incidents")) return json([]);
    if (url.pathname.endsWith("/deployments")) {
      if (method === "POST") {
        const body = JSON.parse(String(init?.body)) as Record<string, unknown>;
        const record = { ...body, id: 1, service_name: "Service 1", created_at: "2026-01-01T00:00:00Z" };
        deployments = [record, ...deployments];
        return json(record, 201);
      }
      return json(deployments);
    }
    if (url.pathname.endsWith("/monitoring/summary")) return json({ window_hours: 24, total_checks: 0, successful_checks: 0, failed_checks: 0, observed_uptime_percent: null, average_response_time_ms: null, latest_check: null, total_services: items.length, active_services: items.filter((s) => s.is_active).length, paused_services: 0, up_services: 0, down_services: 0, unknown_services: items.length, stale_services: 0, ...summaryOverride });
    if (/\/services\/\d+\/summary$/.test(url.pathname)) return json({ window_hours: 24, total_checks: 0, successful_checks: 0, failed_checks: 0, observed_uptime_percent: null, average_response_time_ms: null, latest_check: null });
    if (/\/services\/\d+\/checks$/.test(url.pathname)) return json({ items: [], total: 0, offset: 0, limit: 10 });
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
  it.each([[403, "not approved"], [409, "paused or a check is already running"], [429, "rate limit"], [503, "unavailable"]] as const)("explains manual check error %s", async (status, message) => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(json({ detail: "private detail" }, status)));
    await expect(api.check(1)).rejects.toThrow(message);
  });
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

it("distinguishes policy blocks, internal errors, failures and empty buckets", () => {
  const base = { start: "2026-01-01T00:00:00Z", end: "2026-01-01T01:00:00Z", successful_checks: 0, failed_checks: 0, policy_blocked_checks: 0, internal_error_checks: 0, average_response_time_ms: null };
  render(<Availability buckets={[{ ...base, policy_blocked_checks: 1 }, { ...base, start: "2026-01-01T01:00:00Z", internal_error_checks: 1 }, { ...base, start: "2026-01-01T02:00:00Z", failed_checks: 1 }, { ...base, start: "2026-01-01T03:00:00Z" }]} />);
  expect(screen.getByText("Policy blocked")).toBeInTheDocument();
  expect(screen.getByText("Internal error")).toBeInTheDocument();
  expect(screen.getByText("No checks")).toBeInTheDocument();
});

describe("workspace", () => {
  it("labels demo data and disables service mutations", async () => {
    mockBackend([service(1)]);
    vi.spyOn(api, "demo").mockResolvedValue({ demo_mode: true });
    window.history.pushState({}, "", "/services"); render(<App />);
    expect(await screen.findByText(/All displayed records are synthetic/)).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Add service" })).toBeDisabled();
    expect(await screen.findByRole("button", { name: "Edit Service 1" })).toBeDisabled();
  });
  it("shows incident alerts, recoveries, and recorded deployments on the overview", async () => {
    mockBackend([service(1)]);
    vi.spyOn(api, "eventOverview").mockResolvedValue({
      active_incidents: 1,
      open_incidents: [{ id: 1, service_id: 1, service_name: "Service 1", started_at: "2026-01-01T00:00:00Z", resolved_at: null, failure_reason: "Connection failed", config_revision: 1 }],
      recent_recoveries: [{ id: 2, service_id: 1, service_name: "Service 1", started_at: "2026-01-01T00:00:00Z", resolved_at: "2026-01-01T01:00:00Z", failure_reason: "Timeout", config_revision: 1 }],
      recent_deployments: [{ id: 1, service_id: 1, service_name: "Service 1", version: "v2", environment: "staging", outcome: "failure", notes: null, created_at: "2026-01-01T00:00:00Z" }],
    });
    render(<App />);
    expect(await screen.findByText(/Open · .*Connection failed/)).toBeInTheDocument();
    expect(screen.getByText(/Resolved ·/)).toBeInTheDocument();
    expect(screen.getByText(/v2 · staging · failure/)).toBeInTheDocument();
  });
  it("labels disabled monitoring and stale observations with distinct accessible messages", async () => {
    mockBackend([{ ...service(1), monitoring_status: "up", monitoring_is_stale: true }]);
    window.history.pushState({}, "", "/services/1"); render(<App />);
    const info = await screen.findByText(/Outbound monitoring is disabled/);
    expect(info.closest(".monitoring-info")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "View monitoring settings" })).toHaveAttribute("href", "/settings");
    expect(screen.getByText(/Last-known state:/).closest(".monitoring-warning")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run check" })).toBeDisabled();
  });
  it("prevents duplicate checks and reports a status mismatch", async () => {
    const user = userEvent.setup(); mockBackend([service(1)]);
    vi.spyOn(api, "scheduler").mockResolvedValue({ ...scheduler, state: "running", monitoring_enabled: true });
    let complete!: (value: Awaited<ReturnType<typeof api.check>>) => void;
    const check = vi.spyOn(api, "check").mockImplementation(() => new Promise((resolve) => { complete = resolve; }));
    window.history.pushState({}, "", "/services/1"); render(<App />);
    const button = await screen.findByRole("button", { name: "Run check" });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);
    expect(screen.getByRole("button", { name: "Running check…" })).toBeDisabled();
    expect(check).toHaveBeenCalledTimes(1);
    vi.useFakeTimers();
    await act(async () => complete({ id: 1, service_id: 1, checked_at: "2026-01-01T00:00:00Z", outcome: "failure", http_status_code: 201, response_time_ms: 10, error_category: "unexpected_status", error_description: null, trigger_type: "manual", config_revision: 1, is_current_configuration: true }));
    expect(screen.getByText(/Received HTTP 201; it did not match the expected status used for this check/)).toHaveClass("error-banner");
    expect(screen.getByRole("button", { name: "Please wait…" })).toBeDisabled();
    act(() => vi.advanceTimersByTime(5000));
    expect(screen.getByRole("button", { name: "Run check" })).toBeEnabled();
    vi.useRealTimers();
  });
  it("shows paused services cannot be checked", async () => {
    mockBackend([{ ...service(1), is_active: false, monitoring_status: "paused" }]);
    window.history.pushState({}, "", "/services/1"); render(<App />);
    expect(await screen.findByText(/This service is paused/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run check" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Resume" })).toBeEnabled();
  });
  it.each(["policy_blocked", "internal_error"] as const)("shows %s as a warning rather than downtime", async (outcome) => {
    const user = userEvent.setup(); mockBackend([service(1)]);
    vi.spyOn(api, "scheduler").mockResolvedValue({ ...scheduler, state: "running", monitoring_enabled: true });
    vi.spyOn(api, "check").mockResolvedValue({ id: 1, service_id: 1, checked_at: "2026-01-01T00:00:00Z", outcome, http_status_code: null, response_time_ms: null, error_category: null, error_description: null, trigger_type: "manual", config_revision: 1, is_current_configuration: true });
    window.history.pushState({}, "", "/services/1"); render(<App />);
    const button = await screen.findByRole("button", { name: "Run check" });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);
    expect(await screen.findByText((text) => text.startsWith(`Check completed: ${outcome.replaceAll("_", " ")}.`))).toHaveClass("monitoring-warning");
  });
  it("cleans up the cooldown timer on navigation", async () => {
    const user = userEvent.setup(); mockBackend([service(1)]);
    vi.spyOn(api, "scheduler").mockResolvedValue({ ...scheduler, state: "running", monitoring_enabled: true });
    vi.spyOn(api, "check").mockResolvedValue({ id: 1, service_id: 1, checked_at: "2026-01-01T00:00:00Z", outcome: "success", http_status_code: 200, response_time_ms: 10, error_category: null, error_description: null, trigger_type: "manual", config_revision: 1, is_current_configuration: true });
    const clearTimer = vi.spyOn(window, "clearTimeout");
    window.history.pushState({}, "", "/services/1"); const view = render(<App />);
    const button = await screen.findByRole("button", { name: "Run check" });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);
    await screen.findByRole("button", { name: "Please wait…" });
    act(() => view.unmount());
    expect(clearTimer).toHaveBeenCalled();
  });
  it.each(["success", "failure", "internal_error"] as const)("shows the completed %s result without treating it as an API error", async (outcome) => {
    const user = userEvent.setup(); mockBackend([service(1)]);
    vi.spyOn(api, "scheduler").mockResolvedValue({ ...scheduler, state: "running", monitoring_enabled: true });
    vi.spyOn(api, "check").mockResolvedValue({ id: 1, service_id: 1, checked_at: "2026-01-01T00:00:00Z", outcome, http_status_code: null, response_time_ms: null, error_category: null, error_description: null, trigger_type: "manual", config_revision: 1, is_current_configuration: true });
    window.history.pushState({}, "", "/services/1"); render(<App />);
    const button = await screen.findByRole("button", { name: "Run check" });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);
    expect(await screen.findByText((text) => text.startsWith(`Check completed: ${outcome.replaceAll("_", " ")}.`))).toBeInTheDocument();
    expect(api.check).toHaveBeenCalledTimes(1);
  });
  it.each([[403, "not approved"], [409, "already running"], [429, "rate limit"], [503, "unavailable"]] as const)("shows manual check API error %s", async (status, message) => {
    const user = userEvent.setup(); mockBackend([service(1)]);
    vi.spyOn(api, "scheduler").mockResolvedValue({ ...scheduler, state: "running", monitoring_enabled: true });
    vi.spyOn(api, "check").mockRejectedValue(new ApiError(message, status));
    window.history.pushState({}, "", "/services/1"); render(<App />);
    const button = await screen.findByRole("button", { name: "Run check" });
    await waitFor(() => expect(button).toBeEnabled());
    await user.click(button);
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(screen.getByRole("button", { name: "Run check" })).toBeEnabled();
  });
  it("opens service details and changes the monitoring window", async () => {
    const user = userEvent.setup(); const { fetchMock } = mockBackend([service(1)]); render(<App />);
    await user.click(await screen.findByRole("link", { name: "Service 1" }));
    expect(await screen.findByText("Check history")).toBeInTheDocument();
    expect(screen.getByText(/Outbound monitoring is disabled/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run check" })).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("Time window"), "6");
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => String(url).includes("timeseries?hours=6&service_id=1"))).toBe(true));
  });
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
  it("opens incident history and supports navigation", async () => {
    const user = userEvent.setup(); mockBackend(); render(<App />);
    await user.click(screen.getByRole("link", { name: /Incidents/ }));
    expect(await screen.findByText("No incidents on this page")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("link", { name: "Services" }));
    expect(await screen.findByRole("heading", { name: "Services" })).toBeInTheDocument();
  });
  it("records and displays a deployment", async () => {
    const user = userEvent.setup(); mockBackend([service(1)]);
    window.history.pushState({}, "", "/deployments"); render(<App />);
    await user.selectOptions(await screen.findByLabelText("Service"), "1");
    await user.type(screen.getByLabelText("Version or commit"), "v1.2");
    await user.selectOptions(screen.getByLabelText("Environment"), "staging");
    await user.click(screen.getByRole("button", { name: "Record deployment" }));
    expect(await screen.findByText("Deployment recorded.")).toBeInTheDocument();
    expect(await screen.findByText("v1.2")).toBeInTheDocument();
  });
});
