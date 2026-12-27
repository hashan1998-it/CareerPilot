import {
  Briefcase,
  Bookmark,
  FileText,
  LayoutDashboard,
  ListChecks,
  Menu,
  MessagesSquare,
  Settings,
  UserRound,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router";
import { Button } from "./components/ui/button";
import { Sheet, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "./components/ui/sheet";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/jobs", label: "Discover Jobs", icon: Briefcase },
  { to: "/saved", label: "Saved Jobs", icon: Bookmark },
  { to: "/applications", label: "Applications", icon: ListChecks },
  { to: "/documents", label: "Documents", icon: FileText },
  { to: "/interviews", label: "Interview Prep", icon: MessagesSquare },
  { to: "/profile", label: "Profile", icon: UserRound },
  { to: "/settings", label: "Settings", icon: Settings },
];

function Navigation({ onNavigate }: { onNavigate?: () => void }) {
  return (
    <nav aria-label="Main">
      <ul className="space-y-1">
        {NAV.map(({ to, label, icon: Icon }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={to === "/"}
              onClick={onNavigate}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg border-l-4 px-3 py-2 text-sm ${
                  isActive
                    ? "border-primary bg-muted font-semibold text-primary"
                    : "border-transparent hover:bg-muted"
                }`
              }
            >
              <Icon aria-hidden size={18} />
              {label}
            </NavLink>
          </li>
        ))}
      </ul>
    </nav>
  );
}

export function Shell() {
  const [menuOpen, setMenuOpen] = useState(false);
  const navigated = useRef(false);
  const { pathname } = useLocation();
  const previousPath = useRef(pathname);

  // Tell keyboard and screen reader users that the page changed, but not on the first load.
  useEffect(() => {
    if (previousPath.current === pathname) return;
    previousPath.current = pathname;
    window.scrollTo(0, 0);
    document.getElementById("page-title")?.focus();
  }, [pathname]);

  // An open modal menu would leave the page unusable once the sidebar replaces it.
  useEffect(() => {
    const wide = window.matchMedia("(min-width: 64rem)");
    const close = () => setMenuOpen(false);
    wide.addEventListener("change", close);
    return () => wide.removeEventListener("change", close);
  }, []);

  return (
    <div className="lg:flex">
      <a
        href="#main"
        className="sr-only rounded-lg bg-primary px-4 py-2 text-primary-foreground focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-10 focus:px-4 focus:py-2"
      >
        Skip to content
      </a>

      <aside className="hidden lg:sticky lg:top-0 lg:block lg:h-screen lg:w-60 lg:shrink-0 lg:overflow-y-auto lg:border-r lg:bg-card lg:p-4">
        <p className="mb-6 px-3 text-lg font-semibold">CareerPilot AI</p>
        <Navigation />
      </aside>

      <header className="flex items-center gap-3 border-b bg-card px-4 py-3 lg:hidden">
        <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
          <SheetTrigger asChild>
            <Button variant="ghost" size="icon-lg" aria-label="Open menu">
              <Menu aria-hidden />
            </Button>
          </SheetTrigger>
          <SheetContent
            side="left"
            aria-describedby={undefined}
            className="overflow-y-auto data-[side=left]:sm:max-w-72"
            onCloseAutoFocus={(event) => {
              // After choosing a page, focus belongs on its heading, not back on the button.
              if (!navigated.current) return;
              navigated.current = false;
              event.preventDefault();
              document.getElementById("page-title")?.focus();
            }}
          >
            <SheetHeader>
              <SheetTitle>CareerPilot AI</SheetTitle>
            </SheetHeader>
            <div className="px-4 pb-4">
              <Navigation
                onNavigate={() => {
                  navigated.current = true;
                  setMenuOpen(false);
                }}
              />
            </div>
          </SheetContent>
        </Sheet>
        <p className="font-semibold">CareerPilot AI</p>
      </header>

      <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 py-6 focus:outline-none sm:px-8">
        <div className="mx-auto max-w-5xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
