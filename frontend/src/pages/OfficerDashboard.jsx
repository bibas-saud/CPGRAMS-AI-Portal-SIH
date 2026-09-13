import { useEffect, useMemo, useState } from "react";
import { confirmLink, officerDetail, officerList, rejectLink, updateStatus } from "../api/client";

const STATUS_STYLES = {
  filed: "bg-blue-100 text-blue-700",
  in_progress: "bg-amber-100 text-amber-700",
  resolved: "bg-emerald-100 text-emerald-700",
};

const NEXT_STATUS = { filed: ["in_progress"], in_progress: ["resolved"], resolved: [] };

function priorityColor(score) {
  if (score >= 20) return "bg-red-600 text-white";
  if (score >= 12) return "bg-orange-500 text-white";
  if (score >= 8) return "bg-amber-400 text-slate-900";
  return "bg-slate-200 text-slate-700";
}

export default function OfficerDashboard() {
  const [rows, setRows] = useState(null);
  const [deptFilter, setDeptFilter] = useState("");
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [busyStatus, setBusyStatus] = useState(false);
  const [busyLink, setBusyLink] = useState(false);
  const [error, setError] = useState(false);

  async function load(filter = deptFilter) {
    setError(false);
    try {
      const data = await officerList(filter || null);
      setRows(data);
    } catch {
      setError(true);
    }
  }

  useEffect(() => {
    load("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const departmentOptions = useMemo(() => {
    if (!rows) return [];
    return [...new Set(rows.map((r) => r.department))].sort();
  }, [rows]);

  async function openRow(row) {
    setSelected(row);
    setDetail(null);
    try {
      const d = await officerDetail(row.complaint_id);
      setDetail(d);
    } catch {
      setDetail({ error: true });
    }
  }

  async function changeStatus(newStatus) {
    if (!detail || busyStatus) return;
    setBusyStatus(true);
    try {
      await updateStatus(detail.complaint_id, newStatus);
      await load();
      setDetail({ ...detail, status: newStatus });
    } catch {
      // keep old status on failure
    } finally {
      setBusyStatus(false);
    }
  }

  async function reviewLink(action) {
    if (!detail || busyLink) return;
    setBusyLink(true);
    try {
      const result = action === "confirm" ? await confirmLink(detail.complaint_id) : await rejectLink(detail.complaint_id);
      setDetail({
        ...detail,
        primary_complaint_id: result.primary_complaint_id,
        link_status: result.link_status,
        possibly_related: result.primary_complaint_id !== null && result.link_status === null,
      });
      await load();
      // also refresh the freshly opened detail so linked list/priority are current
      const fresh = await officerDetail(detail.complaint_id);
      setDetail(fresh);
    } catch {
      // keep current view on failure
    } finally {
      setBusyLink(false);
    }
  }

  return (
    <div className="flex h-full flex-col bg-slate-50">
      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
        <div className="flex items-center gap-3">
          <span className="text-sm font-semibold text-slate-800">Officer Dashboard</span>
          <select
            value={deptFilter}
            onChange={(e) => {
              setDeptFilter(e.target.value);
              load(e.target.value);
            }}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs outline-none focus:border-indigo-400"
          >
            <option value="">All departments</option>
            {departmentOptions.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </div>
        <button
          onClick={() => load()}
          className="rounded-lg bg-indigo-600 px-4 py-1.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700"
        >
          Refresh
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-4">
        {error && (
          <div className="rounded-lg bg-red-50 px-4 py-3 text-sm text-red-700">
            Backend unreachable — is uvicorn running on port 8000?
          </div>
        )}
        {rows === null && !error && <div className="py-10 text-center text-sm text-slate-400">Loading…</div>}
        {rows !== null && rows.length === 0 && (
          <div className="py-10 text-center text-sm text-slate-400">No complaints found</div>
        )}

        {rows && rows.length > 0 && (
          <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 text-[11px] uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-3 py-3">ID</th>
                  <th className="px-3 py-3">Category</th>
                  <th className="px-3 py-3">Location</th>
                  <th className="px-3 py-3 text-right">Days</th>
                  <th className="px-3 py-3 text-right">Linked</th>
                  <th className="px-3 py-3 text-right">Priority</th>
                  <th className="px-3 py-3">AI summary (EN)</th>
                  <th className="px-3 py-3">Status</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr
                    key={r.complaint_id}
                    onClick={() => openRow(r)}
                    className="cursor-pointer border-t border-slate-100 transition hover:bg-indigo-50/60"
                  >
                    <td className="px-3 py-3 font-mono text-[11px] text-slate-600">
                      {r.complaint_id}
                      {r.possibly_related && (
                        <span className="ml-1 rounded bg-purple-100 px-1 py-0.5 text-[9px] font-semibold text-purple-700">
                          review
                        </span>
                      )}
                      {r.link_status === "confirmed" && (
                        <span className="ml-1 rounded bg-emerald-100 px-1 py-0.5 text-[9px] font-semibold text-emerald-700">
                          related ✓
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-3">{r.category_id}</td>
                    <td className="px-3 py-3 text-slate-500">{r.pincode_or_area || "—"}</td>
                    <td className="px-3 py-3 text-right">{r.days_waiting}</td>
                    <td className="px-3 py-3 text-right">
                      {r.linked_count > 0 ? (
                        <span className="rounded-full bg-red-100 px-2 py-0.5 font-semibold text-red-700">
                          {r.linked_count}
                        </span>
                      ) : (
                        0
                      )}
                    </td>
                    <td className="px-3 py-3 text-right">
                      <span className={`inline-block rounded-full px-2 py-1 font-bold ${priorityColor(r.live_priority)}`}>
                        {r.live_priority.toFixed(1)}
                      </span>
                    </td>
                    <td className="max-w-[240px] truncate px-3 py-3 text-slate-600">{r.ai_summary_en}</td>
                    <td className="px-3 py-3">
                      <span className={`rounded-full px-2 py-1 text-[10px] font-semibold ${STATUS_STYLES[r.status]}`}>
                        {r.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {selected && (
        <div className="absolute inset-0 z-20 flex justify-end bg-slate-900/40" onClick={() => setSelected(null)}>
          <div
            className="h-full w-[560px] max-w-[92vw] overflow-y-auto bg-white shadow-2xl"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="sticky top-0 flex items-center justify-between border-b border-slate-200 bg-white px-6 py-4">
              <div>
                <div className="font-mono text-sm text-slate-800">{selected.complaint_id}</div>
                <div className="text-xs text-slate-400">
                  {detail ? `${detail.department} · SLA ${detail.sla_days}d` : "loading…"}
                </div>
              </div>
              <button onClick={() => setSelected(null)} className="text-xs text-indigo-600 hover:underline">
                Close
              </button>
            </div>

            {!detail ? (
              <div className="py-16 text-center text-sm text-slate-400">Loading…</div>
            ) : detail.error ? (
              <div className="p-6 text-sm text-red-600">Failed to load detail</div>
            ) : (
              <div className="space-y-6 px-6 py-5">
                {detail.possibly_related && (
                  <div className="rounded-lg bg-purple-50 px-4 py-3">
                    <div className="text-xs font-medium text-purple-700">possibly related — review</div>
                    <div className="mt-2 flex gap-2">
                      <button
                        disabled={busyLink}
                        onClick={() => reviewLink("confirm")}
                        className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-40"
                      >
                        Related — keep linked
                      </button>
                      <button
                        disabled={busyLink}
                        onClick={() => reviewLink("reject")}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-600 shadow-sm transition hover:bg-slate-50 disabled:opacity-40"
                      >
                        Not related — unlink
                      </button>
                    </div>
                  </div>
                )}

                {detail.link_status === "confirmed" && (
                  <div className="rounded-lg bg-emerald-50 px-4 py-3">
                    <div className="text-xs font-medium text-emerald-700">
                      Related ✓ — confirmed by officer review
                    </div>
                    <button
                      disabled={busyLink}
                      onClick={() => reviewLink("reject")}
                      className="mt-2 text-[11px] text-slate-500 hover:text-slate-700 hover:underline disabled:opacity-40"
                    >
                      Change: mark not related
                    </button>
                  </div>
                )}

                {detail.link_status === "rejected" && (
                  <div className="rounded-lg bg-slate-100 px-4 py-3 text-xs text-slate-500">
                    Marked not related by officer review
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3 text-xs">
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <div className="text-[10px] uppercase text-slate-400">Category</div>
                    <div className="font-medium text-slate-700">{detail.category_id}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <div className="text-[10px] uppercase text-slate-400">Citizen language</div>
                    <div className="font-medium text-slate-700">{detail.language === "hi" ? "हिंदी" : "English"}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <div className="text-[10px] uppercase text-slate-400">Base priority (frozen)</div>
                    <div className="font-medium text-slate-700">{detail.base_priority.toFixed(1)}</div>
                  </div>
                  <div className="rounded-lg bg-slate-50 px-3 py-2">
                    <div className="text-[10px] uppercase text-slate-400">Live priority</div>
                    <div className="font-bold text-slate-800">{detail.live_priority.toFixed(1)}</div>
                  </div>
                </div>

                <div>
                  <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Collected fields
                  </div>
                  <div className="space-y-1">
                    {Object.entries(detail.collected_fields || {}).map(([k, v]) => (
                      <div key={k} className="flex gap-2 text-xs">
                        <span className="w-40 shrink-0 font-mono text-slate-500">{k}</span>
                        <span className="text-slate-700">{v}</span>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Full transcript (citizen's own words)
                  </div>
                  <div className="space-y-2">
                    {(detail.transcript || []).map((m, i) => (
                      <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                        <div
                          className={
                            m.role === "user"
                              ? "max-w-[80%] rounded-2xl rounded-br-sm bg-indigo-50 px-3 py-2 text-xs text-slate-800"
                              : "max-w-[80%] rounded-2xl rounded-bl-sm bg-slate-100 px-3 py-2 text-xs text-slate-600"
                          }
                        >
                          <span className="mr-1 font-semibold text-slate-400">
                            {m.role === "user" ? "👤" : "🤖"}
                          </span>
                          {m.content}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {detail.linked_complaint_ids?.length > 0 && (
                  <div>
                    <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                      Linked complaints ({detail.linked_complaint_ids.length})
                    </div>
                    <div className="flex flex-wrap gap-2">
                      {detail.linked_complaint_ids.map((id) => (
                        <span key={id} className="rounded-full bg-slate-100 px-3 py-1 font-mono text-[10px] text-slate-600">
                          {id}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div>
                  <div className="mb-2 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
                    Update status
                  </div>
                  <div className="flex gap-2">
                    {NEXT_STATUS[detail.status]?.length === 0 && (
                      <span className="text-xs text-slate-400">Already resolved</span>
                    )}
                    {NEXT_STATUS[detail.status]?.map((s) => (
                      <button
                        key={s}
                        disabled={busyStatus}
                        onClick={() => changeStatus(s)}
                        className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-40"
                      >
                        → {s}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
