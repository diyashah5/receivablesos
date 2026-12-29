import { Navigate, Route, Routes } from "react-router";
import Layout from "./components/Layout";
import HealthPage from "./pages/HealthPage";
import NotFoundPage from "./pages/NotFoundPage";

// Only the health page exists in Task 1. Other screens are added
// one task at a time, once their backend endpoints exist.
export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Navigate to="/health" replace />} />
        <Route path="health" element={<HealthPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
