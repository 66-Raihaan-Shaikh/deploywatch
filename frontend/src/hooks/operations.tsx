import { createContext, useCallback, useContext, useEffect, useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api/client";
import type { SchedulerStatus } from "../types/api";

type Connection = "checking" | "available" | "unavailable";
interface Operations { live: Connection; ready: Connection; scheduler: SchedulerStatus | null; schedulerError: boolean; demo: boolean; refresh: () => void; revision: number; changed: () => void }
const Context = createContext<Operations | null>(null);

export function OperationsProvider({ children }: { children: ReactNode }) {
  const [live, setLive] = useState<Connection>("checking");
  const [ready, setReady] = useState<Connection>("checking");
  const [scheduler, setScheduler] = useState<SchedulerStatus | null>(null);
  const [schedulerError, setSchedulerError] = useState(false);
  const [demo, setDemo] = useState(false);
  const [revision, setRevision] = useState(0);
  const [refreshKey, setRefreshKey] = useState(0);
  const refresh = useCallback(() => setRefreshKey((value) => value + 1), []);
  const changed = useCallback(() => setRevision((value) => value + 1), []);
  useEffect(() => {
    const controller = new AbortController();
    async function check() {
      const [liveness, readiness, scheduling, demonstration] = await Promise.allSettled([
        api.live(controller.signal), api.ready(controller.signal), api.scheduler(controller.signal), api.demo(controller.signal),
      ]);
      if (controller.signal.aborted) return;
      setLive(liveness.status === "fulfilled" ? "available" : "unavailable");
      setReady(readiness.status === "fulfilled" ? "available" : "unavailable");
      setScheduler(scheduling.status === "fulfilled" ? scheduling.value : null);
      setSchedulerError(scheduling.status === "rejected");
      setDemo(demonstration.status === "fulfilled" && demonstration.value.demo_mode);
    }
    void check();
    const timer = window.setInterval(() => void check(), 30000);
    return () => { controller.abort(); window.clearInterval(timer); };
  }, [refreshKey]);
  return <Context.Provider value={{ live, ready, scheduler, schedulerError, demo, refresh, revision, changed }}>{children}</Context.Provider>;
}

export function useOperations() {
  const value = useContext(Context);
  if (!value) throw new Error("OperationsProvider is required");
  return value;
}
