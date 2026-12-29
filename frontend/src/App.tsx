import { Navigate, Route, Routes } from "react-router";
import Layout from "./components/Layout";
import AuditPage from "./pages/AuditPage";
import HealthPage from "./pages/HealthPage";
import ImportsPage from "./pages/ImportsPage";
import NotFoundPage from "./pages/NotFoundPage";
import ReconciliationPage from "./pages/ReconciliationPage";

// Screens built so far: health (Task 1), imports (Task 2), reconciliation + review (Tasks 3-4), audit (Task 5). Other screens are added
// one task at a time, once their backend endpoints exist.
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/health" replace />} />
        <Route path="health" element={<HealthPage />} />
        <Route path="imports" element={<ImportsPage />} />
        <Route path="reconciliation" element={<ReconciliationPage />} />
        <Route path="audit" element={<AuditPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
