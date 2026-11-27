import { useEffect, useRef, useState } from "react";
import { api, AuthError } from "./api.js";
import AuthScreen from "./AuthScreen.jsx";
import Sidebar from "./Sidebar.jsx";
import ChatMessage from "./ChatMessage.jsx";
import Composer from "./Composer.jsx";
import EmptyState from "./EmptyState.jsx";
import EmergencyBanner from "./EmergencyBanner.jsx";
import { isPossibleEmergency } from "./emergencyDetector.js";

// Backend stores assistant turns as {role, answer, source, confidence,
// citations} (see main.py's add_message(**result)) and user turns as
// {role, text}. The UI always renders off a "text" field, so normalize
// history loaded from the backend into that shape.
function normalizeStoredMessage(m) {
  if (m.role === "assistant" && m.text === undefined && m.answer !== undefined) {
    return { ...m, text: m.answer };
  }
  return m;
}

export default function App() {
  // --- auth/session state ---------------------------------------------
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(true);

  // --- chat state (unchanged from before) ------------------------------
  const [connected, setConnected] = useState(null); // null = checking, true/false after
  const [chats, setChats] = useState([]);
  const [activeChatId, setActiveChatId] = useState(null);
  const [messages, setMessages] = useState([]);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [showEmergency, setShowEmergency] = useState(false);
  const threadRef = useRef(null);

  // On load: if a token is already stored, validate it against
  // GET /auth/me before trusting it (it could be stale — user deleted,
  // secret rotated, token expired). Only once this resolves do we know
  // whether to show AuthScreen or the chat UI.
  useEffect(() => {
    async function restoreSession() {
      if (!api.getToken()) {
        setCheckingSession(false);
        return;
      }
      try {
        const currentUser = await api.me();
        setUser(currentUser);
      } catch {
        setUser(null);
      } finally {
        setCheckingSession(false);
      }
    }
    restoreSession();
  }, []);

  // Check backend connectivity, load chat list — only once signed in,
  // since /chats now requires a token and would otherwise 401 on first
  // paint for a signed-out visitor.
  useEffect(() => {
    if (!user) return;

    api
      .checkHealth()
      .then(() => setConnected(true))
      .catch(() => setConnected(false));

    api
      .listChats()
      .then((list) => {
        setChats(list || []);
        if (list && list.length > 0) {
          setActiveChatId(list[0].chatId);
        }
      })
      .catch((err) => {
        if (err instanceof AuthError) handleLogout();
      });
  }, [user]);

  // Load messages when active chat changes
  useEffect(() => {
    if (!activeChatId) {
      setMessages([]);
      return;
    }
    api
      .listMessages(activeChatId)
      .then((msgs) => setMessages((msgs || []).map(normalizeStoredMessage)))
      .catch((err) => {
        if (err instanceof AuthError) handleLogout();
        setMessages([]);
      });
  }, [activeChatId]);

  // Auto-scroll to bottom on new messages
  useEffect(() => {
    if (threadRef.current) {
      threadRef.current.scrollTop = threadRef.current.scrollHeight;
    }
  }, [messages, sending]);

  function handleAuthenticated(authedUser) {
    setUser(authedUser);
  }

  function handleLogout() {
    api.logout();
    setUser(null);
    setChats([]);
    setActiveChatId(null);
    setMessages([]);
  }

  const handleNewChat = async () => {
    try {
      const chat = await api.createChat("New chat");
      setChats((prev) => [chat, ...prev]);
      setActiveChatId(chat.chatId);
      setMessages([]);
    } catch (err) {
      if (err instanceof AuthError) return handleLogout();
      // No backend available — fall back to a local-only chat id
      const localId = crypto.randomUUID();
      setChats((prev) => [{ chatId: localId, title: "New chat" }, ...prev]);
      setActiveChatId(localId);
      setMessages([]);
    }
  };

  const handleSend = async (textOverride) => {
    const text = (textOverride ?? draft).trim();
    if (!text || sending) return;

    setShowEmergency(isPossibleEmergency(text));

    let chatId = activeChatId;
    if (!chatId) {
      chatId = crypto.randomUUID();
      setChats((prev) => [{ chatId, title: text.slice(0, 40) }, ...prev]);
      setActiveChatId(chatId);
    }

    setDraft("");
    setMessages((prev) => [...prev, { role: "user", text }]);
    setSending(true);

    try {
      const result = await api.sendMessage(text, chatId);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: result.answer,
          source: result.source,
          confidence: result.confidence,
          citations: result.citations,
          images: result.images,   // add this line
        },
      ]);
    } catch (err) {
      if (err instanceof AuthError) return handleLogout();
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Couldn't reach the backend (${err.message}). Make sure the API is running and VITE_API_BASE_URL is correct.`,
          source: "error",
        },
      ]);
    } finally {
      setSending(false);
    }
  };
  const handleDeleteChat = async (chatId) => {
    try {
      await api.deleteChat(chatId);
    } catch (err) {
      if (err instanceof AuthError) return handleLogout();
      // best-effort: still remove it locally even if the backend call failed
    }
    setChats((prev) => prev.filter((c) => c.chatId !== chatId));
    if (activeChatId === chatId) {
      setActiveChatId(null);
      setMessages([]);
    }
  };

  // --- render ---------------------------------------------------------

  if (checkingSession) {
    return <div className="app-loading" aria-busy="true" />;
  }

  if (!user) {
    return <AuthScreen onAuthenticated={handleAuthenticated} />;
  }

  return (
    <div className="app-shell">
      <Sidebar
        chats={chats}
        activeChatId={activeChatId}
        onSelectChat={setActiveChatId}
        onNewChat={handleNewChat}
        onDeleteChat={handleDeleteChat}
        user={user}
        onLogout={handleLogout}
      />

      <div className="main-column">
        <div className="topbar">
          <div>
            <h1>Health Assistant</h1>
            <div className="subtitle">Knowledge base + live web fallback</div>
          </div>
          {connected !== null && (
            <div className={`connection-pill ${connected ? "online" : "offline"}`}>
              <span className="dot" />
              {connected ? "backend connected" : "backend unreachable"}
            </div>
          )}
        </div>

        <div className="thread" ref={threadRef}>
          {messages.length === 0 ? (
            <EmptyState onPick={(s) => handleSend(s)} />
          ) : (
            <div className="thread-inner">
              {showEmergency && <EmergencyBanner />}
              {messages.map((m, i) => (
                <ChatMessage key={i} {...m} />
              ))}
              {sending && <ChatMessage role="assistant" pending />}
            </div>
          )}
        </div>

        <Composer value={draft} onChange={setDraft} onSend={() => handleSend()} disabled={sending} />
      </div>
    </div>
  );
}
