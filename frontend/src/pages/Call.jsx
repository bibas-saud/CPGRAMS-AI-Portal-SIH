import { useEffect, useRef, useState } from "react";
import { createSession, sendAudio } from "../api/client";
import strings from "../i18n/strings.json";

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
    voices.find((v) => v.lang === exact) ||
    voices.find((v) => v.lang?.startsWith(lang === "hi" ? "hi" : "en")) ||
    null
  );
}

function speak(text, lang, voices) {
  if (typeof speechSynthesis === "undefined" || !text) return;
  speechSynthesis.cancel();
  const u = new SpeechSynthesisUtterance(text);
  const voice = pickVoice(voices, lang);
  if (voice) u.voice = voice;
  u.lang = voice?.lang || (lang === "hi" ? "hi-IN" : "en-IN");
  u.rate = 1;
  speechSynthesis.speak(u);
}

export default function Call() {
  const [lang, setLang] = useState(null);
  const [session, setSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [recording, setRecording] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [micError, setMicError] = useState(false);
  const [stage, setStage] = useState("AWAITING_FIRST_MESSAGE");
  const recorderRef = useRef(null);
  const chunksRef = useRef([]);
  const bottomRef = useRef(null);
  const voices = useVoices();

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, recording, processing]);

  async function startCall(language) {
    setLang(language);
    const data = await createSession(language);
    setSession(data);
    setStage(data.stage);
    const greeting = strings.greeting[language];
    setMessages([{ role: "assistant", text: greeting }]);
    // Static greeting: spoken client-side, never sent to any API (Section 6, Stage 0)
    speak(greeting, language, voices);
  }

  function reset() {
    speechSynthesis?.cancel?.();
    setLang(null);
    setSession(null);
    setMessages([]);
    setStage("AWAITING_FIRST_MESSAGE");
    setRecording(false);
    setProcessing(false);
    setMicError(false);
  }

  async function startPress() {
    if (!session || processing || recording) return;
    setMicError(false);
    try {
      speechSynthesis?.cancel?.();
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm") ? "audio/webm" : "";
      const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
      chunksRef.current = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data);
      };
      recorder.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        const blob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });
        handleClip(blob);
      };
      recorder.start();
      recorderRef.current = recorder;
      setRecording(true);
    } catch {
      setMicError(true);
    }
  }

  function endPress() {
    if (!recording) return;
    setRecording(false);
    setProcessing(true);
    try {
      recorderRef.current?.stop();
    } catch {
      setProcessing(false);
      setMicError(true);
    }
  }

  async function handleClip(blob) {
    try {
      const data = await sendAudio(session.session_id, blob, "audio/webm");
      setMessages((m) => [
        ...m,
        { role: "user", text: data.user_text || "…", caption: true },
        { role: "assistant", text: data.reply },
      ]);
      setStage(data.stage);
      speak(data.reply, lang, voices);
    } catch {
      const msg = strings.network_error[lang];
      setMessages((m) => [...m, { role: "assistant", text: msg }]);
      speak(msg, lang, voices);
    } finally {
      setProcessing(false);
    }
  }

  if (!lang) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-8 py-24">
        <div className="text-center">
          <h1 className="text-2xl font-semibold text-slate-800">{strings.call_title.en}</h1>
          <p className="mt-2 text-slate-500">{strings.choose_language.en} / {strings.choose_language.hi}</p>
        </div>
        <div className="flex gap-4">
          <button
            onClick={() => startCall("en")}
            className="rounded-xl bg-indigo-600 px-10 py-4 text-lg font-semibold text-white shadow transition hover:bg-indigo-700"
          >
            📞 English
          </button>
          <button
            onClick={() => startCall("hi")}
            className="rounded-xl bg-orange-500 px-10 py-4 text-lg font-semibold text-white shadow transition hover:bg-orange-600"
          >
            📞 हिंदी
          </button>
        </div>
      </div>
    );
  }

  const done = stage === "DONE";
  const micDisabled = !session || processing || recording || done;

  return (
    <div className="flex h-full flex-col bg-gradient-to-b from-slate-900 to-slate-800">
      <div className="flex items-center justify-between px-6 py-4">
        <div className="flex items-center gap-3">
          <div className="relative flex h-10 w-10 items-center justify-center rounded-full bg-emerald-500 text-lg">
            ☎
            <span className="absolute -right-0.5 -top-0.5 h-3 w-3 animate-pulse rounded-full bg-emerald-300 ring-2 ring-slate-800" />
          </div>
          <div>
            <div className="text-sm font-semibold text-white">{strings.call_connected[lang]}</div>
            <div className="text-[10px] text-slate-400">{strings.call_title[lang]}</div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="rounded-full bg-slate-700 px-3 py-1 text-[10px] font-medium text-slate-300">
            {stage}
          </span>
          <button onClick={reset} className="text-xs text-slate-300 hover:text-white hover:underline">
            {strings.new_session[lang]}
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto px-6 py-4">
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={
                m.role === "user"
                  ? "max-w-[75%] rounded-2xl rounded-br-sm bg-indigo-500 px-4 py-3 text-sm leading-relaxed text-white shadow"
                  : "max-w-[75%] rounded-2xl rounded-bl-sm bg-slate-700 px-4 py-3 text-sm leading-relaxed text-white shadow"
              }
            >
              {m.caption && (
                <div className="mb-1 text-[10px] font-medium uppercase tracking-wide text-indigo-200">
                  {strings.you_heard[lang]}:
                </div>
              )}
              {m.text}
            </div>
          </div>
        ))}

        {(recording || processing) && (
          <div className="flex justify-start">
            <div className="flex items-center gap-2 rounded-2xl bg-slate-700 px-4 py-3 text-sm text-slate-200 shadow">
              {recording ? (
                <>
                  <span className="h-2.5 w-2.5 animate-pulse rounded-full bg-red-400" />
                  <span className="flex items-end gap-0.5">
                    {[10, 16, 8, 14, 6].map((h, i) => (
                      <span
                        key={i}
                        className="w-1 animate-pulse rounded bg-emerald-300"
                        style={{ height: `${h}px`, animationDelay: `${i * 120}ms` }}
                      />
                    ))}
                  </span>
                  <span>{strings.call_listening[lang]}</span>
                </>
              ) : (
                <>
                  <span className="h-2.5 w-2.5 animate-ping rounded-full bg-indigo-300" />
                  <span>{strings.call_thinking[lang]}</span>
                </>
              )}
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="flex flex-col items-center gap-3 px-6 pb-8 pt-4">
        {micError && (
          <div className="rounded-lg bg-red-500/20 px-4 py-2 text-center text-xs text-red-200">
            {strings.call_mic_error[lang]}
          </div>
        )}
        <div className="text-xs text-slate-400">{strings.call_hint[lang]}</div>
        <button
          onPointerDown={startPress}
          onPointerUp={endPress}
          onPointerLeave={recording ? endPress : undefined}
          onContextMenu={(e) => e.preventDefault()}
          disabled={micDisabled}
          className={`flex h-24 w-24 select-none touch-none items-center justify-center rounded-full text-4xl shadow-2xl transition ${
            recording
              ? "scale-110 bg-red-500 text-white"
              : "bg-emerald-500 text-white hover:bg-emerald-400 disabled:opacity-40"
          }`}
        >
          {recording ? "⏹" : "🎤"}
        </button>
      </div>
    </div>
  );
}
