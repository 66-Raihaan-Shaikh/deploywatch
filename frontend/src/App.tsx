import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Shell } from "./components/layout/Shell";
import { OperationsProvider } from "./hooks/operations";
import { Incidents, Deployments } from "./pages/Events";
import { Overview } from "./pages/Overview";
import { Services } from "./pages/Services";
import { Settings } from "./pages/Settings";
import { ServiceDetails } from "./pages/ServiceDetails";

export default function App() {
  return <BrowserRouter><OperationsProvider><Routes><Route element={<Shell />}><Route index element={<Overview />} /><Route path="services" element={<Services />} /><Route path="services/:id" element={<ServiceDetails />} /><Route path="settings" element={<Settings />} /><Route path="incidents" element={<Incidents />} /><Route path="deployments" element={<Deployments />} /><Route path="*" element={<Navigate to="/" replace />} /></Route></Routes></OperationsProvider></BrowserRouter>;
}
