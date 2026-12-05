import { useEffect, useRef, useState } from "react";
import { createSession, lockCategory, sendMessage } from "../api/client";
import { Icon, ProgressSteps, Spinner } from "../components/ui";
import strings from "../i18n/strings.json";

const STAGE_INDEX = {
  LANGUAGE_SELECT: 0,
  AWAITING_FIRST_MESSAGE: 0,
  IDENTIFYING_CATEGORY: 0,
  GATHERING_FIELDS: 1,
  CONFIRMING: 2,
  DONE: 3,
};

function stageSteps(lang) {
  return [
    strings.stage.describe[lang],
    strings.stage.details[lang],
    strings.stage.confirm[lang],
    strings.stage.filed[lang],
  ];
}

export default function Chat({ onTrack, onNavigate }) {
  const [lang, setLang] = useState(null);
  const [session, setSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [chips, setChips] = useState(null);
  const [stage, setStage] = useState("AWAITING_FIRST_MESSAGE");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [initializing, setInitializing] = useState(false);
  const [initError, setInitError] = useState(false);
  const [filed, setFiled] = useState(null);
  const [copied, setCopied] = useState(false);
  const bottomRef = useRef(null);
  const inputRef = useRef(null);
  const requestRef = useRef(false);
  const sessionRequestRef = useRef(0);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, chips, busy]);

  async function startSession(language) {
    const requestId = ++sessionRequestRef.current;
    setLang(language);
    setInitializing(true);
    setInitError(false);
    setMessages([]);
    setChips(null);
    setFiled(null);
    setStage("AWAITING_FIRST_MESSAGE");
    try {
      const data = await createSession(language);
      if (requestId !== sessionRequestRef.current) return;
      setSession(data);
      setMessages([{ role: "assistant", text: strings.greeting[language] }]);
      setStage(data.stage);
      setTimeout(() => inputRef.current?.focus(), 50);
    } catch {
      if (requestId !== sessionRequestRef.current) return;
      setInitError(true);
      setSession(null);
    } finally {
      if (requestId === sessionRequestRef.current) setInitializing(false);
    }
  }

  function reset() {
    sessionRequestRef.current += 1;
    setLang(null);
    setSession(null);
    setMessages([]);
    setChips(null);
    setStage("AWAITING_FIRST_MESSAGE");
    setInput("");
    setBusy(false);
    setInitializing(false);
    setInitError(false);
    setFiled(null);
    setCopied(false);
  }

  function appendAssistant(data) {
    if (data.filed_complaint) {
      setFiled(data.filed_complaint);
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          kind: "success",
          filed: data.filed_complaint,
          text: data.reply,
        },
      ]);
    } else if (data.confirmation) {
      setMessages((current) => [
        ...current.filter((item) => item.kind !== "confirmation"),
        {
          role: "assistant",
          kind: "confirmation",
          confirmation: data.confirmation,
          text: data.reply,
        },
      ]);
    } else {
      setMessages((current) => [
        ...current,
        { role: "assistant", text: data.reply },
      ]);
    }
    setChips(data.category_chips || null);
    setStage(data.stage);
  }

  function handleRequestError(error) {
    if (error?.response?.status === 404) {
      setSession(null);
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          kind: "expired",
          text: strings.chat.session_expired[lang],
        },
      ]);
    } else {
      setMessages((current) => [
        ...current,
        {
          role: "assistant",
          kind: "error",
          text: strings.network_error[lang],
        },
      ]);
    }
  }

  async function submit(text) {
    const clean = text.trim();
    if (!clean || busy || !session || stage === "DONE" || requestRef.current) return;
    requestRef.current = true;
    setMessages((current) => [...current, { role: "user", text: clean }]);
    setInput("");
    setChips(null);
    setBusy(true);
    try {
      const data = await sendMessage(session.session_id, clean);
      appendAssistant(data);
    } catch (error) {
      handleRequestError(error);
    } finally {
      requestRef.current = false;
      setBusy(false);
    }
  }

  async function pickChip(categoryId) {
    if (busy || !session || requestRef.current) return;
    requestRef.current = true;
    setChips(null);
    setBusy(true);
    try {
      const data = await lockCategory(session.session_id, categoryId);
      appendAssistant(data);
    } catch (error) {
      handleRequestError(error);
    } finally {
      requestRef.current = false;
      setBusy(false);
    }
  }

  async function copyId() {
    if (!filed?.complaint_id) return;
    try {
      await navigator.clipboard.writeText(filed.complaint_id);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  }

  if (!lang) {
    return (
      <Landing onSelect={startSession} onNavigate={onNavigate} />
    );
  }

  if (initializing) {
    return (
      <div className="flex h-full items-center justify-center px-4">
        <div className="w-full max-w-md rounded-3xl border border-slate-200 bg-white p-8 text-center shadow-xl shadow-slate-200/50">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-50 text-indigo-600">
            <Spinner className="h-7 w-7" />
          </div>
          <h2 className="mt-5 text-lg font-bold text-slate-900">
            {strings.chat.connect[lang]}
          </h2>
          <p className="mt-2 text-sm text-slate-500">
            {strings.common.cold_start_note[lang]}
          </p>
          <button
            onClick={reset}
            className="mt-6 rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-600 hover:bg-slate-50"
          >
            {strings.common.cancel[lang]}
          </button>
        </div>
      </div>
    );
  }

  if (initError) {
    return (
      <div className="flex h-full items-center justify-center px-4">
        <div className="w-full max-w-md rounded-3xl border border-rose-200 bg-white p-8 text-center shadow-xl shadow-rose-100/60">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-rose-50 text-rose-600">
            <Icon name="alert" className="h-7 w-7" />
          </div>
          <h2 className="mt-5 text-lg font-bold text-slate-900">
            {strings.chat.session_error[lang]}
          </h2>
          <p className="mt-2 text-sm text-slate-500">
            {strings.common.cold_start_note[lang]}
          </p>
          <div className="mt-6 flex justify-center gap-2">
            <button
              onClick={() => startSession(lang)}
              className="inline-flex items-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700"
            >
              <Icon name="refresh" className="h-4 w-4" />
              {strings.common.retry[lang]}
            </button>
            <button
              onClick={reset}
              className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 hover:bg-slate-50"
            >
              {strings.common.back[lang]}
            </button>
          </div>
        </div>
      </div>
    );
  }

  const currentStep = STAGE_INDEX[stage] ?? 0;
  const done = stage === "DONE";
  const expired = !session && !done;

  return (
    <div className="flex h-full flex-col bg-slate-50">
      <div className="shrink-0 border-b border-slate-200 bg-white/90 px-4 py-3 backdrop-blur sm:px-6">
        <div className="mx-auto flex max-w-5xl items-center gap-3">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2">
              <h1 className="truncate text-sm font-bold text-slate-900">
                {strings.chat.title[lang]}
              </h1>
              <span className="hidden rounded-full bg-slate-100 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-slate-500 sm:inline">
                {lang === "en" ? "English" : "हिंदी"}
              </span>
            </div>
            <div className="mt-1 flex items-center gap-1.5 text-[11px] text-slate-500">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-500" />
              {expired
                ? strings.chat.session_expired_short[lang]
                : done
                  ? strings.stage.filed[lang]
                  : stage === "CONFIRMING"
                    ? strings.chat.awaiting_confirm[lang]
                    : busy
                      ? strings.chat.thinking[lang]
                      : strings.chat.listening[lang]}
            </div>
          </div>
          <button
            onClick={reset}
            disabled={busy}
            className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold text-slate-600 transition hover:bg-slate-50 disabled:opacity-40"
          >
            {strings.common.new_complaint[lang]}
          </button>
        </div>
        <div className="mx-auto mt-3 max-w-5xl">
          <ProgressSteps steps={stageSteps(lang)} current={currentStep} />
        </div>
      </div>

      <div
        aria-live="polite"
        className="flex-1 overflow-y-auto px-4 py-5 sm:px-6"
      >
        <div className="mx-auto flex max-w-3xl flex-col gap-4">
          {messages.map((message, index) => (
            <ChatMessage
              key={`${index}-${message.role}`}
              message={message}
              lang={lang}
              interactive={stage === "CONFIRMING" && !busy && !filed}
              onFile={() => submit(strings.file_it[lang])}
              onCorrect={() => submit(strings.dont_file[lang])}
              onTrack={() => onTrack(filed?.complaint_id || "")}
              onNew={reset}
              copied={copied}
              onCopy={copyId}
              busy={busy}
            />
          ))}

          {chips && !busy && (
            <div className="animate-fade-up rounded-2xl border border-indigo-100 bg-indigo-50/60 p-3 sm:p-4">
              <p className="mb-2.5 text-xs font-semibold text-indigo-900">
                {strings.chat.chips_hint[lang]}
              </p>
              <div className="grid gap-2 sm:grid-cols-2">
                {chips.map((category) => (
                  <button
                    key={category.id}
                    onClick={() => pickChip(category.id)}
                    className="flex items-center justify-between rounded-xl border border-white bg-white px-3 py-2.5 text-left text-xs font-semibold text-slate-700 shadow-sm transition hover:border-indigo-300 hover:text-indigo-700"
                  >
                    <span>{lang === "hi" ? category.name_hi : category.name_en}</span>
                    <Icon name="arrowRight" className="h-3.5 w-3.5 text-indigo-400" />
                  </button>
                ))}
              </div>
            </div>
          )}

          {busy && (
            <div className="flex items-end gap-2.5">
              <AssistantAvatar />
              <div className="rounded-2xl rounded-bl-sm border border-slate-200 bg-white px-4 py-3 shadow-sm">
                <span className="flex items-center gap-1">
                  {[0, 1, 2].map((dot) => (
                    <span
                      key={dot}
                      className="typing-dot h-1.5 w-1.5 rounded-full bg-indigo-400"
                      style={{ animationDelay: `${dot * 140}ms` }}
                    />
                  ))}
                </span>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      {!done && session && (
        <div className="shrink-0 border-t border-slate-200 bg-white/95 px-4 py-3 backdrop-blur sm:px-6">
          <div className="mx-auto max-w-3xl">
            <form
              onSubmit={(event) => {
                event.preventDefault();
                submit(input);
              }}
              className="flex items-end gap-2"
            >
              <div className="relative flex-1">
                <input
                  ref={inputRef}
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  placeholder={strings.input_placeholder[lang]}
                  className="w-full rounded-xl border border-slate-300 bg-white px-4 py-3 pr-12 text-sm outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
                  disabled={busy || !session}
                  maxLength={2000}
                />
                <span className="pointer-events-none absolute bottom-1.5 right-3 hidden text-[9px] text-slate-400 sm:block">
                  {strings.chat.input_hint[lang]}
                </span>
              </div>
              <button
                type="submit"
                disabled={busy || !session || !input.trim()}
                className="inline-flex h-11 items-center gap-2 rounded-xl bg-indigo-600 px-4 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <Icon name="send" className="h-4 w-4" />
                <span className="hidden sm:inline">{strings.send[lang]}</span>
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

function AssistantAvatar() {
  return (
    <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-600 to-violet-600 text-[10px] font-black text-white shadow-sm">
      AI
    </div>
  );
}

function ChatMessage({
  message,
  lang,
  interactive,
  onFile,
  onCorrect,
  onTrack,
  onNew,
  copied,
  onCopy,
  busy,
}) {
  if (message.kind === "confirmation") {
    return (
      <ConfirmationCard
        confirmation={message.confirmation}
        lang={lang}
        interactive={interactive}
        onFile={onFile}
        onCorrect={onCorrect}
        busy={busy}
      />
    );
  }

  if (message.kind === "success") {
    return (
      <SuccessCard
        filed={message.filed}
        lang={lang}
        onTrack={onTrack}
        onNew={onNew}
        copied={copied}
        onCopy={onCopy}
      />
    );
  }

  if (message.kind === "expired") {
    return (
      <div className="ml-0 max-w-xl animate-fade-up rounded-2xl border border-amber-200 bg-amber-50 p-4 sm:ml-10">
        <div className="flex items-start gap-3">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-amber-100 text-amber-700">
            <Icon name="alert" className="h-4 w-4" />
          </span>
          <div>
            <p className="text-sm font-medium text-amber-900">{message.text}</p>
            <button
              onClick={onNew}
              className="mt-3 rounded-lg bg-amber-600 px-3 py-2 text-xs font-semibold text-white transition hover:bg-amber-700"
            >
              {strings.common.new_complaint[lang]}
            </button>
          </div>
        </div>
      </div>
    );
  }

  const isUser = message.role === "user";
  const isError = message.kind === "error";

  return (
    <div className={`flex items-end gap-2.5 ${isUser ? "justify-end" : "justify-start"}`}>
      {!isUser && <AssistantAvatar />}
      <div
        className={`max-w-[82%] whitespace-pre-wrap rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-sm ${
          isUser
            ? "rounded-br-sm bg-indigo-600 text-white"
            : isError
              ? "rounded-bl-sm border border-rose-200 bg-rose-50 text-rose-800"
              : "rounded-bl-sm border border-slate-200 bg-white text-slate-800"
        }`}
      >
        {message.text}
      </div>
    </div>
  );
}

function ConfirmationCard({ confirmation, lang, interactive, onFile, onCorrect, busy }) {
  return (
    <div className="ml-0 max-w-xl animate-fade-up rounded-2xl border border-indigo-100 bg-white p-4 shadow-md shadow-indigo-100/50 sm:ml-10 sm:p-5">
      <div className="flex items-center gap-2">
        <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
          <Icon name="sparkles" className="h-4 w-4" />
        </span>
        <div>
          <div className="text-sm font-bold text-slate-900">
            {strings.chat.review_title[lang]}
          </div>
          <div className="text-[11px] text-slate-500">
            {strings.chat.review_hint[lang]}
          </div>
        </div>
      </div>

      <div className="mt-4 rounded-xl bg-slate-50 p-3">
        <div className="text-[10px] font-bold uppercase tracking-wide text-slate-400">
          {strings.chat.category[lang]}
        </div>
        <div className="mt-1 text-sm font-semibold text-slate-900">
          {confirmation.category_name}
          {confirmation.subcategory_name ? (
            <span className="font-normal text-slate-500"> · {confirmation.subcategory_name}</span>
          ) : null}
        </div>
      </div>

      <dl className="mt-3 divide-y divide-slate-100">
        {(confirmation.fields || []).map((field) => (
          <div key={field.key} className="flex items-start justify-between gap-4 py-2">
            <dt className="text-xs font-medium text-slate-500">{field.label}</dt>
            <dd className="max-w-[60%] text-right text-xs font-semibold text-slate-800">
              {field.value}
            </dd>
          </div>
        ))}
      </dl>

      {interactive && (
        <div className="mt-4 flex flex-col gap-2 sm:flex-row">
          <button
            onClick={onFile}
            disabled={busy}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-700 disabled:opacity-40"
          >
            <Icon name="check" className="h-4 w-4" />
            {strings.file_it[lang]}
          </button>
          <button
            onClick={onCorrect}
            disabled={busy}
            className="inline-flex items-center justify-center rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50 disabled:opacity-40"
          >
            {strings.dont_file[lang]}
          </button>
        </div>
      )}
    </div>
  );
}

function SuccessCard({ filed, lang, onTrack, onNew, copied, onCopy }) {
  return (
    <div className="ml-0 max-w-xl animate-fade-up overflow-hidden rounded-2xl border border-emerald-200 bg-white shadow-lg shadow-emerald-100/60 sm:ml-10">
      <div className="bg-gradient-to-br from-emerald-600 to-teal-600 px-5 py-5 text-white">
        <div className="flex items-center gap-3">
          <span className="flex h-10 w-10 items-center justify-center rounded-full bg-white/20">
            <Icon name="check" className="h-5 w-5" />
          </span>
          <div>
            <div className="text-sm font-bold">{strings.chat.success_title[lang]}</div>
            <div className="text-[11px] text-emerald-100">{strings.chat.success_hint[lang]}</div>
          </div>
        </div>
        <div className="mt-4 flex items-center gap-2">
          <code className="rounded-lg bg-white/15 px-3 py-2 font-mono text-base font-bold tracking-wide">
            {filed.complaint_id}
          </code>
          <button
            onClick={onCopy}
            className="inline-flex items-center gap-1.5 rounded-lg bg-white/15 px-2.5 py-2 text-[11px] font-semibold hover:bg-white/25"
          >
            <Icon name="copy" className="h-3.5 w-3.5" />
            {copied ? strings.common.copied[lang] : strings.common.copy[lang]}
          </button>
        </div>
      </div>
      <div className="space-y-3 p-5">
        <div className="flex items-start justify-between gap-4">
          <span className="text-xs text-slate-500">{strings.chat.department[lang]}</span>
          <span className="text-right text-xs font-semibold text-slate-800">
            {filed.department}
          </span>
        </div>
        <div className="flex items-start justify-between gap-4">
          <span className="text-xs text-slate-500">
            {strings.chat.expected_resolution[lang]}
          </span>
          <span className="text-right text-xs font-semibold text-slate-800">
            {filed.sla_days} {strings.chat.days[lang]}
          </span>
        </div>
        <div className="flex flex-col gap-2 pt-1 sm:flex-row">
          <button
            onClick={onTrack}
            className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-700"
          >
            <Icon name="search" className="h-4 w-4" />
            {strings.chat.track_this[lang]}
          </button>
          <button
            onClick={onNew}
            className="rounded-xl border border-slate-300 px-4 py-2.5 text-sm font-semibold text-slate-600 transition hover:bg-slate-50"
          >
            {strings.chat.another[lang]}
          </button>
        </div>
      </div>
    </div>
  );
}

function Landing({ onSelect, onNavigate }) {
  const steps = [
    { icon: "chat", title: strings.landing.step1_title, desc: strings.landing.step1_desc },
    { icon: "sparkles", title: strings.landing.step2_title, desc: strings.landing.step2_desc },
    { icon: "shield", title: strings.landing.step3_title, desc: strings.landing.step3_desc },
    { icon: "search", title: strings.landing.step4_title, desc: strings.landing.step4_desc },
  ];
  const features = [
    { icon: "globe", title: strings.landing.feature_bilingual_title, desc: strings.landing.feature_bilingual_desc },
    { icon: "mic", title: strings.landing.feature_voice_title, desc: strings.landing.feature_voice_desc },
    { icon: "file", title: strings.landing.feature_routing_title, desc: strings.landing.feature_routing_desc },
    { icon: "trend", title: strings.landing.feature_priority_title, desc: strings.landing.feature_priority_desc },
  ];
  const stats = [
    { value: "10", label: strings.landing.stat_categories.en },
    { value: "47", label: strings.landing.stat_subcategories.en },
    { value: "2", label: strings.landing.stat_languages.en },
    { value: "5", label: strings.landing.stat_sla.en },
  ];

  return (
    <div className="h-full overflow-y-auto pb-16">
      <section className="relative overflow-hidden bg-gradient-to-br from-slate-950 via-indigo-950 to-slate-900 text-white">
        <div className="pointer-events-none absolute -right-24 -top-24 h-80 w-80 rounded-full bg-indigo-500/30 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-32 left-1/3 h-80 w-80 rounded-full bg-violet-500/20 blur-3xl" />
        <div className="relative mx-auto max-w-6xl px-4 py-12 sm:px-6 sm:py-16 lg:py-20">
          <div className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 text-[11px] font-semibold text-indigo-100 backdrop-blur">
            <span className="flex h-3 w-4 overflow-hidden rounded-[2px]">
              <span className="flex-1 bg-orange-400" />
              <span className="flex-1 bg-white" />
              <span className="flex-1 bg-emerald-400" />
            </span>
            {strings.landing.badge.en}
          </div>

          <h1 className="mt-6 max-w-3xl text-4xl font-black leading-[1.05] tracking-tight sm:text-5xl lg:text-6xl">
            {strings.landing.title.en}
          </h1>
          <p className="mt-5 max-w-2xl text-base leading-relaxed text-slate-300 sm:text-lg">
            {strings.landing.subtitle.en}
          </p>

          <div className="mt-8 grid gap-3 sm:grid-cols-2 lg:max-w-2xl">
            <button
              onClick={() => onSelect("en")}
              className="group flex items-center gap-4 rounded-2xl border border-white/15 bg-white/10 p-4 text-left backdrop-blur transition hover:border-white/30 hover:bg-white/15"
            >
              <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-white text-sm font-black text-indigo-700">
                EN
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-bold text-white">
                  {strings.landing.english_title.en}
                </span>
                <span className="mt-0.5 block text-xs text-slate-300">
                  {strings.landing.english_desc.en}
                </span>
              </span>
              <Icon name="arrowRight" className="h-5 w-5 shrink-0 text-indigo-300 transition group-hover:translate-x-0.5 group-hover:text-white" />
            </button>

            <button
              onClick={() => onSelect("hi")}
              className="group flex items-center gap-4 rounded-2xl border border-white/15 bg-white/10 p-4 text-left backdrop-blur transition hover:border-white/30 hover:bg-white/15"
            >
              <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-orange-500 text-lg font-black text-white">
                हि
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-bold text-white">
                  {strings.landing.hindi_title.en}
                </span>
                <span className="mt-0.5 block text-xs text-slate-300">
                  {strings.landing.hindi_desc.en}
                </span>
              </span>
              <Icon name="arrowRight" className="h-5 w-5 shrink-0 text-indigo-300 transition group-hover:translate-x-0.5 group-hover:text-white" />
            </button>
          </div>

          <div className="mt-6 flex flex-wrap items-center gap-2 text-xs">
            <button
              onClick={() => onNavigate("call")}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 font-semibold text-slate-200 transition hover:bg-white/10"
            >
              <Icon name="mic" className="h-3.5 w-3.5" />
              {strings.common.open_voice.en}
            </button>
            <button
              onClick={() => onNavigate("track")}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 font-semibold text-slate-200 transition hover:bg-white/10"
            >
              <Icon name="search" className="h-3.5 w-3.5" />
              {strings.common.open_track.en}
            </button>
            <button
              onClick={() => onNavigate("officer")}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/15 bg-white/5 px-3 py-1.5 font-semibold text-slate-200 transition hover:bg-white/10"
            >
              <Icon name="grid" className="h-3.5 w-3.5" />
              {strings.common.open_dashboard.en}
            </button>
          </div>
        </div>
      </section>

      <div className="mx-auto max-w-6xl px-4 sm:px-6">
        <div className="grid grid-cols-2 gap-3 py-8 sm:grid-cols-4 sm:gap-4">
          {stats.map((stat) => (
            <div
              key={stat.label}
              className="rounded-2xl border border-slate-200 bg-white px-4 py-4 shadow-sm"
            >
              <div className="text-2xl font-black text-indigo-700">{stat.value}</div>
              <div className="mt-1 text-[11px] font-medium leading-snug text-slate-500">
                {stat.label}
              </div>
            </div>
          ))}
        </div>

        <section className="pb-10">
          <div className="max-w-2xl">
            <h2 className="text-2xl font-black tracking-tight text-slate-900">
              {strings.landing.how_title.en}
            </h2>
            <p className="mt-2 text-sm text-slate-500">{strings.landing.how_subtitle.en}</p>
          </div>
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {steps.map((step, index) => (
              <div
                key={step.title.en}
                className="relative rounded-2xl border border-slate-200 bg-white p-5 shadow-sm"
              >
                <div className="flex items-center justify-between">
                  <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-50 text-indigo-600">
                    <Icon name={step.icon} className="h-4 w-4" />
                  </span>
                  <span className="text-[10px] font-bold uppercase tracking-widest text-slate-300">
                    Step {index + 1}
                  </span>
                </div>
                <h3 className="mt-4 text-sm font-bold text-slate-900">{step.title.en}</h3>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-500">{step.desc.en}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="border-t border-slate-200 py-10">
          <h2 className="text-2xl font-black tracking-tight text-slate-900">
            {strings.landing.features_title.en}
          </h2>
          <div className="mt-6 grid gap-3 sm:grid-cols-2">
            {features.map((feature) => (
              <div
                key={feature.title.en}
                className="flex gap-4 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"
              >
                <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-50 to-violet-50 text-indigo-600">
                  <Icon name={feature.icon} className="h-5 w-5" />
                </span>
                <div>
                  <h3 className="text-sm font-bold text-slate-900">{feature.title.en}</h3>
                  <p className="mt-1 text-xs leading-relaxed text-slate-500">{feature.desc.en}</p>
                </div>
              </div>
            ))}
          </div>
        </section>

        <footer className="border-t border-slate-200 py-6 text-center text-[11px] text-slate-400">
          {strings.landing.disclaimer.en}
        </footer>
      </div>
    </div>
  );
}
