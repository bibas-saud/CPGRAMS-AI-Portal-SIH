import { useEffect, useMemo, useState } from "react";
import {
  confirmLink,
  officerDepartments,
  officerDetail,
  officerList,
  officerStats,
  rejectLink,
  updateStatus,
} from "../api/client";
import {
  EmptyState,
  Icon,
  PriorityBadge,
  Spinner,
  StatusBadge,
} from "../components/ui";
import strings from "../i18n/strings.json";

const STATUS_NEXT = {
  filed: [{ key: "in_progress", label: strings.officer.mark_in_progress.en }],
  in_progress: [{ key: "resolved", label: strings.officer.mark_resolved.en }],
  resolved: [],
};

const STAT_STYLES = {
  total: {
    icon: "file",
    wrap: "bg-indigo-50 text-indigo-600",
    value: "text-indigo-700",
  },
  filed: {
    icon: "file",
    wrap: "bg-blue-50 text-blue-600",
    value: "text-blue-700",
  },
  in_progress: {
    icon: "clock",
    wrap: "bg-amber-50 text-amber-600",
    value: "text-amber-700",
  },
  resolved: {
    icon: "check",
    wrap: "bg-emerald-50 text-emerald-600",
    value: "text-emerald-700",
  },
  high_priority: {
    icon: "trend",
    wrap: "bg-rose-50 text-rose-600",
    value: "text-rose-700",
  },
};

function humanizeField(key) {
  return key
    .replace(/_/g, " ")
    .replace(/\b\w/g, (character) => character.toUpperCase());
}

function formatDateTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

export default function OfficerDashboard() {
  const [rows, setRows] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [stats, setStats] = useState(null);
  const [deptFilter, setDeptFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState(null);
  const [detail, setDetail] = useState(null);
  const [busyStatus, setBusyStatus] = useState(false);
  const [busyLink, setBusyLink] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [lastUpdated, setLastUpdated] = useState(null);

  async function load(filter = deptFilter) {
    setLoading(true);
    setError(false);
    try {
      const [list, departmentList, counts] = await Promise.all([
        officerList(filter || null),
        officerDepartments(),
        officerStats(),
      ]);
      setRows(list);
      setDepartments(departmentList);
      setStats(counts);
      setLastUpdated(new Date());
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load("");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Keep the priority queue live without a manual refresh.
  useEffect(() => {
    const timer = setInterval(() => {
      if (!selected) load();
    }, 60_000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, deptFilter]);

  useEffect(() => {
    if (!selected) return undefined;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKeyDown = (event) => {
      if (event.key === "Escape") setSelected(null);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.body.style.overflow = previousOverflow;
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [selected]);

  const filteredRows = useMemo(() => {
    if (!rows) return [];
    const query = search.trim().toLowerCase();
    return rows.filter((row) => {
      if (statusFilter && row.status !== statusFilter) return false;
      if (!query) return true;
      return [
        row.complaint_id,
        row.category_name,
        row.subcategory_name,
        row.pincode_or_area,
        row.ai_summary_en,
        row.department,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase()
        .includes(query);
    });
  }, [rows, search, statusFilter]);

  async function openRow(row) {
    setSelected(row);
    setDetail(null);
    try {
      const result = await officerDetail(row.complaint_id);
      setDetail(result);
    } catch {
      setDetail({ error: true });
    }
  }

  async function changeStatus(nextStatus) {
    if (!detail || busyStatus) return;
    setBusyStatus(true);
    try {
      await updateStatus(detail.complaint_id, nextStatus);
      await load();
      const fresh = await officerDetail(detail.complaint_id);
      setDetail(fresh);
    } catch {
      // keep the current view if the update fails
    } finally {
      setBusyStatus(false);
    }
  }

  async function reviewLink(action) {
    if (!detail || busyLink) return;
    setBusyLink(true);
    try {
      const result =
        action === "confirm"
          ? await confirmLink(detail.complaint_id)
          : await rejectLink(detail.complaint_id);
      setDetail({
        ...detail,
        primary_complaint_id: result.primary_complaint_id,
        link_status: result.link_status,
        possibly_related:
          result.primary_complaint_id !== null && result.link_status === null,
      });
      await load();
      const fresh = await officerDetail(detail.complaint_id);
      setDetail(fresh);
    } catch {
      // keep the current view if the review fails
    } finally {
      setBusyLink(false);
    }
  }

  const statCards = [
    { key: "total", label: strings.officer.total.en, value: stats?.total ?? 0 },
    { key: "filed", label: strings.officer.filed.en, value: stats?.filed ?? 0 },
    { key: "in_progress", label: strings.officer.in_progress.en, value: stats?.in_progress ?? 0 },
    { key: "resolved", label: strings.officer.resolved.en, value: stats?.resolved ?? 0 },
    { key: "high_priority", label: strings.officer.high_priority.en, value: stats?.high_priority ?? 0 },
  ];

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-7xl px-4 pb-24 pt-6 sm:px-6">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <h1 className="text-xl font-black tracking-tight text-slate-900 sm:text-2xl">
                {strings.officer.title.en}
              </h1>
              <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-50 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-emerald-700 ring-1 ring-emerald-200">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
                {strings.officer.live.en}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-500">{strings.officer.subtitle.en}</p>
          </div>
          <div className="flex items-center gap-2">
            {lastUpdated && (
              <span className="hidden text-[11px] text-slate-400 sm:inline">
                {strings.officer.updated.en} {lastUpdated.toLocaleTimeString()}
              </span>
            )}
            <button
              onClick={() => load()}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
            >
              <Icon name="refresh" className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              {strings.common.refresh.en}
            </button>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-5">
          {statCards.map((card) => {
            const style = STAT_STYLES[card.key];
            return (
              <div
                key={card.key}
                className="rounded-2xl border border-slate-200 bg-white p-3.5 shadow-sm"
              >
                <div className={`flex h-8 w-8 items-center justify-center rounded-lg ${style.wrap}`}>
                  <Icon name={style.icon} className="h-4 w-4" />
                </div>
                <div className={`mt-2 text-2xl font-black tabular-nums ${style.value}`}>
                  {card.value}
                </div>
                <div className="text-[11px] font-medium text-slate-500">{card.label}</div>
              </div>
            );
          })}
        </div>

        <div className="mt-5 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Icon
                name="search"
                className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              />
              <input
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder={strings.officer.search.en}
                className="w-full rounded-xl border border-slate-300 py-2.5 pl-9 pr-3 text-xs outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
              />
            </div>
            <select
              value={deptFilter}
              onChange={(event) => {
                setDeptFilter(event.target.value);
                load(event.target.value);
              }}
              className="rounded-xl border border-slate-300 px-3 py-2.5 text-xs text-slate-700 outline-none focus:border-indigo-400"
            >
              <option value="">{strings.officer.all_departments.en}</option>
              {departments.map((department) => (
                <option key={department} value={department}>
                  {department}
                </option>
              ))}
            </select>
            <select
              value={statusFilter}
              onChange={(event) => setStatusFilter(event.target.value)}
              className="rounded-xl border border-slate-300 px-3 py-2.5 text-xs text-slate-700 outline-none focus:border-indigo-400"
            >
              <option value="">{strings.officer.all_statuses.en}</option>
              <option value="filed">{strings.status.filed.en}</option>
              <option value="in_progress">{strings.status.in_progress.en}</option>
              <option value="resolved">{strings.status.resolved.en}</option>
            </select>
          </div>
        </div>

        {error && (
          <div className="mt-4 flex flex-col items-start gap-2 rounded-2xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-700 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <div className="font-semibold">{strings.officer.error_title.en}</div>
              <div className="text-xs">{strings.officer.error_desc.en}</div>
            </div>
            <button
              onClick={() => load()}
              className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-rose-700"
            >
              {strings.common.retry.en}
            </button>
          </div>
        )}

        {loading && rows === null && (
          <div className="mt-4 grid gap-3">
            {[0, 1, 2].map((index) => (
              <div key={index} className="h-20 animate-pulse rounded-2xl bg-slate-200/60" />
            ))}
          </div>
        )}

        {rows !== null && filteredRows.length === 0 && !error && (
          <div className="mt-4">
            <EmptyState
              icon="search"
              title={strings.officer.empty_title.en}
              description={strings.officer.empty_desc.en}
              action={
                <button
                  onClick={() => {
                    setSearch("");
                    setStatusFilter("");
                    setDeptFilter("");
                    load("");
                  }}
                  className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                >
                  {strings.common.refresh.en}
                </button>
              }
            />
          </div>
        )}

        {filteredRows.length > 0 && (
          <>
            <div className="mt-4 hidden overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm md:block">
              <div className="overflow-x-auto">
                <table className="w-full min-w-[920px] text-left text-xs">
                  <thead className="sticky top-0 z-10 bg-slate-50 text-[10px] uppercase tracking-wide text-slate-500">
                    <tr>
                      <th className="px-4 py-3 font-semibold">Complaint</th>
                      <th className="px-4 py-3 font-semibold">Category</th>
                      <th className="px-4 py-3 font-semibold">Location</th>
                      <th className="px-3 py-3 text-right font-semibold">Days</th>
                      <th className="px-3 py-3 text-right font-semibold">Linked</th>
                      <th className="px-3 py-3 text-right font-semibold">Priority</th>
                      <th className="px-4 py-3 font-semibold">AI summary (EN)</th>
                      <th className="px-4 py-3 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredRows.map((row) => (
                      <tr
                        key={row.complaint_id}
                        onClick={() => openRow(row)}
                        onKeyDown={(event) => {
                          if (event.key === "Enter" || event.key === " ") {
                            event.preventDefault();
                            openRow(row);
                          }
                        }}
                        tabIndex={0}
                        role="button"
                        className="cursor-pointer border-t border-slate-100 transition hover:bg-indigo-50/50 focus:bg-indigo-50/50 focus:outline-none"
                      >
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-1.5">
                            <span className="font-mono text-[11px] font-semibold text-slate-700">
                              {row.complaint_id}
                            </span>
                            {row.possibly_related && (
                              <span className="rounded bg-purple-100 px-1.5 py-0.5 text-[9px] font-bold text-purple-700">
                                review
                              </span>
                            )}
                            {row.link_status === "confirmed" && (
                              <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[9px] font-bold text-emerald-700">
                                linked ✓
                              </span>
                            )}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <div className="font-semibold text-slate-800">{row.category_name}</div>
                          {row.subcategory_name && (
                            <div className="text-[10px] text-slate-400">{row.subcategory_name}</div>
                          )}
                        </td>
                        <td className="px-4 py-3 text-slate-500">
                          {row.pincode_or_area || "—"}
                        </td>
                        <td className="px-3 py-3 text-right tabular-nums text-slate-600">
                          {row.days_waiting}
                        </td>
                        <td className="px-3 py-3 text-right">
                          {row.linked_count > 0 ? (
                            <span className="rounded-full bg-rose-100 px-2 py-0.5 text-[10px] font-bold text-rose-700">
                              {row.linked_count}
                            </span>
                          ) : (
                            <span className="text-slate-400">0</span>
                          )}
                        </td>
                        <td className="px-3 py-3 text-right">
                          <PriorityBadge score={row.live_priority} />
                        </td>
                        <td className="max-w-[260px] px-4 py-3">
                          <div className="truncate text-slate-600" title={row.ai_summary_en}>
                            {row.ai_summary_en}
                          </div>
                        </td>
                        <td className="px-4 py-3">
                          <StatusBadge status={row.status} />
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <div className="mt-4 grid gap-3 md:hidden">
              {filteredRows.map((row) => (
                <button
                  key={row.complaint_id}
                  onClick={() => openRow(row)}
                  className="w-full rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm transition active:scale-[0.99]"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono text-[11px] font-bold text-slate-700">
                          {row.complaint_id}
                        </span>
                        {row.possibly_related && (
                          <span className="rounded bg-purple-100 px-1.5 py-0.5 text-[9px] font-bold text-purple-700">
                            review
                          </span>
                        )}
                      </div>
                      <div className="mt-1 text-xs font-bold text-slate-800">
                        {row.category_name}
                      </div>
                      {row.subcategory_name && (
                        <div className="text-[10px] text-slate-400">{row.subcategory_name}</div>
                      )}
                    </div>
                    <PriorityBadge score={row.live_priority} />
                  </div>
                  <p className="mt-2 line-clamp-2 text-xs leading-relaxed text-slate-600">
                    {row.ai_summary_en}
                  </p>
                  <div className="mt-3 grid grid-cols-3 gap-2 text-[10px]">
                    <div className="rounded-lg bg-slate-50 px-2 py-1.5">
                      <div className="text-slate-400">Location</div>
                      <div className="truncate font-semibold text-slate-600">
                        {row.pincode_or_area || "—"}
                      </div>
                    </div>
                    <div className="rounded-lg bg-slate-50 px-2 py-1.5">
                      <div className="text-slate-400">Days</div>
                      <div className="font-semibold text-slate-600">{row.days_waiting}</div>
                    </div>
                    <div className="rounded-lg bg-slate-50 px-2 py-1.5">
                      <div className="text-slate-400">Linked</div>
                      <div className="font-semibold text-slate-600">{row.linked_count}</div>
                    </div>
                  </div>
                  <div className="mt-3 flex items-center justify-between">
                    <StatusBadge status={row.status} />
                    <span className="inline-flex items-center gap-1 text-[10px] font-semibold text-indigo-600">
                      View details
                      <Icon name="arrowRight" className="h-3 w-3" />
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </>
        )}

        <p className="mt-4 text-center text-[10px] text-slate-400">
          {strings.officer.priority_hint.en}
        </p>
      </div>

      {selected && (
        <ComplaintDrawer
          selected={selected}
          detail={detail}
          busyStatus={busyStatus}
          busyLink={busyLink}
          onChangeStatus={changeStatus}
          onReviewLink={reviewLink}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  );
}

function ComplaintDrawer({
  selected,
  detail,
  busyStatus,
  busyLink,
  onChangeStatus,
  onReviewLink,
  onClose,
}) {
  const nextStatuses = detail ? STATUS_NEXT[detail.status] || [] : [];
  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/40 backdrop-blur-sm"
      onClick={onClose}
      role="presentation"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={strings.officer.detail_title.en}
        className="drawer-panel flex h-full w-full max-w-2xl flex-col overflow-hidden bg-white shadow-2xl"
        onClick={(event) => event.stopPropagation()}
      >
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-slate-200 bg-white px-5 py-4">
          <div className="min-w-0">
            <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
              {strings.officer.detail_title.en}
            </div>
            <div className="mt-1 font-mono text-sm font-black text-slate-900">
              {selected.complaint_id}
            </div>
            <div className="mt-0.5 text-xs text-slate-500">
              {selected.category_name || selected.category_id}
              {selected.subcategory_name ? ` · ${selected.subcategory_name}` : ""}
            </div>
          </div>
          <div className="flex items-center gap-2">
            {detail && <StatusBadge status={detail.status} />}
            <button
              onClick={onClose}
              aria-label={strings.officer.close.en}
              className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
            >
              <Icon name="x" className="h-4 w-4" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-5">
          {!detail ? (
            <div className="flex items-center justify-center gap-2 py-16 text-sm text-slate-400">
              <Spinner className="h-5 w-5 text-indigo-600" />
              {strings.common.loading.en}
            </div>
          ) : detail.error ? (
            <div className="rounded-xl bg-rose-50 px-4 py-3 text-sm text-rose-700">
              {strings.officer.error_title.en}
            </div>
          ) : (
            <div className="space-y-5">
              {(detail.possibly_related || detail.link_status === "confirmed") && (
                <div className="rounded-xl border border-purple-200 bg-purple-50 p-3.5">
                  <div className="flex items-center gap-2 text-xs font-bold text-purple-800">
                    <Icon name="link" className="h-3.5 w-3.5" />
                    {detail.link_status === "confirmed"
                      ? strings.officer.confirmed_link.en
                      : strings.officer.review_title.en}
                  </div>
                  <p className="mt-1 text-[11px] leading-relaxed text-purple-700">
                    {strings.officer.review_desc.en}
                  </p>
                  {detail.possibly_related && (
                    <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                      <button
                        disabled={busyLink}
                        onClick={() => onReviewLink("confirm")}
                        className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-40"
                      >
                        {strings.officer.keep_linked.en}
                      </button>
                      <button
                        disabled={busyLink}
                        onClick={() => onReviewLink("reject")}
                        className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 disabled:opacity-40"
                      >
                        {strings.officer.unlink.en}
                      </button>
                    </div>
                  )}
                  {detail.link_status === "confirmed" && (
                    <button
                      disabled={busyLink}
                      onClick={() => onReviewLink("reject")}
                      className="mt-2 text-[10px] font-semibold text-purple-700 underline underline-offset-2 disabled:opacity-40"
                    >
                      {strings.officer.change_link.en}
                    </button>
                  )}
                </div>
              )}

              {detail.link_status === "rejected" && (
                <div className="rounded-xl bg-slate-100 px-3.5 py-2.5 text-xs text-slate-500">
                  {strings.officer.rejected_link.en}
                </div>
              )}

              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <MiniStat label={strings.officer.base_priority.en} value={detail.base_priority.toFixed(1)} />
                <MiniStat
                  label={strings.officer.live_priority.en}
                  value={<PriorityBadge score={detail.live_priority} />}
                />
                <MiniStat label="Days waiting" value={detail.days_waiting} />
                <MiniStat label="Linked" value={detail.linked_complaint_ids?.length || 0} />
              </div>

              <section className="rounded-xl border border-indigo-100 bg-indigo-50/60 p-3.5">
                <div className="text-[10px] font-bold uppercase tracking-widest text-indigo-500">
                  {strings.officer.ai_summary.en}
                </div>
                <p className="mt-1.5 text-sm font-medium leading-relaxed text-slate-800">
                  {detail.english_summary}
                </p>
                <p className="mt-1 text-[10px] text-indigo-400">{strings.officer.ai_summary_note.en}</p>
              </section>

              <section>
                <SectionLabel>{strings.officer.collected_fields.en}</SectionLabel>
                <div className="mt-2 divide-y divide-slate-100 rounded-xl border border-slate-200">
                  {Object.entries(detail.collected_fields || {}).map(([key, value]) => (
                    <div key={key} className="flex items-start justify-between gap-4 px-3 py-2.5">
                      <span className="text-[11px] font-medium text-slate-500">
                        {detail.field_labels?.[key] || humanizeField(key)}
                      </span>
                      <span className="max-w-[60%] text-right text-xs font-semibold text-slate-800">
                        {value}
                      </span>
                    </div>
                  ))}
                  {Object.keys(detail.collected_fields || {}).length === 0 && (
                    <div className="px-3 py-3 text-xs text-slate-400">No fields collected.</div>
                  )}
                </div>
              </section>

              <section>
                <SectionLabel>{strings.officer.transcript.en}</SectionLabel>
                <div className="mt-2 space-y-2">
                  {(detail.transcript || []).map((message, index) => (
                    <div
                      key={index}
                      className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}
                    >
                      <div
                        className={`max-w-[85%] rounded-2xl px-3 py-2 text-xs leading-relaxed ${
                          message.role === "user"
                            ? "rounded-br-sm bg-indigo-50 text-slate-800"
                            : "rounded-bl-sm bg-slate-100 text-slate-600"
                        }`}
                      >
                        <span className="mr-1 font-semibold text-slate-400">
                          {message.role === "user" ? "Citizen" : "AI"}
                        </span>
                        {message.content}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {(detail.linked_complaint_ids || []).length > 0 && (
                <section>
                  <SectionLabel>{strings.officer.linked_complaints.en}</SectionLabel>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {detail.linked_complaint_ids.map((id) => (
                      <span
                        key={id}
                        className="rounded-full bg-slate-100 px-2.5 py-1 font-mono text-[10px] text-slate-600"
                      >
                        {id}
                      </span>
                    ))}
                  </div>
                </section>
              )}

              <section className="border-t border-slate-100 pt-4">
                <SectionLabel>{strings.officer.update_status.en}</SectionLabel>
                <div className="mt-2 flex flex-wrap gap-2">
                  {nextStatuses.length === 0 ? (
                    <span className="text-xs text-slate-400">
                      {strings.officer.already_resolved.en}
                    </span>
                  ) : (
                    nextStatuses.map((next) => (
                      <button
                        key={next.key}
                        disabled={busyStatus}
                        onClick={() => onChangeStatus(next.key)}
                        className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-40"
                      >
                        {next.label}
                      </button>
                    ))
                  )}
                </div>
                <p className="mt-3 text-[10px] text-slate-400">
                  Filed {formatDateTime(detail.created_at)} · Updated{" "}
                  {formatDateTime(detail.updated_at)}
                </p>
              </section>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function MiniStat({ label, value }) {
  return (
    <div className="rounded-xl bg-slate-50 px-2.5 py-2">
      <div className="text-[9px] font-bold uppercase tracking-wide text-slate-400">{label}</div>
      <div className="mt-0.5 text-sm font-bold text-slate-800">{value}</div>
    </div>
  );
}

function SectionLabel({ children }) {
  return (
    <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
      {children}
    </div>
  );
}
