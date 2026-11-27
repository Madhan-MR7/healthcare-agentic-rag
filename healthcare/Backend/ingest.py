"""
Ingest healthcare PDFs (data/*.pdf) into Qdrant, section-aware.

Generic PDFs don't have fitgpt's clean "one exercise per title page"
structure, so instead of naive fixed-size chunking this detects real
section headers using font styling (bold + size), the same way a human
skims a document — then chunks WITHIN each section and tags every chunk
with {source, topic, section} metadata for better citations and
(optionally) topic-filtered retrieval later.

Calibrated against two real document types:
  - Academic review papers (e.g. hypertension.pdf): headers are bold but
    the SAME font size as body text (all caps is the only visual cue).
  - Patient-education booklets (e.g. heartdisease.pdf): headers are bold
    AND meaningfully larger than body text.
So a line counts as a header if it's bold AND (noticeably larger OR
ALL CAPS), short, and not a page number / footer / citation line.

"REFERENCES"-style sections are dropped entirely — a citation dump adds
no answerable knowledge and only pollutes retrieval. Pages with no real
text (blank worksheet/notes pages) naturally produce zero chunks.
"""

import os
import re
import glob
import uuid

import fitz
from sentence_transformers import SentenceTransformer
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams, PointStruct

from config import QDRANT_URL, COLLECTION_NAME, EMBED_MODEL_NAME, TOPIC_LABEL_OVERRIDES

# =====================================================
# CONFIG
# =====================================================

DATA_DIR      = "data"
CHUNK_SIZE    = 1000     # characters per chunk, within a section
CHUNK_OVERLAP = 150

# A line must be at least this much bigger than the page's body text to
# count as a header on size alone (points).
HEADER_SIZE_MARGIN = 1.5

# Section titles to drop entirely (case-insensitive exact match) — these
# contain no answerable content, just citations / blank scaffolding.
DROPPED_SECTIONS = {"references", "notes", "bibliography", "acknowledgements", "acknowledgments"}

HEADER_MAX_WORDS = 12
HEADER_MAX_CHARS = 80

# Lines that look like headers stylistically but clearly aren't
_PAGE_NUM_RE   = re.compile(r"^\d+$")
_CITATION_RE   = re.compile(r"^\d{1,3}[\.\)]\s")   # "12. Smith J..." reference list entries
_URL_RE        = re.compile(r"https?://|www\.", re.IGNORECASE)
_COPYRIGHT_RE  = re.compile(r"©|all rights reserved", re.IGNORECASE)
_HAS_LETTER_RE = re.compile(r"[A-Za-z]")
_FOOTNOTE_MARKER_RE = re.compile(r"[a-zA-Z]\d{1,2}$")  # "Jadwiga Daniluk1" — affiliation superscript

# =====================================================
# EMBEDDING MODEL
# =====================================================

print(f"Loading {EMBED_MODEL_NAME}...")
embed_model = SentenceTransformer(EMBED_MODEL_NAME)
VECTOR_SIZE = embed_model.get_sentence_embedding_dimension()
print(f"Embedding dimension = {VECTOR_SIZE}")

# =====================================================
# QDRANT
# =====================================================

client = QdrantClient(url=QDRANT_URL)

if client.collection_exists(COLLECTION_NAME):
    client.delete_collection(COLLECTION_NAME)

client.create_collection(
    collection_name=COLLECTION_NAME,
    vectors_config=VectorParams(size=VECTOR_SIZE, distance=Distance.COSINE),
)

# =====================================================
# CHUNKING (within a section)
# =====================================================

def chunk_text(text: str, size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP) -> list[str]:
    text = text.strip()
    if not text:
        return []

    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            last_break = max(text.rfind(". ", start, end), text.rfind("\n", start, end))
            if last_break > start + size // 2:
                end = last_break + 1
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start = end - overlap if end - overlap > start else end

    return chunks


# =====================================================
# LAYOUT-AWARE LINE EXTRACTION
# =====================================================

def extract_lines(doc) -> list[dict]:
    """
    Returns a flat list of {text, size, bold, page} dicts for every line
    in the document, in reading order. Font size/bold come from the
    largest span on each line.
    """
    lines = []
    for page_idx in range(len(doc)):
        d = doc[page_idx].get_text("dict")
        for block in d.get("blocks", []):
            for line in block.get("lines", []):
                spans = line.get("spans", [])
                if not spans:
                    continue
                text = "".join(s["text"] for s in spans).strip()
                if not text:
                    continue
                best_span = max(spans, key=lambda s: s["size"])
                is_bold = bool(best_span["flags"] & 16) or "bold" in best_span["font"].lower()
                lines.append({
                    "text": text,
                    "size": best_span["size"],
                    "bold": is_bold,
                    "page": page_idx + 1,
                })
    return lines


def body_font_size(lines: list[dict]) -> float:
    """Most common font size across the doc = body text size."""
    if not lines:
        return 10.0
    from collections import Counter
    sizes = Counter(round(l["size"], 1) for l in lines)
    return sizes.most_common(1)[0][0]


def is_header_line(line: dict, body_size: float) -> bool:
    text = line["text"]

    if not line["bold"]:
        return False
    if len(text) > HEADER_MAX_CHARS or len(text.split()) > HEADER_MAX_WORDS:
        return False
    if _PAGE_NUM_RE.match(text) or _CITATION_RE.match(text):
        return False
    if _URL_RE.search(text) or _COPYRIGHT_RE.search(text):
        return False
    if not _HAS_LETTER_RE.search(text):
        return False  # pure punctuation/glyph (e.g. decorative pull-quote marks)
    if _FOOTNOTE_MARKER_RE.search(text):
        return False  # author-name-with-affiliation-superscript, not a real header

    size_signal = line["size"] >= body_size + HEADER_SIZE_MARGIN
    caps_signal = text.isupper() and len(text) > 3

    return size_signal or caps_signal


# =====================================================
# BUILD SECTIONS FROM LINES
# =====================================================

def build_sections(lines: list[dict]) -> list[dict]:
    """
    Returns [{title, start_page, body}] — body is all non-header text
    between this header and the next one. Text before the first detected
    header (title, authors, abstract label, etc.) becomes a section
    titled "Introduction" so it isn't silently dropped.
    """
    if not lines:
        return []

    body_size = body_font_size(lines)

    sections = []
    current = {"title": "Introduction", "start_page": lines[0]["page"], "body_lines": []}

    for line in lines:
        if is_header_line(line, body_size):
            if current["body_lines"]:
                sections.append(current)
            current = {"title": line["text"], "start_page": line["page"], "body_lines": []}
        else:
            current["body_lines"].append(line["text"])

    if current["body_lines"]:
        sections.append(current)

    for s in sections:
        s["body"] = "\n".join(s["body_lines"])
        del s["body_lines"]

    return sections


# =====================================================
# TOPIC TAGGING
# =====================================================

def topic_from_filename(filename: str) -> str:
    stem = os.path.splitext(filename)[0]
    if stem in TOPIC_LABEL_OVERRIDES:
        return TOPIC_LABEL_OVERRIDES[stem]
    return stem.replace("_", " ").replace("-", " ").strip().title()


# =====================================================
# PER-PDF EXTRACTION
# =====================================================

def process_pdf(path: str) -> list[dict]:
    filename = os.path.basename(path)
    topic = topic_from_filename(filename)

    doc = fitz.open(path)
    lines = extract_lines(doc)
    sections = build_sections(lines)

    records = []
    for section in sections:
        if section["title"].strip().lower() in DROPPED_SECTIONS:
            print(f"  [skip] '{filename}' section '{section['title']}' (dropped list)")
            continue

        section_chunks = chunk_text(section["body"])
        for i, chunk in enumerate(section_chunks):
            records.append({
                "text": chunk,
                "source": filename,
                "topic": topic,
                "section": section["title"],
                "start_page": section["start_page"],
                "chunk_index": i,
            })

    print(f"  '{filename}' -> {len(sections)} sections detected, {len(records)} chunks "
          f"(topic: {topic})")
    for s in sections:
        marker = "  [DROPPED]" if s["title"].strip().lower() in DROPPED_SECTIONS else ""
        print(f"      p{s['start_page']:>3}  {s['title']}{marker}")

    return records


# =====================================================
# RUN INGESTION
# =====================================================

pdf_paths = sorted(glob.glob(os.path.join(DATA_DIR, "*.pdf")))

if not pdf_paths:
    raise FileNotFoundError(
        f"No PDFs found in '{DATA_DIR}/'. Add your healthcare source PDFs there first."
    )

print(f"Found {len(pdf_paths)} PDF(s): {[os.path.basename(p) for p in pdf_paths]}\n")

all_records = []
for path in pdf_paths:
    all_records.extend(process_pdf(path))
    print()

print(f"Total chunks to embed: {len(all_records)}")

points = []
for rec in all_records:
    embedding = embed_model.encode(rec["text"], normalize_embeddings=True)
    points.append(
        PointStruct(
            id=str(uuid.uuid4()),
            vector=embedding.tolist(),
            payload={
                "text": rec["text"],
                "source": rec["source"],
                "topic": rec["topic"],
                "section": rec["section"],
                "start_page": rec["start_page"],
                "chunk_index": rec["chunk_index"],
            },
        )
    )

if points:
    BATCH = 64
    for i in range(0, len(points), BATCH):
        client.upsert(collection_name=COLLECTION_NAME, points=points[i:i + BATCH])
        print(f"  Upserted {min(i + BATCH, len(points))}/{len(points)}")
    print(f"\nDone. Inserted {len(points)} chunks into '{COLLECTION_NAME}'")
else:
    print("\nWARNING: No chunks produced — check your PDFs.")