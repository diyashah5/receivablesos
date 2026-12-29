import { NavLink } from "react-router";

export default function NotFoundPage() {
  return (
    <div>
      <h1 className="text-xl font-semibold mb-2">Page not found</h1>
      <NavLink to="/health" className="text-sm text-blue-700 underline">
        Go to System health
      </NavLink>
    </div>
  );
}
