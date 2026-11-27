import ProvenanceTrace from "./ProvenanceTrace.jsx";
import Citations from "./Citations.jsx";
import ImageStrip from "./ImageStrip.jsx";

// The backend's Gemini answers use markdown-style **bold** and bullet
// lines (see rag_core.py's system prompts). This is a small, deliberately
// limited renderer — bold + line breaks only — not a full markdown
// parser, to avoid pulling in a dependency for two syntax rules.
function renderFormattedText(text) {
  if (!text) return null;
  const lines = text.split("\n");
  return lines.map((line, i) => {
    const parts = line.split(/(\*\*[^*]+\*\*)/g).map((part, j) => {
      if (part.startsWith("**") && part.endsWith("**")) {
        return <strong key={j}>{part.slice(2, -2)}</strong>;
      }
      return part;
    });
    return (
      <span key={i}>
        {parts}
        {i < lines.length - 1 && <br />}
      </span>
    );
  });
}

export default function ChatMessage({ role, text, source, confidence, citations, images, pending }) {
  return (
    <div className={`msg-row ${role}`}>
      <div className="msg-bubble">
        {pending ? (
          <span className="typing">
            <span />
            <span />
            <span />
          </span>
        ) : (
          renderFormattedText(text)
        )}
      </div>

      {role === "assistant" && !pending && source && source !== "none" && source !== "error" && (
        <>
          <ProvenanceTrace source={source} confidence={confidence} />
          <ImageStrip images={images} />
          <Citations source={source} citations={citations} />
        </>
      )}
    </div>
  );
}
