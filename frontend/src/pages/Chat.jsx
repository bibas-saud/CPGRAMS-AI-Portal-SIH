import { useEffect, useRef, useState } from "react";
import { createSession, lockCategory, sendMessage } from "../api/client";
import strings from "../i18n/strings.json";

export default function Chat() {
  const [lang, setLang] = useState(null);
  const [session, setSession] = useState(null);
  const [messages, setMessages] = useState([]);
  const [chips, setChips] = useState(null);
  const [stage, setStage] = useState("AWAITING_FIRST_MESSAGE");
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const bottomRef = useRef(null);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, chips]);

  async function startSession(language) {
    setLang(language);
    const data = await createSession(language);
    setSession(data);
    setMessages([{ role: "assistant", text: strings.greeting[language] }]);
    setStage(data.stage);
  }

  function reset() {
    setLang(null);
    setSession(null);
    setMessages([]);
    setChips(null);
    setStage("AWAITING_FIRST_MESSAGE");
    setInput("");
  }

  async function submit(text) {
    if (!text.trim() || busy || !session) return;
    setMessages((m) => [...m, { role: "user", text }]);
    setInput("");
    setBusy(true);
    setChips(null);
    try {
      const data = await sendMessage(session.session_id, text);
      setMessages((m) => [...m, { role: "assistant", text: data.reply }]);
      setStage(data.stage);
      setChips(data.category_chips || null);
    } catch {
      setMessages((m) => [...m, { role: "assistant", text: strings.network_error[lang] }]);
    } finally {
      setBusy(false);
    }
  }

  async function pickChip(categoryId) {
    if (busy || !session) return;
    setChips(null);
    setBusy(true);
    try {
      const data = await lockCategory(session.session_id, categoryId);
      setMessages((m) => [...m, { role: "assistant", text: data.reply }]);
      setStage(data.stage);
    } catch {
      setMessages((m) => [...m, { role: "assistant", text: strings.network_error[lang] }]);
    } finally {
      setBusy(false);
    }
  }

  if (!lang) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-8 py-24">
        <div className="text-center">
          <h1 className="text-2xl font-semibold text-slate-800">{strings.app_title.en}</h1>
          <p className="mt-2 text-slate-500">{strings.choose_language.en} / {strings.choose_language.hi}</p>
        </div>
        <div className="flex gap-4">
          <button
            onClick={() => startSession("en")}
            className="rounded-xl bg-indigo-600 px-10 py-4 text-lg font-semibold text-white shadow transition hover:bg-indigo-700"
          >
            English
          </button>
          <button
            onClick={() => startSession("hi")}
            className="rounded-xl bg-orange-500 px-10 py-4 text-lg font-semibold text-white shadow transition hover:bg-orange-600"
          >
            हिंदी
          </button>
        </div>
      </div>
    );
  }

  const done = stage === "DONE";
  const confirming = stage === "CONFIRMING";

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-slate-200 bg-white px-6 py-3">
        <div>
          <div className="text-sm font-semibold text-slate-800">
            {strings.app_title[lang]}
          </div>
          <div className="text-xs text-slate-400">
            {lang === "en" ? "English session" : "हिंदी सेशन"}
          </div>
        </div>
        <div className="flex items-center gap-3">
          <span className="rounded-full bg-slate-100 px-3 py-1 text-xs font-medium text-slate-600">
            {strings.stage_label[lang]}: {stage}
          </span>
          <button onClick={reset} className="text-xs text-indigo-600 hover:underline">
            {strings.new_session[lang]}
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-4 overflow-y-auto bg-slate-50 px-6 py-6">
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={
                m.role === "user"
                  ? "max-w-[75%] whitespace-pre-wrap rounded-2xl rounded-br-sm bg-indigo-600 px-4 py-3 text-sm leading-relaxed text-white shadow"
                  : "max-w-[75%] whitespace-pre-wrap rounded-2xl rounded-bl-sm bg-white px-4 py-3 text-sm leading-relaxed text-slate-800 shadow"
              }
            >
              {m.text}
            </div>
          </div>
        ))}

        {chips && (
          <div className="flex flex-wrap gap-2 pt-2">
            {chips.map((c) => (
              <button
                key={c.id}
                onClick={() => pickChip(c.id)}
                className="rounded-full border border-indigo-200 bg-white px-4 py-2 text-sm text-indigo-700 shadow-sm transition hover:bg-indigo-50"
              >
                {lang === "hi" ? c.name_hi : c.name_en}
              </button>
            ))}
          </div>
        )}

        {busy && (
          <div className="flex justify-start">
            <div className="rounded-2xl bg-white px-4 py-3 text-sm text-slate-400 shadow">
              …
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      <div className="border-t border-slate-200 bg-white px-6 py-4">
        {confirming && !busy && (
          <div className="mb-3 flex gap-2">
            <button
              onClick={() => submit(lang === "hi" ? strings.file_it.hi : strings.file_it.en)}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-emerald-700"
            >
              {strings.file_it[lang]}
            </button>
            <button
              onClick={() => submit(lang === "hi" ? strings.dont_file.hi : strings.dont_file.en)}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-600 shadow-sm transition hover:bg-slate-50"
            >
              {strings.dont_file[lang]}
            </button>
          </div>
        )}
        {done && !busy && (
          <div className="mb-3">
            <button
              onClick={reset}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-indigo-700"
            >
              {strings.new_session[lang]}
            </button>
          </div>
        )}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submit(input);
          }}
          className="flex gap-3"
        >
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder={strings.input_placeholder[lang]}
            className="flex-1 rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100"
            disabled={busy || done}
          />
          <button
            type="submit"
            disabled={busy || !input.trim()}
            className="rounded-xl bg-indigo-600 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 disabled:opacity-40"
          >
            {strings.send[lang]}
          </button>
        </form>
      </div>
    </div>
  );
}
