export default function ProvenanceTrace({ source, confidence, citations }) {
  if (source === "web") {
    return (
      <div className="provenance">
        <div className="provenance-row">
          <span className="provenance-label">knowledge base</span>
          <div className="provenance-track">
            <div className="provenance-fill kb" style={{ width: "18%", opacity: 0.35 }} />
          </div>
          <span className="provenance-value" style={{ color: "var(--ink-faint)" }}>
            low
          </span>
        </div>
        <div className="provenance-badge web">
          <span className="dot" />
          fell back to live web search
        </div>
      </div>
    );
  }

  if (source === "knowledge_base") {
    const pct = Math.round((confidence ?? 0) * 100);
    return (
      <div className="provenance">
        <div className="provenance-row">
          <span className="provenance-label">knowledge base</span>
          <div className="provenance-track">
            <div className="provenance-fill kb" style={{ width: `${pct}%` }} />
          </div>
          <span className="provenance-value">{pct}%</span>
        </div>
        <div className="provenance-badge kb">
          <span className="dot" />
          answered from knowledge base
        </div>
      </div>
    );
  }

  return null;
}
