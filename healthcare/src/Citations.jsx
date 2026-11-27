export default function Citations({ source, citations }) {
  if (!citations || citations.length === 0) return null;

  return (
    <div className="citations">
      {citations.map((c, i) =>
        source === "web" ? (
          <div className="citation-item" key={i}>
            <span className="src">{c.domain}</span>
            <a href={c.link} target="_blank" rel="noreferrer">
              {c.title}
            </a>
          </div>
        ) : (
          <div className="citation-item" key={i}>
            <span className="src">{c.source}</span>
            <span>chunk #{c.chunk_index}</span>
          </div>
        )
      )}
    </div>
  );
}
