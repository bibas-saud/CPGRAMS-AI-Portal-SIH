import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE || "http://localhost:8000";

const client = axios.create({ baseURL: API_BASE, timeout: 90000 });

// Wake a sleeping free-tier backend while the user reads the landing page.
export async function warmUp() {
  try {
    await client.get("/health", { timeout: 60000 });
    return true;
  } catch {
    // A failed warm-up should never affect the UI.
    return false;
  }
}

export async function createSession(language) {
  const { data } = await client.post("/chat/session", { language });
  return data; // {session_id, stage}
}

export async function sendMessage(sessionId, text) {
  const { data } = await client.post("/chat/message", { session_id: sessionId, text });
  return data; // {reply, stage, category_chips?}
}

export async function lockCategory(sessionId, categoryId) {
  const { data } = await client.post("/chat/category", { session_id: sessionId, text: categoryId });
  return data;
}

export async function sendAudio(sessionId, blob, mime = "audio/webm") {
  const extension = mime.includes("mp4")
    ? "m4a"
    : mime.includes("ogg")
      ? "ogg"
      : mime.includes("wav")
        ? "wav"
        : "webm";
  const form = new FormData();
  form.append("file", new Blob([blob], { type: mime }), `speech.${extension}`);
  form.append("session_id", sessionId);
  const { data } = await client.post("/chat/audio", form);
  return data; // {reply, stage, user_text, confirmation?, filed_complaint?}
}

export async function getComplaintStatus(id) {
  const { data } = await client.get(`/complaints/${id}`);
  return data;
}

export async function officerList(department = null) {
  const params = department ? { department } : {};
  const { data } = await client.get("/officer/complaints", { params });
  return data;
}

export async function officerDepartments() {
  const { data } = await client.get("/officer/departments");
  return data;
}

export async function officerStats() {
  const { data } = await client.get("/officer/stats");
  return data;
}

export async function officerDetail(id) {
  const { data } = await client.get(`/officer/complaints/${id}`);
  return data;
}

export async function officerLinked(id) {
  const { data } = await client.get(`/officer/complaints/${id}/linked`);
  return data;
}

export async function updateStatus(id, status) {
  const { data } = await client.patch(`/officer/complaints/${id}/status`, { status });
  return data;
}

export async function confirmLink(id) {
  const { data } = await client.post(`/officer/complaints/${id}/link/confirm`);
  return data;
}

export async function rejectLink(id) {
  const { data } = await client.post(`/officer/complaints/${id}/link/reject`);
  return data;
}
