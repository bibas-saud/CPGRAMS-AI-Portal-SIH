import { useEffect, useState } from "react";
import { getComplaintStatus } from "../api/client";
import { EmptyState, Icon, Spinner, StatusBadge } from "../components/ui";
import strings from "../i18n/strings.json";

function formatDate(value) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(date);
}

export default function Track({ initialId, onNewComplaint, onOfficer }) {
  const [complaintId, setComplaintId] = useState(initialId || "");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (initialId) {
      lookup(initialId);
    }
    // Track remounts with a new initialId when opened from a filed complaint.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function lookup(rawId = complaintId) {
    const id = rawId.trim().toUpperCase();
    if (!id) {
      setError(strings.track.invalid.en);
      return;
    }
    setLoading(true);
    setError("");
    setData(null);
    try {
      const result = await getComplaintStatus(id);
      setData(result);
    } catch (err) {
      if (err?.response?.status === 404) {
        setError(strings.track.not_found.en);
      } else {
        setError(strings.track.service_error.en);
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="h-full overflow-y-auto bg-slate-50">
      <div className="mx-auto max-w-3xl px-4 pb-24 pt-8 sm:px-6 sm:pt-10">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <div className="flex items-center gap-2 text-[11px] font-bold uppercase tracking-widest text-indigo-600">
              <Icon name="search" className="h-3.5 w-3.5" />
              Citizen status
            </div>
            <h1 className="mt-2 text-2xl font-black tracking-tight text-slate-900 sm:text-3xl">
              {strings.track.title.en}
            </h1>
            <p className="mt-2 max-w-xl text-sm text-slate-500">
              {strings.track.subtitle.en}
            </p>
          </div>
          <button
            onClick={onOfficer}
            className="inline-flex w-fit items-center gap-1.5 rounded-full border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-100"
          >
            <Icon name="grid" className="h-3.5 w-3.5" />
            {strings.common.open_dashboard.en}
          </button>
        </div>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            lookup();
          }}
          className="mt-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5"
        >
          <label
            htmlFor="complaint-id"
            className="text-[11px] font-bold uppercase tracking-wide text-slate-500"
          >
            Complaint ID
          </label>
          <div className="mt-2 flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Icon
                name="file"
                className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
              />
              <input
                id="complaint-id"
                value={complaintId}
                onChange={(event) => setComplaintId(event.target.value.toUpperCase())}
                placeholder={strings.track.placeholder.en}
                className="w-full rounded-xl border border-slate-300 bg-white py-3 pl-10 pr-4 font-mono text-sm uppercase outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
                autoComplete="off"
                spellCheck={false}
              />
            </div>
            <button
              type="submit"
              disabled={loading}
              className="inline-flex items-center justify-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-50"
            >
              {loading ? <Spinner className="h-4 w-4" /> : <Icon name="search" className="h-4 w-4" />}
              {strings.track.button.en}
            </button>
          </div>
          {error && (
            <div className="mt-3 flex items-start gap-2 rounded-xl bg-rose-50 px-3 py-2.5 text-xs text-rose-700 ring-1 ring-rose-200">
              <Icon name="alert" className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {error}
            </div>
          )}
        </form>

        {loading && !data && (
          <div className="mt-6 flex items-center justify-center gap-3 rounded-2xl border border-slate-200 bg-white px-6 py-12 text-sm text-slate-500">
            <Spinner className="h-5 w-5 text-indigo-600" />
            {strings.common.loading.en}
          </div>
        )}

        {data && <ComplaintCard data={data} onNewComplaint={onNewComplaint} />}

        {!data && !loading && !error && (
          <div className="mt-6">
            <EmptyState
              icon="file"
              title={strings.track.no_id_title.en}
              description={strings.track.no_id_desc.en}
              action={
                <button
                  onClick={onNewComplaint}
                  className="rounded-xl bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-700"
                >
                  {strings.track.file_new.en}
                </button>
              }
            />
          </div>
        )}

      </div>
    </div>
  );
}

function ComplaintCard({ data, onNewComplaint }) {
  return (
    <div className="mt-6 animate-fade-up overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-col gap-3 border-b border-slate-100 px-5 py-5 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
            Complaint
          </div>
          <div className="mt-1 font-mono text-lg font-black tracking-wide text-slate-900">
            {data.complaint_id}
          </div>
          <div className="mt-1 text-xs text-slate-500">
            {data.category_name}
            {data.subcategory_name ? ` · ${data.subcategory_name}` : ""}
          </div>
        </div>
        <StatusBadge status={data.status} label={data.status_label} className="w-fit" />
      </div>

      <div className="grid gap-3 px-5 py-5 sm:grid-cols-2">
        <Info label={strings.chat.department.en} value={data.department} />
        <Info
          label={strings.chat.expected_resolution.en}
          value={`${data.sla_days} days`}
        />
        <Info label={strings.track.filed_on.en} value={formatDate(data.created_at)} />
        <Info label={strings.track.expected_by.en} value={formatDate(data.expected_resolution_date)} />
        <Info label={strings.track.days_waiting.en} value={`${data.days_waiting} days`} />
        <Info
          label="Status"
          value={
            <StatusBadge status={data.status} label={data.status_label} />
          }
        />
      </div>

      {data.is_overdue ? (
        <div className="mx-5 mb-5 flex items-center gap-2 rounded-xl bg-amber-50 px-3 py-2.5 text-xs font-semibold text-amber-800 ring-1 ring-amber-200">
          <Icon name="alert" className="h-4 w-4" />
          {strings.track.overdue.en}
        </div>
      ) : (
        <div className="mx-5 mb-5 flex items-center gap-2 rounded-xl bg-emerald-50 px-3 py-2.5 text-xs font-semibold text-emerald-800 ring-1 ring-emerald-200">
          <Icon name="clock" className="h-4 w-4" />
          {strings.track.on_time.en}
        </div>
      )}

      <div className="border-t border-slate-100 px-5 py-5">
        <div className="text-[10px] font-bold uppercase tracking-widest text-slate-400">
          {strings.track.timeline.en}
        </div>
        <ol className="mt-3 grid gap-3 sm:grid-cols-3">
          {(data.timeline || []).map((step, index) => (
            <li
              key={step.key}
              className={`relative rounded-xl border px-3 py-3 ${
                step.current
                  ? "border-indigo-200 bg-indigo-50"
                  : step.complete
                    ? "border-emerald-100 bg-emerald-50/60"
                    : "border-slate-200 bg-slate-50"
              }`}
            >
              <div className="flex items-center gap-2">
                <span
                  className={`flex h-6 w-6 items-center justify-center rounded-full text-[10px] font-bold ${
                    step.complete
                      ? "bg-emerald-600 text-white"
                      : "bg-slate-200 text-slate-500"
                  }`}
                >
                  {step.complete ? <Icon name="check" className="h-3.5 w-3.5" /> : index + 1}
                </span>
                <span className="text-xs font-bold text-slate-700">{step.label}</span>
              </div>
              {step.current && (
                <div className="mt-1.5 text-[10px] font-semibold uppercase tracking-wide text-indigo-600">
                  Current stage
                </div>
              )}
            </li>
          ))}
        </ol>
      </div>

      <div className="flex flex-col gap-2 border-t border-slate-100 px-5 py-4 sm:flex-row">
        <button
          onClick={onNewComplaint}
          className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700"
        >
          <Icon name="chat" className="h-4 w-4" />
          {strings.track.file_new.en}
        </button>
      </div>
    </div>
  );
}

function Info({ label, value }) {
  return (
    <div className="rounded-xl bg-slate-50 px-3 py-2.5">
      <div className="text-[10px] font-bold uppercase tracking-wide text-slate-400">{label}</div>
      <div className="mt-1 text-xs font-semibold text-slate-800">{value}</div>
    </div>
  );
}
