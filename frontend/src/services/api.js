/**
 * sahayak API service layer.
 * All communication with the FastAPI backend goes through here.
 */

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";

/**
 * Send a chat message (text or transcribed voice) to the Sahayak agent.
 */
export async function sendMessage({ message, language = "hi-IN", sessionId }) {
  const res = await fetch(`${API_BASE}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      message,
      language,
      session_id: sessionId || undefined,
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Server error ${res.status}`);
  }

  return res.json();
}

/**
 * Upload a document image for verification.
 */
export async function verifyDocument({ file, language = "hi-IN", sessionId }) {
  const form = new FormData();
  form.append("file", file);
  form.append("language", language);
  if (sessionId) form.append("session_id", sessionId);

  const res = await fetch(`${API_BASE}/api/verify`, {
    method: "POST",
    body: form,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Server error ${res.status}`);
  }

  return res.json();
}

/**
 * Health check.
 */
export async function healthCheck() {
  const res = await fetch(`${API_BASE}/health`);
  return res.json();
}

/**
 * Submit user-filled form fields for Doer Phase 2 (Playwright execution).
 */
export async function submitFormFill({
  sessionId,
  language = "hi-IN",
  plan,
  filledFields,
}) {
  const res = await fetch(`${API_BASE}/api/form-fill`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      session_id: sessionId,
      language,
      plan,
      filled_fields: filledFields,
    }),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Server error ${res.status}`);
  }

  return res.json();
}
