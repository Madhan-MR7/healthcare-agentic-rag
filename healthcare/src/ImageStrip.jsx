import "./ImageStrip.css";

/**
 * ImageStrip — a row of thumbnail images from SerpAPI's image_search,
 * shown under an assistant message (KB or web-sourced) as supplementary
 * visual context. Purely illustrative — these images are not part of
 * what grounded the LLM's answer, so keep this visually secondary to
 * the ProvenanceTrace/Citations block, not competing with it.
 *
 * Expects `images` as an array of
 *   { title, image_url, thumbnail_url, source, link }
 * (see web_search.py's image_search()). Renders nothing if empty.
 */
export default function ImageStrip({ images }) {
  if (!images || images.length === 0) return null;

  return (
    <div className="image-strip" role="group" aria-label="Related images">
      {images.map((img, i) => (
        <a
          key={img.link || img.image_url || i}
          className="image-strip-item"
          href={img.link || img.image_url}
          target="_blank"
          rel="noopener noreferrer"
          title={img.title}
        >
          <img
            src={img.thumbnail_url || img.image_url}
            alt={img.title || "Related image"}
            loading="lazy"
          />
          {img.source && <span className="image-strip-source">{img.source}</span>}
        </a>
      ))}
    </div>
  );
}
