import "./Sidebar.css";

export default function Sidebar({
  chats,
  activeChatId,
  onSelectChat,
  onNewChat,
  onDeleteChat,
  user,
  onLogout,
}) {
  function handleDelete(e, chatId) {
    e.stopPropagation(); // don't also trigger onSelectChat
    if (window.confirm("Delete this conversation? This can't be undone.")) {
      onDeleteChat(chatId);
    }
  }

  return (
    <aside className="sidebar">
      <div className="sidebar-brand">
        <span className="dot" />
        HealthCare
      </div>

      <button className="new-chat-btn" onClick={onNewChat}>
        + New conversation
      </button>

      <div className="chat-list">
        {chats.map((chat) => (
          <div
            key={chat.chatId}
            className={`chat-list-item ${chat.chatId === activeChatId ? "active" : ""}`}
            onClick={() => onSelectChat(chat.chatId)}
          >
            <span className="chat-list-item-title">{chat.title || "Untitled chat"}</span>
            <button
              className="chat-list-item-delete"
              onClick={(e) => handleDelete(e, chat.chatId)}
              aria-label="Delete conversation"
              title="Delete conversation"
            >
              <svg viewBox="0 0 24 24" fill="none" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M3 6h18" />
                <path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6" />
                <line x1="10" y1="11" x2="10" y2="17" />
                <line x1="14" y1="11" x2="14" y2="17" />
              </svg>
            </button>
          </div>
        ))}
      </div>

      {user && (
        <div className="sidebar-user">
          <div className="sidebar-user-info">
            <span className="sidebar-user-name">{user.name || user.email}</span>
            {user.name && <span className="sidebar-user-email">{user.email}</span>}
          </div>
          <button className="sidebar-logout-btn" onClick={onLogout}>
            Log out
          </button>
        </div>
      )}

      <div className="sidebar-footer">
        General health information only. Not a substitute for
        professional medical advice or emergency care.
      </div>
    </aside>
  );
}
