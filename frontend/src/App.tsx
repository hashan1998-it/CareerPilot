import { useEffect } from "react";
import { BrowserRouter, Link, Route, Routes } from "react-router";
import { getSettings } from "./api";
import { EmptyState, PageHeader } from "./components/page";
import { Toaster } from "./components/ui/sonner";
import { DashboardPage } from "./pages/DashboardPage";
import { SettingsPage } from "./pages/SettingsPage";
import { Shell } from "./Shell";
import { applyTheme } from "./theme";

/** Pages whose features arrive in later phases. They say so instead of showing sample data. */
const UPCOMING = [
  ["/jobs", "Discover Jobs", "Vacancies from your job sources will be listed here."],
  ["/saved", "Saved Jobs", "Jobs you save will be listed here."],
  ["/applications", "Applications", "You will track each application and its history here."],
  ["/documents", "Documents", "Your tailored CVs and cover letters will be kept here."],
  ["/interviews", "Interview Prep", "You will practise questions for each role here."],
  ["/profile", "Profile", "You will import your CV and check your details here."],
] as const;

export function App() {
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
      <BrowserRouter>
        <Routes>
          <Route element={<Shell />}>
            <Route index element={<DashboardPage />} />
            <Route path="/settings" element={<SettingsPage />} />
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
          </Route>
        </Routes>
      </BrowserRouter>
      <Toaster />
    </>
  );
}
