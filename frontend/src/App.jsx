import { useState } from "react";
import Call from "./pages/Call";
import Chat from "./pages/Chat";
import OfficerDashboard from "./pages/OfficerDashboard";

const TABS = [
  { id: "chat", label: "💬 Chat / चैट" },
  { id: "call", label: "📞 Voice / कॉल" },
  { id: "officer", label: "🏛 Officer Dashboard" },
];

export default function App() {
  const [page, setPage] = useState("chat");

  return (
    <div className="flex h-screen flex-col bg-slate-100">
      <header className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">
            CG
          </div>
          <div>
            <div className="text-sm font-bold text-slate-800">CPGRAMS AI Portal</div>
            <div className="text-[10px] text-slate-400">DARPG · AI-assisted grievance intake (demo build)</div>
          </div>
        </div>
        <nav className="flex gap-1">
          {TABS.map((t) => (
            <button
              key={t.id}
              onClick={() => setPage(t.id)}
              className={
                page === t.id
                  ? "rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white shadow-sm"
                  : "rounded-lg px-4 py-2 text-xs font-medium text-slate-600 transition hover:bg-slate-100"
              }
            >
              {t.label}
            </button>
          ))}
        </nav>
      </header>
      <main className="relative min-h-0 flex-1">
        {page === "chat" && <Chat />}
        {page === "call" && <Call />}
        {page === "officer" && <OfficerDashboard />}
      </main>
    </div>
  );
}
