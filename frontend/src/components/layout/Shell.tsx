import { Activity, Box, ChevronRight, GitBranch, LayoutDashboard, Menu, Settings, ShieldCheck, Siren, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import { useOperations } from "../../hooks/operations";

const links = [
  { to: "/", label: "Overview", icon: LayoutDashboard },
  { to: "/services", label: "Services", icon: Box },
  { to: "/incidents", label: "Incidents", icon: Siren },
  { to: "/deployments", label: "Deployments", icon: GitBranch },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function Shell() {
  const [open, setOpen] = useState(false);
  const menuButton = useRef<HTMLButtonElement>(null);
  const closeButton = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!open) return;
    closeButton.current?.focus();
    const onKeyDown = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    window.addEventListener("keydown", onKeyDown);
    return () => { window.removeEventListener("keydown", onKeyDown); menuButton.current?.focus(); };
  }, [open]);
  const { live, ready, scheduler, demo } = useOperations();
  const apiLabel = live === "checking" ? "Checking API" : live === "available" ? "API connected" : "API unavailable";
  const schedulerLabel = !scheduler ? "Scheduler unavailable" : scheduler.state === "running" ? "Scheduler running" : scheduler.state === "degraded" ? "Scheduler degraded" : "Scheduler disabled";
  return <div className="workspace">
    <a className="skip-link" href="#main-content">Skip to content</a>
    <aside className={`sidebar ${open ? "sidebar-open" : ""}`} aria-label="Workspace navigation">
      <div className="brand"><span className="brand-mark"><Activity size={19} strokeWidth={2.5} /></span><span>Deploy<span className="brand-accent">Watch</span></span><button ref={closeButton} className="icon-button mobile-close" aria-label="Close navigation" onClick={() => setOpen(false)}><X size={19} /></button></div>
      <div className="workspace-label">WORKSPACE</div>
      <nav aria-label="Primary navigation" className="navigation">
        {links.map(({ to, label, icon: Icon }) => <NavLink key={to} to={to} end={to === "/"} onClick={() => setOpen(false)} className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}><Icon size={18} /><span>{label}</span></NavLink>)}
      </nav>
      <div className="sidebar-bottom"><div className="sidebar-note"><ShieldCheck size={17} /><div><strong>{demo ? "Demo workspace" : "Local workspace"}</strong><span>Operator-controlled monitoring</span></div></div><NavLink to="/settings" className="sidebar-help" onClick={() => setOpen(false)}><Settings size={16} /> Workspace settings <ChevronRight size={14} /></NavLink></div>
    </aside>
    {open && <button className="mobile-scrim" aria-label="Close navigation" onClick={() => setOpen(false)} />}
    <div className="workspace-main"><header className="topbar"><div className="topbar-left"><button ref={menuButton} className="icon-button menu-button" aria-label="Open navigation" aria-expanded={open} onClick={() => setOpen(true)}><Menu size={20} /></button><span className="breadcrumb">WORKSPACE <ChevronRight size={13} /> <strong>Operations</strong></span></div><div className="topbar-status" aria-live="polite"><span className={`connection-label ${live}`}><i />{apiLabel}</span><span className="top-divider" /><span className={`scheduler-label ${scheduler?.state ?? "unknown"}`}><i />{schedulerLabel}</span></div></header>
      {demo && <div className="demo-banner" role="status"><strong>Read-only demonstration.</strong> All displayed records are synthetic; monitoring execution is disabled. <a href="https://github.com/66-Raihaan-Shaikh/deploywatch/releases/tag/v0.1.0">Run the interactive local release</a>.</div>}
      {live === "available" && ready === "unavailable" && <div className="global-warning" role="status">The API is reachable, but the database is unavailable. Some data may not load.</div>}
      <main id="main-content" className="content" tabIndex={-1}><Outlet /></main>
    </div>
  </div>;
}
