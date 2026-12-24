import { Link } from "react-router-dom";
import { usePageTitle } from "../hooks/usePageTitle.js";

export default function NotFoundPage() {
  usePageTitle("Page not found");
  return (
    <div className="mx-auto max-w-md px-4 py-16 text-center">
      <h1 className="text-2xl font-semibold">Page not found</h1>
      <p className="mt-2 text-hud-muted">There is nothing at this address.</p>
      <p className="mt-4">
        <Link to="/" className="text-hud-accent underline">
          Back to dashboard
        </Link>
      </p>
    </div>
  );
}
