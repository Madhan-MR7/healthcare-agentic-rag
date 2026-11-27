import re
import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Filter, FieldCondition, MatchText, ScoredPoint
from sentence_transformers import SentenceTransformer, CrossEncoder

from google import genai
from google.genai import types

import config
from web_search import web_search, image_search

# =====================================================
# MODELS + CLIENTS  (loaded once at import time, same as fitgpt)
# =====================================================

print(f"Loading {config.EMBED_MODEL_NAME}...")
embedder = SentenceTransformer(config.EMBED_MODEL_NAME)

print(f"Loading reranker ({config.RERANKER_MODEL_NAME})...")
reranker = CrossEncoder(config.RERANKER_MODEL_NAME)

qdrant = QdrantClient(url=config.QDRANT_URL)
gemini_client = genai.Client(api_key=config.GEMINI_API_KEY)


# =====================================================
# HYBRID RETRIEVAL + RERANK  (same pattern as fitgpt's hybrid_retrieve)
# =====================================================

def hybrid_retrieve(query: str, top_n: int = config.TOP_N) -> list[dict]:
    """
    Returns up to `top_n` chunk payloads that scored at or above
    RELEVANCE_SCORE_THRESHOLD, each with its reranked confidence score
    attached as payload["_score"]. Empty list means "KB not confident
    enough" — the caller should fall back to web search.
    """
    query_vector = embedder.encode(query, normalize_embeddings=True).tolist()

    dense_result = qdrant.query_points(
        collection_name=config.COLLECTION_NAME,
        query=query_vector,
        limit=config.DENSE_TOP_K,
        with_payload=True,
    )
    dense_hits: list[ScoredPoint] = dense_result.points

    keyword_hits_raw = []
    try:
        scroll_result = qdrant.scroll(
            collection_name=config.COLLECTION_NAME,
            scroll_filter=Filter(must=[FieldCondition(key="text", match=MatchText(text=query))]),
            limit=config.SPARSE_TOP_K,
            with_payload=True,
            with_vectors=False,
        )
        keyword_hits_raw = scroll_result[0]
    except Exception as e:
        print(f"[Retrieve] keyword search error: {e}")

    seen = {}
    for hit in dense_hits:
        seen[str(hit.id)] = hit
    for point in keyword_hits_raw:
        if str(point.id) not in seen:
            seen[str(point.id)] = point

    candidates = list(seen.values())
    if not candidates:
        print("[Retrieve] No candidates found in Qdrant.")
        return []

    pairs = [(query, c.payload.get("text", "")) for c in candidates]
    raw_scores = reranker.predict(pairs)
    scores = 1 / (1 + np.exp(-np.array(raw_scores)))  # sigmoid -> 0..1

    ranked = sorted(zip(scores, candidates), key=lambda x: x[0], reverse=True)
    before = len(ranked)
    ranked = [r for r in ranked if r[0] >= config.RELEVANCE_SCORE_THRESHOLD]

    results = []
    for score, item in ranked[:top_n]:
        payload = dict(item.payload)
        payload["_score"] = float(score)
        results.append(payload)

    print(f"[Retrieve] query='{query}' candidates={before}, "
          f"kept-after-threshold={len(ranked)}, returning top {len(results)}")

    return results


# =====================================================
# COMPOUND QUERY SPLITTING
# =====================================================

_COMPOUND_SPLIT_PATTERN = re.compile(
    r"\s+(?:and|,)\s+(?:also\s+)?(?:give me\s+|what are\s+|tell me\s+)?",
    re.IGNORECASE,
)


def _split_compound_query(query: str) -> list[str]:
    """
    Splits queries like 'causes of heart attack and prevention measures'
    into ['causes of heart attack', 'prevention measures'] so each
    sub-intent gets its own retrieval pass instead of competing for the
    same top_n slots under one blended rerank score.

    Without this, a single reranked pass over the whole compound string
    tends to favor whichever sub-topic has stronger lexical overlap with
    the query — e.g. "causes" content out-scoring "prevention" content —
    so prevention chunks can get silently cut from the top_n slice even
    though they exist in the KB and would score fine on their own.

    Falls back to the original single query if splitting doesn't look
    meaningful (no "and"/"," present, or a fragment too short to search
    on usefully).
    """
    parts = [p.strip() for p in _COMPOUND_SPLIT_PATTERN.split(query) if p.strip()]
    parts = [p for p in parts if len(p.split()) >= 2]
    if len(parts) < 2:
        return [query]
    return parts


def _retrieve_for_query(query: str) -> list[dict]:
    """
    Runs retrieval for a (possibly compound) query. Splits into
    sub-queries when the question has multiple distinct asks, retrieves
    each independently, and merges unique chunks — guaranteeing every
    sub-intent gets representation instead of one blended rerank
    deciding everything.
    """
    sub_queries = _split_compound_query(query)

    if len(sub_queries) == 1:
        return hybrid_retrieve(query)

    seen_ids = set()
    chunks = []
    per_subquery_n = max(3, config.TOP_N // len(sub_queries))
    for sq in sub_queries:
        sub_chunks = hybrid_retrieve(sq, top_n=per_subquery_n)
        for c in sub_chunks:
            key = (c["source"], c["chunk_index"])
            if key not in seen_ids:
                seen_ids.add(key)
                chunks.append(c)

    return chunks


# =====================================================
# SHARED SAFETY SYSTEM PROMPT
# =====================================================

SAFETY_RULES = """
You are a healthcare information assistant. You provide general,
educational health information — you do NOT diagnose, prescribe, or
replace a licensed clinician.

Rules you must always follow:
- Never state a diagnosis for the user's own symptoms; describe
  possibilities and recommend professional evaluation instead.
- Do not give specific drug dosages, dosing schedules, or drug
  combinations. Direct the user to a pharmacist or doctor for that.
- If the query describes a possible medical emergency (e.g. chest pain,
  difficulty breathing, stroke symptoms, suicidal ideation, severe
  bleeding), lead with a clear recommendation to seek emergency care or
  call local emergency services, before anything else.
- Base your answer strictly on the provided context. Do not invent facts,
  statistics, or study results not present in the context.
- Keep the tone calm, clear, and non-alarmist.
- End with a brief reminder that this is general information, not a
  substitute for professional medical advice.
"""


def _generate(system_prompt: str, user_message: str) -> str:
    messages = [types.Content(role="user", parts=[types.Part(text=user_message)])]
    gemini_config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        thinking_config=types.ThinkingConfig(thinking_budget=0),
    )
    response = gemini_client.models.generate_content(
        model=config.GEMINI_MODEL,
        contents=messages,
        config=gemini_config,
    )
    parts = response.candidates[0].content.parts
    return "\n".join(p.text for p in parts if getattr(p, "text", None)).strip()


def _safe_image_search(query: str) -> list[dict]:
    """
    Images are a supplementary/visual add-on, not something the answer's
    correctness depends on — so a SerpAPI image failure should never
    break the whole /chat response. Swallow errors here and return [].
    """
    try:
        return image_search(query)
    except Exception as e:
        print(f"[Agent] image_search failed for '{query}': {e}")
        return []


# Phrases Gemini tends to use when the retrieved KB context is topically
# related but doesn't actually contain the specific fact asked for (e.g.
# a diabetes-medication chunk scoring above threshold for a "diabetes
# medication recalls" query, even though recalls aren't in it). A high
# rerank score only means "this chunk is about the same general topic,"
# not "this chunk answers the question" — so the threshold alone can't
# catch this; we check what the LLM actually said after trying.
_KB_REFUSAL_PATTERNS = [
    r"does not contain (any )?information",
    r"do(es)? not (mention|cover|discuss|include)",
    r"context does not (provide|contain|include)",
    r"(no|not) (specific )?information (is )?(available|provided) (in|about)",
    r"cannot (answer|find|provide)",
    r"i (cannot|can't|couldn't) (answer|find)",
    r"the (provided )?(text|document|context) does not",
]
_KB_REFUSAL_RE = re.compile("|".join(_KB_REFUSAL_PATTERNS), re.IGNORECASE)


def _is_kb_refusal(answer_text: str) -> bool:
    """
    True if the KB-path answer is effectively "I don't have this" rather
    than a real answer — signals the caller should retry via web search
    instead of returning the refusal as final.
    """
    return bool(_KB_REFUSAL_RE.search(answer_text))


# =====================================================
# PATH A — ANSWER FROM KNOWLEDGE BASE
# =====================================================

def generate_answer_from_kb(query: str, chunks: list[dict]) -> dict:
    context = "\n\n---\n\n".join(
        f"[Source: {c['source']}, chunk {c['chunk_index']}]\n{c['text']}" for c in chunks
    )

    system_prompt = SAFETY_RULES + """
Answer the user's question using ONLY the CONTEXT below, which comes
from a vetted internal healthcare knowledge base. If the context does
not fully answer the question, say what it does cover and what it
doesn't — do not fill gaps with outside knowledge.
"""
    user_message = f"CONTEXT:\n{context}\n\nQUESTION: {query}"
    answer_text = _generate(system_prompt, user_message)

    return {
        "answer": answer_text,
        "source": "knowledge_base",
        "confidence": max(c["_score"] for c in chunks),
        "citations": [{"source": c["source"], "chunk_index": c["chunk_index"]} for c in chunks],
        "images": _safe_image_search(query),
    }


# =====================================================
# PATH B — ANSWER FROM WEB SEARCH FALLBACK
# =====================================================

def generate_answer_from_web(query: str, results: list[dict]) -> dict:
    # Only fetch images when at least one result came from a trusted
    # health domain — a genuinely off-topic query (weather, trivia,
    # small talk that slipped past the greeting patterns) won't surface
    # health-authority domains, so this doubles as a relevance filter
    # without needing to keyword-match every possible off-topic phrase.
    has_health_signal = any(
        any(d in r.get("source_domain", "") for d in config.TRUSTED_HEALTH_DOMAINS)
        for r in results
    )
    images = _safe_image_search(query) if has_health_signal else []

    if not results:
        return {
            "answer": (
                "I couldn't find this in the knowledge base, and the web search "
                "fallback didn't return usable results either. Please try "
                "rephrasing your question, or consult a healthcare professional."
            ),
            "source": "none",
            "confidence": 0.0,
            "citations": [],
            "images": images,
        }

    context = "\n\n---\n\n".join(
        f"[{r['source_domain']}] {r['title']}\n{r['snippet']}" for r in results
    )

    system_prompt = SAFETY_RULES + """
The internal knowledge base did not have enough relevant information for
this question, so you are answering from live web search results instead.
Use ONLY the CONTEXT below. Prefer information from recognized health
authorities (WHO, CDC, NIH, Mayo Clinic, NHS, etc.) when sources
disagree, and note if you're relying on a less authoritative source.
Make clear in your answer that this came from a web search, not the
internal knowledge base.
"""
    user_message = f"CONTEXT:\n{context}\n\nQUESTION: {query}"
    answer_text = _generate(system_prompt, user_message)

    return {
        "answer": answer_text,
        "source": "web",
        "confidence": None,
        "citations": [{"title": r["title"], "link": r["link"], "domain": r["source_domain"]} for r in results],
        "images": images,
    }


# =====================================================
# TOP-LEVEL AGENTIC ENTRYPOINT
# =====================================================

def answer_query(query: str) -> dict:
    """
    The agentic decision point: try the KB first; only pay for a web
    search when the KB genuinely doesn't have confident coverage.
    Compound questions (e.g. "causes and prevention") are split into
    sub-queries for retrieval so each sub-intent gets representation.

    A high rerank score means "this chunk is topically related," not
    necessarily "this chunk answers the question" — so even when KB
    retrieval clears the threshold, the generated answer is checked for
    refusal language ("does not contain information about...") and, if
    found, the agent falls back to web search instead of returning the
    refusal as final.
    """
    chunks = _retrieve_for_query(query)

    if chunks:
        kb_result = generate_answer_from_kb(query, chunks)
        if not _is_kb_refusal(kb_result["answer"]):
            return kb_result
        print(f"[Agent] KB context for '{query}' was topically related but "
              f"didn't answer the question — falling back to web search.")

    else:
        print(f"[Agent] KB confidence below threshold for '{query}' — falling back to web search.")

    results = web_search(query)
    return generate_answer_from_web(query, results)