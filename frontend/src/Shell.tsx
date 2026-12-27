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
  X,
} from "lucide-react";
import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation } from "react-router";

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
                    ? "border-accent bg-hover font-semibold text-accent"
                    : "border-transparent text-ink hover:bg-hover"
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
  const drawer = useRef<HTMLDialogElement>(null);
  const { pathname } = useLocation();
  const previousPath = useRef(pathname);

  // Tell keyboard and screen reader users that the page changed, but not on the first load.
  useEffect(() => {
    if (previousPath.current === pathname) return;
    previousPath.current = pathname;
    window.scrollTo(0, 0);
    document.getElementById("page-title")?.focus();
  }, [pathname]);

  // An open modal drawer would leave the page unusable once the sidebar replaces it.
  useEffect(() => {
    const wide = window.matchMedia("(min-width: 64rem)");
    const close = () => drawer.current?.close();
    wide.addEventListener("change", close);
    return () => wide.removeEventListener("change", close);
  }, []);

  return (
    <div className="lg:flex">
      <a
        href="#main"
        className="sr-only rounded-lg bg-accent px-4 py-2 text-on-accent focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-10 focus:px-4 focus:py-2"
      >
        Skip to content
      </a>

      <aside className="hidden lg:sticky lg:top-0 lg:block lg:h-screen lg:w-60 lg:shrink-0 lg:overflow-y-auto lg:border-r lg:border-line lg:bg-surface lg:p-4">
        <p className="mb-6 px-3 text-lg font-semibold">CareerPilot AI</p>
        <Navigation />
      </aside>

      <header className="flex items-center gap-3 border-b border-line bg-surface px-4 py-3 lg:hidden">
        <button
          type="button"
          aria-label="Open menu"
          aria-haspopup="dialog"
          onClick={() => drawer.current?.showModal()}
          className="rounded-lg p-2 hover:bg-hover"
        >
          <Menu aria-hidden size={22} />
        </button>
        <p className="font-semibold">CareerPilot AI</p>
      </header>

      <dialog
        ref={drawer}
        aria-label="Menu"
        onClick={(event) => {
          if (event.target === event.currentTarget) event.currentTarget.close();
        }}
        className="m-0 h-dvh max-h-none w-72 max-w-[85vw] bg-surface text-ink backdrop:bg-black/50"
      >
        <div className="min-h-full p-4">
          <div className="mb-4 flex items-center justify-between">
            <p className="px-3 text-lg font-semibold">CareerPilot AI</p>
            <button
              type="button"
              aria-label="Close menu"
              onClick={() => drawer.current?.close()}
              className="rounded-lg p-2 hover:bg-hover"
            >
              <X aria-hidden size={22} />
            </button>
          </div>
          <Navigation onNavigate={() => drawer.current?.close()} />
        </div>
      </dialog>

      <main id="main" tabIndex={-1} className="min-w-0 flex-1 px-4 py-6 focus:outline-none sm:px-8">
        <div className="mx-auto max-w-5xl">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
