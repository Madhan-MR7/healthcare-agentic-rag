// api.js — single `api` object, matching the existing app's style.
// Adds JWT auth on top of the existing chat/message calls: every
// authenticated request now sends `Authorization: Bearer <token>`, and
// a 401 anywhere throws AuthError so App.jsx can log the user out and
// drop them back on AuthScreen instead of getting stuck.

const BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000";
const TOKEN_KEY = "healthcare_rag_token";

export class AuthError extends Error {
  constructor(message) {
    super(message);
    this.name = "AuthError";
  }
}

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request(path, { method = "GET", body, auth = true } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (auth) {
    const token = getToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;
  }

  const res = await fetch(`${BASE_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (res.status === 401) {
    setToken(null);
    throw new AuthError("Session expired. Please log in again.");
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      detail = data.detail || detail;
    } catch {
      /* not JSON — keep the generic message */
    }
    throw new Error(detail);
  }

  if (res.status === 204) return null;
  return res.json();
}

export const api = {
  // --- auth --------------------------------------------------------
  getToken,

  async signup({ email, password, name }) {
    const data = await request("/auth/signup", {
      method: "POST",
      body: { email, password, name },
      auth: false,
    });
    setToken(data.access_token);
    return data.user;
  },

  async login({ email, password }) {
    const data = await request("/auth/login", {
      method: "POST",
      body: { email, password },
      auth: false,
    });
    setToken(data.access_token);
    return data.user;
  },

  logout() {
    setToken(null);
  },

  async me() {
    return request("/auth/me");
  },

  // --- health --------------------------------------------------------

  async checkHealth() {
    return request("/", { auth: false });
  },

  // --- chats -----------------------------------------------------------

  async listChats() {
    const chats = await request("/chats");
    return (chats || []).map((c) => ({ ...c, chatId: c.id }));
  },

  async createChat(title) {
    const chat = await request("/chats", { method: "POST", body: { title } });
    return { ...chat, chatId: chat.id };
  },

  async listMessages(chatId) {
    const msgs = await request(`/messages/${chatId}`);
    return (msgs || []).map((m) => ({ ...m, text: m.content }));
  },

  async sendMessage(query, chatId) {
    return request("/chat", { method: "POST", body: { query, chatId } });
  },
  
  async deleteChat(chatId) {
    return request(`/chats/${chatId}`, { method: "DELETE" });
  },
};