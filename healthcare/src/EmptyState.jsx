const SUGGESTIONS = [
  "What are early symptoms of type 2 diabetes?",
  "How is seasonal flu different from a cold?",
  "What's a normal resting heart rate for adults?",
  "What does a high LDL cholesterol reading mean?",
];

export default function EmptyState({ onPick }) {
  return (
    <div className="empty-state">
      <h2>Ask a health question</h2>
      <p>
        Answers are checked against a vetted knowledge base first; if
        confidence is low, a live web search fills the gap — either way,
        you'll see exactly where the answer came from.
      </p>
      <div>
        {SUGGESTIONS.map((s) => (
          <span key={s} className="suggestion-chip" onClick={() => onPick(s)}>
            {s}
          </span>
        ))}
      </div>
    </div>
  );
}
