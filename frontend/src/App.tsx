import { useEffect, useState } from "react";
import { createBrowserRouter, createRoutesFromElements, Link, Route } from "react-router";
import { RouterProvider } from "react-router/dom";
import { getSettings } from "./api";
import { EmptyState, PageHeader } from "./components/page";
import { Toaster } from "./components/ui/sonner";
import { ApplicationsPage } from "./pages/applications/ApplicationsPage";
import { SavedPage } from "./pages/applications/SavedPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DocumentPage } from "./pages/documents/DocumentPage";
import { DocumentsPage } from "./pages/documents/DocumentsPage";
import { AddJobPage } from "./pages/jobs/AddJobPage";
import { JobPage } from "./pages/jobs/JobPage";
import { JobsPage } from "./pages/jobs/JobsPage";
import { ProfilePage } from "./pages/ProfilePage";
import { SettingsPage } from "./pages/SettingsPage";
import { Shell } from "./Shell";
import { applyTheme } from "./theme";

/** Pages whose features arrive in later phases. They say so instead of showing sample data. */
const UPCOMING = [
  ["/interviews", "Interview Prep", "You will practise questions for each role here."],
] as const;

const ROUTES = createRoutesFromElements(
  <Route element={<Shell />}>
    <Route index element={<DashboardPage />} />
    <Route path="/settings" element={<SettingsPage />} />
    <Route path="/jobs" element={<JobsPage />} />
    <Route path="/jobs/new" element={<AddJobPage />} />
    <Route path="/jobs/:id" element={<JobPage />} />
    <Route path="/saved" element={<SavedPage />} />
    <Route path="/applications" element={<ApplicationsPage />} />
    <Route path="/documents" element={<DocumentsPage />} />
    <Route path="/documents/:id" element={<DocumentPage />} />
    <Route path="/profile" element={<ProfilePage />} />
    {UPCOMING.map(([path, title, text]) => (
      <Route
        key={path}
        path={path}
        element={
          <>
            <PageHeader title={title} />
            <EmptyState title="Not available yet">{text}</EmptyState>
          </>
        }
      />
    ))}
    <Route
      path="*"
      element={
        <>
          <PageHeader title="Page not found" />
          <Link to="/" className="text-primary underline">
            Go to the dashboard
          </Link>
        </>
      }
    />
  </Route>,
);

export function App() {
  const [router] = useState(() => createBrowserRouter(ROUTES));

  // The database wins over the browser's copy, for example after its site data was cleared.
  useEffect(() => {
    const controller = new AbortController();
    getSettings(controller.signal).then(
      (settings) => !controller.signal.aborted && applyTheme(settings.theme),
      () => undefined, // Each page reports connection problems itself.
    );
    return () => controller.abort();
  }, []);

  return (
    <>
      <RouterProvider router={router} />
      <Toaster position="top-center" />
    </>
  );
}
