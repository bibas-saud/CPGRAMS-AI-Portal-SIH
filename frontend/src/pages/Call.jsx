import { useEffect, useRef, useState } from "react";
import { createSession, sendAudio, sendMessage } from "../api/client";
import { Icon, ProgressSteps, Spinner } from "../components/ui";
import strings from "../i18n/strings.json";

const STAGE_INDEX = {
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

function useVoices() {
  const [voices, setVoices] = useState(() =>
    typeof speechSynthesis !== "undefined" ? speechSynthesis.getVoices() : []
  );
  useEffect(() => {
    if (typeof speechSynthesis === "undefined") return;
    const update = () => setVoices(speechSynthesis.getVoices());
    update();
    speechSynthesis.addEventListener?.("voiceschanged", update);
    return () => speechSynthesis.removeEventListener?.("voiceschanged", update);
  }, []);
  return voices;
}

function pickVoice(voices, lang) {
  const exact = lang === "hi" ? "hi-IN" : "en-IN";
  return (
    voices.find((voice) => voice.lang === exact) ||
    voices.find((voice) => voice.lang?.startsWith(lang === "hi" ? "hi" : "en")) ||
    null
  );
}

function speak(text, lang, voices) {
  if (typeof speechSynthesis === "undefined" || !text) return;
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  const voice = pickVoice(voices, lang);
  if (voice) utterance.voice = voice;
  utterance.lang = voice?.lang || (lang === "hi" ? "hi-IN" : "en-IN");
  utterance.rate = 1;
  speechSynthesis.speak(utterance);
}

export default function Call({ onTrack, onNavigate }) {
  const [lang, setLang] = useState(null);
  const [session, setSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [micError, setMicError] = useState(false);
  const [initializing, setInitializing] = useState(false);
  const [initError, setInitError] = useState(false);
  const [stage, setStage] = useState("AWAITING_FIRST_MESSAGE");
  const [confirmation, setConfirmation] = useState(null);
  const [filed, setFiled] = useState(null);
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const startedAtRef = useRef(0);
  const durationRef = useRef(0);
  const requestRef = useRef(false);
  const sessionRequestRef = useRef(0);
  const bottomRef = useRef(null);
  const voices = useVoices();

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, recording, processing, confirmation, filed]);

  async function startCall(language) {
    const requestId = ++sessionRequestRef.current;
    setLang(language);
    setInitializing(true);
    setInitError(false);
    setMessages([]);
    setConfirmation(null);
    setFiled(null);
    setStage("AWAITING_FIRST_MESSAGE");
    try {
      const data = await createSession(language);
      if (requestId !== sessionRequestRef.current) return;
      setSession(data);
      setStage(data.stage);
      const greeting = strings.greeting[language];
      setMessages([{ role: "assistant", text: greeting }]);
      speak(greeting, language, voices);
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
    speechSynthesis?.cancel?.();
    setLang(null);
    setSession(null);
    setMessages([]);
    setStage("AWAITING_FIRST_MESSAGE");
    setRecording(false);
    setProcessing(false);
    setMicError(false);
    setInitializing(false);
    setInitError(false);
    setConfirmation(null);
    setFiled(null);
  }

  function appendAssistant(data) {
    if (data.filed_complaint) {
      setFiled(data.filed_complaint);
      setConfirmation(null);
      speak(data.reply, lang, voices);
    } else if (data.confirmation) {
      setConfirmation(data.confirmation);
      speak(data.reply, lang, voices);
    } else {
      setMessages((current) => [...current, { role: "assistant", text: data.reply }]);
      setConfirmation(null);
      speak(data.reply, lang, voices);
    }
    setStage(data.stage);
  }

  async function startPress(event) {
    if (!session || processing || recording || filed || recorderRef.current) return;
    startedAtRef.current = event?.timeStamp || 0;
    setMicError(false);
    try {
      speechSynthesis?.cancel?.();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm")
        ? "audio/webm"
        : MediaRecorder.isTypeSupported("audio/mp4")
          ? "audio/mp4"
          : "";
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      chunksRef.current = [];
      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((track) => track.stop());
        recorderRef.current = null;
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        handleClip(blob, recorder.mimeType || "audio/webm", durationRef.current);
      };
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true);
    } catch {
      setMicError(true);
    }
  }

  function endPress(event) {
    if (!recording) return;
    durationRef.current = event?.timeStamp ? event.timeStamp - startedAtRef.current : 0;
    setRecording(false);
    setProcessing(true);
    try {
      recorderRef.current?.stop();
    } catch {
      setProcessing(false);
      setMicError(true);
    }
  }

  async function handleClip(blob, mime, durationMs) {
    if (durationMs < 350 || blob.size < 1200) {
      setMessages((current) => [
        ...current,
        { role: "assistant", kind: "error", text: strings.call_too_short[lang] },
      ]);
      setProcessing(false);
      return;
    }
    try {
      const data = await sendAudio(session.session_id, blob, mime);
      setMessages((current) => [
        ...current,
        { role: "user", text: data.user_text || "…", caption: true },
      ]);
      appendAssistant(data);
    } catch {
      const message = strings.network_error[lang];
      setMessages((current) => [...current, { role: "assistant", kind: "error", text: message }]);
      speak(message, lang, voices);
    } finally {
      setProcessing(false);
    }
  }

  async function fileFromCard() {
    if (!session || processing || requestRef.current) return;
    requestRef.current = true;
    setProcessing(true);
    try {
      const data = await sendMessage(session.session_id, strings.file_it[lang]);
      appendAssistant(data);
    } catch {
      setMessages((current) => [
        ...current,
        { role: "assistant", kind: "error", text: strings.network_error[lang] },
      ]);
    } finally {
      requestRef.current = false;
      setProcessing(false);
    }
  }

  if (!lang) {
    return (
      <CallLanding onSelect={startCall} onNavigate={onNavigate} />
    );
  }

  if (initializing) {
    return (
      <DarkState
        icon={<Spinner className="h-8 w-8" />}
        title={strings.common.service_waking[lang]}
        description={strings.common.cold_start_note[lang]}
        actionLabel={strings.common.cancel[lang]}
        onAction={reset}
      />
    );
  }

  if (initError) {
    return (
      <DarkState
        icon={<Icon name="alert" className="h-8 w-8" />}
        title={strings.chat.session_error[lang]}
        description={strings.common.cold_start_note[lang]}
        actionLabel={strings.common.retry[lang]}
        onAction={() => startCall(lang)}
        secondaryLabel={strings.common.back[lang]}
        onSecondary={reset}
      />
    );
  }

  const done = stage === "DONE";
  const currentStep = STAGE_INDEX[stage] ?? 0;
  const disabled = !session || processing || recording || done;

  return (
    <div className="flex h-full flex-col bg-gradient-to-b from-slate-950 via-slate-900 to-slate-900 text-white">
      <div className="shrink-0 border-b border-white/10 px-4 py-3 sm:px-6">
        <div className="mx-auto flex max-w-4xl items-center gap-3">
          <span className="relative flex h-10 w-10 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/30">
            <Icon name="mic" className="h-5 w-5" />
            <span className="absolute -right-0.5 -top-0.5 h-2.5 w-2.5 animate-pulse rounded-full bg-emerald-400 ring-2 ring-slate-900" />
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-bold">
              <span className="hidden sm:inline">{strings.call_connected[lang]}</span>
              <span className="sm:hidden">
                {lang === "hi" ? "कनेक्टेड" : "Connected"}
              </span>
            </div>
            <div className="text-[11px] text-slate-400">{strings.call_title[lang]}</div>
          </div>
          <button
            onClick={reset}
            disabled={processing || recording}
            className="rounded-lg border border-white/15 px-3 py-1.5 text-xs font-semibold text-slate-300 transition hover:bg-white/10 disabled:opacity-40"
          >
            {strings.common.new_complaint[lang]}
          </button>
        </div>
        <div className="mx-auto mt-3 max-w-4xl">
          <ProgressSteps steps={stageSteps(lang)} current={currentStep} dark />
        </div>
      </div>

      <div className="flex-1 overflow-y-auto px-4 py-5 sm:px-6">
        <div className="mx-auto flex max-w-3xl flex-col gap-3">
          {messages.map((message, index) => (
            <div
              key={`${index}-${message.role}`}
              className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}
            >
              <div
                className={`max-w-[84%] rounded-2xl px-4 py-3 text-sm leading-relaxed shadow-lg ${
                  message.role === "user"
                    ? "rounded-br-sm bg-indigo-500 text-white shadow-indigo-950/30"
                    : message.kind === "error"
                      ? "rounded-bl-sm bg-rose-500/15 text-rose-100 ring-1 ring-rose-400/30"
                      : "rounded-bl-sm bg-slate-800/90 text-slate-100 ring-1 ring-white/10"
                }`}
              >
                {message.caption && (
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-indigo-200">
                    {strings.you_heard[lang]}
                  </div>
                )}
                {message.text}
              </div>
            </div>
          ))}

          {confirmation && !filed && (
            <div className="animate-fade-up rounded-2xl border border-white/10 bg-white/5 p-4 backdrop-blur">
              <div className="flex items-center gap-2 text-xs font-bold text-emerald-300">
                <Icon name="sparkles" className="h-4 w-4" />
                {strings.chat.review_title[lang]}
              </div>
              <div className="mt-2 text-sm font-semibold text-white">
                {confirmation.category_name}
                {confirmation.subcategory_name ? (
                  <span className="font-normal text-slate-400">
                    {" "}· {confirmation.subcategory_name}
                  </span>
                ) : null}
              </div>
              <div className="mt-2 space-y-1 text-xs text-slate-300">
                {(confirmation.fields || []).map((field) => (
                  <div key={field.key} className="flex justify-between gap-3">
                    <span className="text-slate-400">{field.label}</span>
                    <span className="text-right font-medium text-slate-100">{field.value}</span>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                <button
                  onClick={fileFromCard}
                  disabled={processing}
                  className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-400 disabled:opacity-40"
                >
                  <Icon name="check" className="h-4 w-4" />
                  {strings.file_it[lang]}
                </button>
                <button
                  onClick={() => onNavigate("chat")}
                  className="rounded-xl border border-white/15 px-4 py-2.5 text-sm font-semibold text-slate-200 transition hover:bg-white/10"
                >
                  {strings.common.open_chat[lang]}
                </button>
              </div>
              <p className="mt-2 text-[10px] leading-relaxed text-slate-400">
                {strings.call_correction_hint[lang]}
              </p>
            </div>
          )}

          {filed && (
            <div className="animate-fade-up overflow-hidden rounded-2xl border border-emerald-400/30 bg-emerald-500/10">
              <div className="flex items-center gap-3 px-4 py-4">
                <span className="flex h-10 w-10 items-center justify-center rounded-full bg-emerald-500/20 text-emerald-300">
                  <Icon name="check" className="h-5 w-5" />
                </span>
                <div>
                  <div className="text-sm font-bold text-emerald-200">
                    {strings.chat.success_title[lang]}
                  </div>
                  <div className="text-[11px] text-emerald-200/70">
                    {strings.chat.success_hint[lang]}
                  </div>
                </div>
              </div>
              <div className="border-t border-emerald-400/20 px-4 py-3">
                <code className="font-mono text-base font-bold text-white">
                  {filed.complaint_id}
                </code>
                <div className="mt-2 space-y-1 text-xs">
                  <div className="flex justify-between gap-3">
                    <span className="text-slate-400">{strings.chat.department[lang]}</span>
                    <span className="text-right font-medium text-slate-200">
                      {filed.department}
                    </span>
                  </div>
                  <div className="flex justify-between gap-3">
                    <span className="text-slate-400">
                      {strings.chat.expected_resolution[lang]}
                    </span>
                    <span className="font-medium text-slate-200">
                      {filed.sla_days} {strings.chat.days[lang]}
                    </span>
                  </div>
                </div>
                <div className="mt-3 flex flex-col gap-2 sm:flex-row">
                  <button
                    onClick={() => onTrack(filed.complaint_id)}
                    className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-400"
                  >
                    <Icon name="search" className="h-4 w-4" />
                    {strings.chat.track_this[lang]}
                  </button>
                  <button
                    onClick={reset}
                    className="rounded-xl border border-white/15 px-4 py-2.5 text-sm font-semibold text-slate-200 transition hover:bg-white/10"
                  >
                    {strings.chat.another[lang]}
                  </button>
                </div>
              </div>
            </div>
          )}

          {processing && !confirmation && !filed && (
            <div className="flex justify-start">
              <div className="flex items-center gap-2 rounded-2xl bg-slate-800/90 px-4 py-3 text-sm text-slate-200 ring-1 ring-white/10">
                <Spinner className="h-4 w-4" />
                {strings.call_thinking[lang]}
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>
      </div>

      <div className="shrink-0 border-t border-white/10 bg-slate-950/60 px-4 py-4 backdrop-blur sm:px-6">
        <div className="mx-auto flex max-w-3xl flex-col items-center gap-3">
          {micError && (
            <div className="w-full rounded-xl bg-rose-500/10 px-4 py-2.5 text-center text-xs text-rose-200 ring-1 ring-rose-400/20">
              {strings.call_mic_error[lang]}{" "}
              <button
                onClick={() => onNavigate("chat")}
                className="font-semibold text-white underline underline-offset-2"
              >
                {strings.common.open_chat[lang]}
              </button>
            </div>
          )}
          {done || filed ? (
            <button
              onClick={reset}
              className="rounded-xl bg-indigo-500 px-5 py-3 text-sm font-semibold text-white transition hover:bg-indigo-400"
            >
              {strings.new_session[lang]}
            </button>
          ) : (
            <>
              <div className="text-[11px] text-slate-400">
                {recording ? strings.call_listening[lang] : strings.call_hint[lang]}
              </div>
              <button
                onPointerDown={startPress}
                onPointerUp={endPress}
                onPointerLeave={recording ? endPress : undefined}
                onContextMenu={(event) => event.preventDefault()}
                disabled={disabled}
                aria-label={recording ? "Stop recording" : "Start recording"}
                className={`flex h-20 w-20 select-none touch-none items-center justify-center rounded-full text-3xl shadow-2xl transition sm:h-24 sm:w-24 ${
                  recording
                    ? "scale-110 bg-rose-500 text-white shadow-rose-500/30"
                    : "bg-emerald-500 text-white shadow-emerald-500/25 hover:bg-emerald-400 disabled:opacity-40"
                }`}
              >
                {recording ? "■" : <Icon name="mic" className="h-8 w-8" />}
              </button>
              <button
                onClick={() => onNavigate("chat")}
                className="text-[11px] font-semibold text-slate-400 underline-offset-2 hover:text-slate-200 hover:underline"
              >
                {strings.common.open_chat[lang]}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

function DarkState({ icon, title, description, actionLabel, onAction, secondaryLabel, onSecondary }) {
  return (
    <div className="flex h-full items-center justify-center bg-gradient-to-b from-slate-950 to-slate-900 px-4">
      <div className="w-full max-w-md rounded-3xl border border-white/10 bg-white/5 p-8 text-center text-white shadow-2xl backdrop-blur">
        <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-500/15 text-emerald-300">
          {icon}
        </div>
        <h2 className="mt-5 text-lg font-bold">{title}</h2>
        <p className="mt-2 text-sm text-slate-400">{description}</p>
        <div className="mt-6 flex justify-center gap-2">
          <button
            onClick={onAction}
            className="rounded-xl bg-emerald-500 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-emerald-400"
          >
            {actionLabel}
          </button>
          {secondaryLabel && (
            <button
              onClick={onSecondary}
              className="rounded-xl border border-white/15 px-4 py-2.5 text-sm font-semibold text-slate-300 transition hover:bg-white/10"
            >
              {secondaryLabel}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

function CallLanding({ onSelect, onNavigate }) {
  return (
    <div className="h-full overflow-y-auto bg-gradient-to-b from-slate-950 via-slate-900 to-slate-950 pb-16 text-white">
      <div className="relative mx-auto flex min-h-full max-w-4xl flex-col justify-center px-4 py-12 sm:px-6">
        <div className="pointer-events-none absolute -right-20 top-10 h-64 w-64 rounded-full bg-emerald-500/10 blur-3xl" />
        <div className="pointer-events-none absolute -left-20 bottom-10 h-64 w-64 rounded-full bg-indigo-500/10 blur-3xl" />
        <div className="relative">
          <div className="inline-flex items-center gap-2 rounded-full border border-emerald-400/20 bg-emerald-400/10 px-3 py-1.5 text-[11px] font-semibold text-emerald-200">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            {strings.call_title.en}
          </div>
          <h1 className="mt-5 max-w-2xl text-4xl font-black leading-tight tracking-tight sm:text-5xl">
            {strings.landing.title.en}
          </h1>
          <p className="mt-4 max-w-xl text-sm leading-relaxed text-slate-400 sm:text-base">
            {strings.landing.subtitle.en}
          </p>

          <div className="mt-8 grid gap-3 sm:grid-cols-2">
            <button
              onClick={() => onSelect("en")}
              className="group flex items-center gap-4 rounded-2xl border border-white/10 bg-white/5 p-4 text-left transition hover:border-emerald-400/30 hover:bg-white/10"
            >
              <span className="flex h-12 w-12 items-center justify-center rounded-full bg-emerald-500 text-white">
                <Icon name="mic" className="h-5 w-5" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-bold text-white">English call</span>
                <span className="mt-0.5 block text-xs text-slate-400">
                  {strings.landing.english_desc.en}
                </span>
              </span>
              <Icon name="arrowRight" className="h-5 w-5 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-emerald-300" />
            </button>
            <button
              onClick={() => onSelect("hi")}
              className="group flex items-center gap-4 rounded-2xl border border-white/10 bg-white/5 p-4 text-left transition hover:border-emerald-400/30 hover:bg-white/10"
            >
              <span className="flex h-12 w-12 items-center justify-center rounded-full bg-orange-500 text-lg font-black text-white">
                हि
              </span>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-bold text-white">हिंदी कॉल</span>
                <span className="mt-0.5 block text-xs text-slate-400">
                  {strings.landing.hindi_desc.en}
                </span>
              </span>
              <Icon name="arrowRight" className="h-5 w-5 text-slate-500 transition group-hover:translate-x-0.5 group-hover:text-emerald-300" />
            </button>
          </div>

          <div className="mt-6 flex flex-wrap gap-2">
            <button
              onClick={() => onNavigate("chat")}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-300 transition hover:bg-white/10"
            >
              <Icon name="chat" className="h-3.5 w-3.5" />
              {strings.common.open_chat.en}
            </button>
            <button
              onClick={() => onNavigate("track")}
              className="inline-flex items-center gap-1.5 rounded-full border border-white/10 bg-white/5 px-3 py-1.5 text-xs font-semibold text-slate-300 transition hover:bg-white/10"
            >
              <Icon name="search" className="h-3.5 w-3.5" />
              {strings.common.open_track.en}
            </button>
          </div>

          <p className="mt-8 text-[11px] text-slate-500">
            {strings.landing.disclaimer.en}
          </p>
        </div>
      </div>
    </div>
  );
}
