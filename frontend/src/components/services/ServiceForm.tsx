import { useRef, useState } from "react";
import type { FormEvent } from "react";
import { AlertCircle, LoaderCircle } from "lucide-react";
import { ApiError, api } from "../../api/client";
import type { Environment, Service, ServiceInput } from "../../types/api";
import { Dialog } from "../ui/Dialog";

const defaults: ServiceInput = { name: "", target_url: "", description: null, environment: "other", check_interval_seconds: 60, request_timeout_seconds: 10, expected_status_code: 200, is_active: true };
type FormData = Omit<ServiceInput, "check_interval_seconds" | "request_timeout_seconds" | "expected_status_code" | "description"> & { description: string; check_interval_seconds: string; request_timeout_seconds: string; expected_status_code: string };

function initial(service?: Service): FormData {
  const value = service ?? defaults;
  return { name: value.name, target_url: value.target_url, description: value.description ?? "", environment: value.environment, is_active: value.is_active, check_interval_seconds: String(value.check_interval_seconds), request_timeout_seconds: String(value.request_timeout_seconds), expected_status_code: String(value.expected_status_code) };
}

export function validateService(form: FormData): Record<string, string> {
  const errors: Record<string, string> = {};
  if (!form.name.trim() || form.name.trim().length > 100) errors.name = "Enter a name between 1 and 100 characters.";
  if (form.description.length > 500) errors.description = "Description must be 500 characters or fewer.";
  try {
    const url = new URL(form.target_url);
    if (form.target_url !== form.target_url.trim() || !["http:", "https:"].includes(url.protocol) || !url.hostname || url.username || url.password) throw new Error();
  } catch { errors.target_url = "Enter a valid HTTP or HTTPS URL without credentials."; }
  const interval = Number(form.check_interval_seconds), timeout = Number(form.request_timeout_seconds), status = Number(form.expected_status_code);
  if (!form.check_interval_seconds || !Number.isInteger(interval) || interval < 30 || interval > 3600) errors.check_interval_seconds = "Enter a whole number from 30 to 3600.";
  if (!form.request_timeout_seconds || !Number.isInteger(timeout) || timeout < 1 || timeout > 30) errors.request_timeout_seconds = "Enter a whole number from 1 to 30.";
  else if (timeout >= interval) errors.request_timeout_seconds = "Timeout must be shorter than the check interval.";
  if (!form.expected_status_code || !Number.isInteger(status) || status < 100 || status > 599) errors.expected_status_code = "Enter a whole number from 100 to 599.";
  return errors;
}

export function ServiceForm({ service, onClose, onSaved }: { service?: Service; onClose: () => void; onSaved: (message: string) => void }) {
  const [form, setForm] = useState<FormData>(() => initial(service));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  function update<K extends keyof FormData>(key: K, value: FormData[K]) { setForm((current) => ({ ...current, [key]: value })); setErrors((current) => ({ ...current, [key]: "" })); }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (submitting.current) return;
    const validation = validateService(form);
    if (Object.keys(validation).length) { setErrors(validation); setError("Please review the highlighted fields."); return; }
    const payload: ServiceInput = { ...form, name: form.name.trim(), description: form.description === "" ? null : form.description, check_interval_seconds: Number(form.check_interval_seconds), request_timeout_seconds: Number(form.request_timeout_seconds), expected_status_code: Number(form.expected_status_code) };
    submitting.current = true;
    setBusy(true); setError("");
    try {
      if (service) {
        const changes: Partial<ServiceInput> = {};
        for (const key of Object.keys(payload) as (keyof ServiceInput)[]) {
          if (payload[key] !== service[key]) Object.assign(changes, { [key]: payload[key] });
        }
        await api.updateService(service.id, changes);
      } else await api.createService(payload);
      onSaved(service ? "Service updated successfully." : "Service added successfully.");
    } catch (issue) {
      if (issue instanceof ApiError) { setErrors(issue.fields); setError(issue.message); }
      else setError("Could not save this service. Please try again.");
    } finally { submitting.current = false; setBusy(false); }
  }
  const fieldError = (name: string) => errors[name] ? <span className="field-error" id={`${name}-error`}>{errors[name]}</span> : null;
  const attrs = (name: string) => ({ "aria-invalid": Boolean(errors[name]), "aria-describedby": errors[name] ? `${name}-error` : undefined });
  return <Dialog title={service ? "Edit service" : "Add a service"} onClose={onClose} busy={busy}>
    <p className="dialog-intro">{service ? "Update the configuration for this service." : "Register an endpoint to bring it into your workspace."}</p>
    <form onSubmit={submit} noValidate>
      <div className="form-body">
        {error && <div className="form-alert" role="alert"><AlertCircle size={16} />{error}</div>}
        <label className="field">Service name <span className="required">*</span><input autoFocus required value={form.name} onChange={(e) => update("name", e.target.value)} placeholder="e.g. Customer API" maxLength={100} {...attrs("name")} />{fieldError("name")}</label>
        <label className="field">Target URL <span className="required">*</span><input type="url" required value={form.target_url} onChange={(e) => update("target_url", e.target.value)} placeholder="https://api.example.com/health" {...attrs("target_url")} /><span className="field-hint">HTTP or HTTPS endpoint. Private and local addresses are not allowed.</span>{fieldError("target_url")}</label>
        <label className="field">Description <span className="optional">Optional</span><textarea value={form.description} onChange={(e) => update("description", e.target.value)} rows={2} maxLength={500} placeholder="What does this service do?" {...attrs("description")} />{fieldError("description")}</label>
        <div className="form-grid"><label className="field">Environment<select value={form.environment} onChange={(e) => update("environment", e.target.value as Environment)}><option value="production">Production</option><option value="staging">Staging</option><option value="development">Development</option><option value="other">Other</option></select></label><label className="field">Expected status<input type="number" min="100" max="599" value={form.expected_status_code} onChange={(e) => update("expected_status_code", e.target.value)} {...attrs("expected_status_code")} />{fieldError("expected_status_code")}</label></div>
        <div className="form-grid"><label className="field">Check interval <span className="field-unit">seconds</span><input type="number" min="30" max="3600" value={form.check_interval_seconds} onChange={(e) => update("check_interval_seconds", e.target.value)} {...attrs("check_interval_seconds")} />{fieldError("check_interval_seconds")}</label><label className="field">Request timeout <span className="field-unit">seconds</span><input type="number" min="1" max="30" value={form.request_timeout_seconds} onChange={(e) => update("request_timeout_seconds", e.target.value)} {...attrs("request_timeout_seconds")} />{fieldError("request_timeout_seconds")}</label></div>
        <label className="check-field"><input type="checkbox" checked={form.is_active} onChange={(e) => update("is_active", e.target.checked)} /><span><strong>Service active</strong><small>Paused services will not be monitored.</small></span></label>
        <div className="form-note"><AlertCircle size={16} /><span>Registering a service does not approve its hostname for outbound monitoring. An operator must configure the allowlist.</span></div>
      </div>
      <div className="dialog-actions"><button className="button secondary" type="button" onClick={onClose} disabled={busy}>Cancel</button><button className="button primary" type="submit" disabled={busy}>{busy && <LoaderCircle size={16} className="spin" />}{busy ? "Saving…" : service ? "Save changes" : "Add service"}</button></div>
    </form>
  </Dialog>;
}
