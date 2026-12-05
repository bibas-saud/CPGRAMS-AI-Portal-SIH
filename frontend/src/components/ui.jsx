const ICON_PATHS = {
  chat: (
    <path d="M21 11.5a8.38 8.38 0 0 1-8.5 8.5 8.5 8.5 0 0 1-3.8-.9L3 21l1.9-5.7A8.5 8.5 0 1 1 21 11.5Z" />
  ),
  mic: (
    <>
      <rect x="9" y="2" width="6" height="12" rx="3" />
      <path d="M5 10a7 7 0 0 0 14 0M12 17v5M8 22h8" />
    </>
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="7" />
      <path d="m20 20-4-4" />
    </>
  ),
  grid: (
    <>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </>
  ),
  sparkles: (
    <>
      <path d="m12 3 1.6 4.4L18 9l-4.4 1.6L12 15l-1.6-4.4L6 9l4.4-1.6L12 3Z" />
      <path d="m19 15 .8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8L19 15Z" />
      <path d="m5 14 .7 1.8L7.5 16l-1.8.7L5 18.5l-.7-1.8L2.5 16l1.8-.7L5 14Z" />
    </>
  ),
  shield: (
    <>
      <path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3Z" />
      <path d="m9 12 2 2 4-4" />
    </>
  ),
  globe: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M3 12h18M12 3a15 15 0 0 1 0 18 15 15 0 0 1 0-18Z" />
    </>
  ),
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  link: (
    <>
      <path d="M10 13a5 5 0 0 0 7.5.5l2-2a5 5 0 0 0-7-7l-1.1 1.1" />
      <path d="M14 11a5 5 0 0 0-7.5-.5l-2 2a5 5 0 0 0 7 7l1.1-1.1" />
    </>
  ),
  arrowRight: <path d="M5 12h14m-6-6 6 6-6 6" />,
  check: <path d="m5 12 5 5L20 7" />,
  copy: (
    <>
      <rect x="9" y="9" width="12" height="12" rx="2" />
      <path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1" />
    </>
  ),
  external: <path d="M14 3h7v7M10 14 21 3M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5" />,
  x: <path d="M6 6l12 12M18 6 6 18" />,
  refresh: (
    <>
      <path d="M20 11a8 8 0 0 0-14-4L4 9" />
      <path d="M4 4v5h5M4 13a8 8 0 0 0 14 4l2-2" />
      <path d="M20 20v-5h-5" />
    </>
  ),
  send: <path d="m22 2-7 20-4-9-9-4 20-7Z" />,
  chevronDown: <path d="m6 9 6 6 6-6" />,
  alert: (
    <>
      <path d="M12 9v4M12 17h.01" />
      <path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z" />
    </>
  ),
  file: (
    <>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z" />
      <path d="M14 2v6h6M9 15h6M9 11h2" />
    </>
  ),
  users: (
    <>
      <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M22 21v-2a4 4 0 0 0-3-3.9M16 3.1a4 4 0 0 1 0 7.8" />
    </>
  ),
  trend: (
    <>
      <path d="m3 17 6-6 4 4 8-8" />
      <path d="M15 7h6v6" />
    </>
  ),
  download: (
    <>
      <path d="M12 3v12" />
      <path d="m7 10 5 5 5-5" />
      <path d="M5 21h14" />
    </>
  ),
};

export function Icon({ name, className = "h-5 w-5" }) {
  const paths = ICON_PATHS[name] || ICON_PATHS.sparkles;
  return (
    <svg
      aria-hidden="true"
      className={className}
      fill="none"
      viewBox="0 0 24 24"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths}
    </svg>
  );
}

export function LogoMark({ className = "h-10 w-10" }) {
  return (
    <div
      className={`relative flex shrink-0 items-center justify-center overflow-hidden rounded-xl bg-gradient-to-br from-indigo-600 via-indigo-600 to-violet-600 text-white shadow-lg shadow-indigo-600/20 ${className}`}
    >
      <span className="text-[13px] font-black tracking-tight">CG</span>
      <span className="absolute inset-x-0 bottom-0 flex h-1">
        <span className="flex-1 bg-orange-400" />
        <span className="flex-1 bg-white/90" />
        <span className="flex-1 bg-emerald-400" />
      </span>
    </div>
  );
}

export function Spinner({ className = "h-5 w-5" }) {
  return (
    <svg
      aria-hidden="true"
      className={`animate-spin ${className}`}
      viewBox="0 0 24 24"
      fill="none"
    >
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity="0.2" strokeWidth="3" />
      <path
        d="M21 12a9 9 0 0 0-9-9"
        stroke="currentColor"
        strokeWidth="3"
        strokeLinecap="round"
      />
    </svg>
  );
}

const STATUS_STYLES = {
  filed: "bg-blue-50 text-blue-700 ring-blue-200",
  in_progress: "bg-amber-50 text-amber-700 ring-amber-200",
  resolved: "bg-emerald-50 text-emerald-700 ring-emerald-200",
};

const STATUS_LABELS = {
  filed: "Filed",
  in_progress: "In progress",
  resolved: "Resolved",
};

export function StatusBadge({ status, label, className = "" }) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 ${STATUS_STYLES[status] || "bg-slate-100 text-slate-600 ring-slate-200"} ${className}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {label || STATUS_LABELS[status] || status}
    </span>
  );
}

export function PriorityBadge({ score, className = "" }) {
  const value = Number(score) || 0;
  const style =
    value >= 20
      ? "bg-red-600 text-white shadow-sm shadow-red-600/20"
      : value >= 12
        ? "bg-orange-500 text-white shadow-sm shadow-orange-500/20"
        : value >= 8
          ? "bg-amber-400 text-amber-950"
          : "bg-slate-200 text-slate-700";
  return (
    <span
      className={`inline-flex min-w-11 items-center justify-center rounded-full px-2.5 py-1 text-xs font-bold tabular-nums ${style} ${className}`}
    >
      {value.toFixed(1)}
    </span>
  );
}

export function ProgressSteps({ steps, current, dark = false, className = "" }) {
  return (
    <div className={`flex items-center gap-3 ${className}`}>
      <div className="flex flex-1 gap-1.5">
        {steps.map((step, index) => (
          <div
            key={step}
            className={`h-1.5 flex-1 rounded-full transition-colors duration-500 ${
              index <= current
                ? dark
                  ? "bg-emerald-400"
                  : "bg-indigo-600"
                : dark
                  ? "bg-white/15"
                  : "bg-slate-200"
            }`}
          />
        ))}
      </div>
      <span
        className={`shrink-0 text-[11px] font-semibold ${dark ? "text-slate-300" : "text-slate-600"}`}
      >
        {steps[current]}
      </span>
    </div>
  );
}

export function EmptyState({ icon = "file", title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 rounded-2xl border border-dashed border-slate-300 bg-white/70 px-6 py-12 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
        <Icon name={icon} className="h-6 w-6" />
      </span>
      <div>
        <div className="text-sm font-semibold text-slate-800">{title}</div>
        {description && <div className="mt-1 max-w-sm text-xs text-slate-500">{description}</div>}
      </div>
      {action}
    </div>
  );
}
