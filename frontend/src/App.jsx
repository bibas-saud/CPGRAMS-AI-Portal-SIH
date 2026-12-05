import { useEffect, useState } from "react";
import { warmUp } from "./api/client";
import Call from "./pages/Call";
import Chat from "./pages/Chat";
import OfficerDashboard from "./pages/OfficerDashboard";
import Track from "./pages/Track";
import { Icon, LogoMark } from "./components/ui";
import strings from "./i18n/strings.json";

const TABS = [
  { id: "chat", icon: "chat", label: "Chat", hi: "चैट" },
  { id: "call", icon: "mic", label: "Voice", hi: "वॉयस" },
  { id: "track", icon: "search", label: "Track", hi: "स्थिति" },
  { id: "officer", icon: "grid", label: "Officer", hi: "अधिकारी" },
];

export default function App() {
  const [page, setPage] = useState("chat");
  const [trackId, setTrackId] = useState("");
  const [apiStatus, setApiStatus] = useState("checking");

  useEffect(() => {
    let alive = true;
    const checkApi = async () => {
      const ok = await warmUp();
      if (alive) setApiStatus(ok ? "ready" : "offline");
    };
    checkApi();
    // Keep a demo tab's backend warm while it is open.
    const timer = setInterval(checkApi, 10 * 60 * 1000);
    return () => {
      alive = false;
      clearInterval(timer);
    };
  }, []);

  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [page]);

  function openTrack(complaintId = "") {
    setTrackId(complaintId);
    setPage("track");
  }

  return (
    <div className="flex h-dvh flex-col overflow-hidden bg-slate-50 text-slate-900">
      <header className="z-40 shrink-0 border-b border-slate-200/80 bg-white/90 backdrop-blur-md">
        <div className="mx-auto flex h-14 max-w-7xl items-center gap-2.5 px-4 sm:h-16 sm:gap-3 sm:px-6">
          <LogoMark className="h-9 w-9 sm:h-10 sm:w-10" />
          <div className="min-w-0">
            <div className="truncate text-[13px] font-extrabold tracking-tight text-slate-900 sm:text-sm">
              CPGRAMS <span className="text-indigo-600">AI</span>
            </div>
            <div className="hidden truncate text-[11px] text-slate-500 sm:block">
              {strings.app_tagline.en}
            </div>
          </div>

          <nav className="ml-auto hidden items-center gap-1 rounded-xl bg-slate-100/80 p-1 md:flex">
            {TABS.map((tab) => {
              const active = page === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setPage(tab.id)}
                  className={`flex items-center gap-2 rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                    active
                      ? "bg-white text-indigo-700 shadow-sm ring-1 ring-slate-200"
                      : "text-slate-600 hover:text-slate-900"
                  }`}
                >
                  <Icon name={tab.icon} className="h-4 w-4" />
                  {tab.label}
                </button>
              );
            })}
          </nav>

          <div className="ml-auto flex items-center gap-2 md:ml-4">
            <span
              className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 sm:inline-flex ${
                apiStatus === "ready"
                  ? "bg-emerald-50 text-emerald-700 ring-emerald-200"
                  : apiStatus === "checking"
                    ? "bg-amber-50 text-amber-700 ring-amber-200"
                    : "bg-rose-50 text-rose-700 ring-rose-200"
              }`}
            >
              <span
                className={`h-1.5 w-1.5 animate-pulse rounded-full ${
                  apiStatus === "ready"
                    ? "bg-emerald-500"
                    : apiStatus === "checking"
                      ? "bg-amber-500"
                      : "bg-rose-500"
                }`}
              />
              {apiStatus === "ready"
                ? strings.common.online.en
                : apiStatus === "checking"
                  ? strings.common.waking.en
                  : strings.common.offline.en}
            </span>
          </div>
        </div>
      </header>

      <main className="relative min-h-0 flex-1 overflow-hidden pb-16 md:pb-0">
        {page === "chat" && (
          <Chat onTrack={openTrack} onNavigate={setPage} />
        )}
        {page === "call" && (
          <Call onTrack={openTrack} onNavigate={setPage} />
        )}
        {page === "track" && (
          <Track
            initialId={trackId}
            onNewComplaint={() => setPage("chat")}
            onOfficer={() => setPage("officer")}
          />
        )}
        {page === "officer" && <OfficerDashboard />}
      </main>

      <nav className="fixed inset-x-0 bottom-0 z-40 border-t border-slate-200 bg-white/95 pb-[env(safe-area-inset-bottom)] backdrop-blur md:hidden">
        <div className="grid grid-cols-4">
          {TABS.map((tab) => {
            const active = page === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setPage(tab.id)}
                aria-label={tab.label}
                className={`flex flex-col items-center gap-1 py-2.5 text-[10px] font-semibold transition ${
                  active ? "text-indigo-700" : "text-slate-500"
                }`}
              >
                <span
                  className={`flex h-8 w-8 items-center justify-center rounded-xl ${
                    active ? "bg-indigo-50 text-indigo-700" : "text-slate-500"
                  }`}
                >
                  <Icon name={tab.icon} className="h-5 w-5" />
                </span>
                <span className={active ? "text-indigo-700" : ""}>{tab.label}</span>
              </button>
            );
          })}
        </div>
      </nav>
    </div>
  );
}
