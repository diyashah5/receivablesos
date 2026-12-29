import { Navigate, Route, Routes } from "react-router";
import Layout from "./components/Layout";
import HealthPage from "./pages/HealthPage";
import ImportsPage from "./pages/ImportsPage";
import NotFoundPage from "./pages/NotFoundPage";
import ReconciliationPage from "./pages/ReconciliationPage";

// Screens built so far: health (Task 1), imports (Task 2), reconciliation queue (Task 3). Other screens are added
// one task at a time, once their backend endpoints exist.
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/health" replace />} />
        <Route path="health" element={<HealthPage />} />
        <Route path="imports" element={<ImportsPage />} />
        <Route path="reconciliation" element={<ReconciliationPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
