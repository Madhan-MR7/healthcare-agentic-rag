"""
General web search fallback via SerpAPI — used when the Qdrant knowledge
base returns nothing above RELEVANCE_SCORE_THRESHOLD.

This is a different SerpAPI call than fitgpt's `search_exercise_image`
(which hit the google_images engine). Here we hit the plain `google`
engine to get organic text results to ground the LLM's answer.

image_search() below DOES use the google_images engine (same engine
fitgpt used) — but is called on every query now, not just as a fallback,
since illustrative images are useful alongside both KB and web answers.
"""

import httpx

from config import (
    SERPAPI_KEY,
    SERPAPI_ENGINE,
    SERPAPI_NUM_RESULTS,
    SERPAPI_IMAGE_NUM_RESULTS,
    TRUSTED_HEALTH_DOMAINS,
)


def web_search(query: str, num_results: int = SERPAPI_NUM_RESULTS) -> list[dict]:
    """
    Returns a list of {title, snippet, link, source_domain} dicts,
    trusted health domains sorted first.
    """
    if not SERPAPI_KEY:
        print("[WebSearch] SERPAPI_KEY not set, skipping.")
        return []

    params = {
        "engine": SERPAPI_ENGINE,
        "q": query,
        "api_key": SERPAPI_KEY,
        "num": num_results,
        "safe": "active",
    }

    try:
        response = httpx.get("https://serpapi.com/search", params=params, timeout=30.0)
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        print(f"[WebSearch] Error: {e}")
        return []

    results = []
    for item in data.get("organic_results", [])[:num_results]:
        link = item.get("link", "")
        domain = link.split("/")[2] if "//" in link else link
        results.append({
            "title": item.get("title", ""),
            "snippet": item.get("snippet", ""),
            "link": link,
            "source_domain": domain,
        })

    # Prefer trusted health sources at the top of context, without
    # dropping the rest — they still provide useful grounding.
    def trust_rank(r):
        return 0 if any(d in r["source_domain"] for d in TRUSTED_HEALTH_DOMAINS) else 1

    results.sort(key=trust_rank)

    print(f"[WebSearch] '{query}' -> {len(results)} results "
          f"({sum(1 for r in results if trust_rank(r) == 0)} from trusted domains)")

    return results


def image_search(query: str, num_results: int = SERPAPI_IMAGE_NUM_RESULTS) -> list[dict]:
    """
    Returns a list of {title, image_url, thumbnail_url, source, link}
    dicts from SerpAPI's google_images engine. Called on every answer
    (KB or web) to give the user illustrative images alongside the text
    answer — not itself used to ground the LLM's generation, purely
    visual/supplementary.

    Safe-search is forced "active" throughout — this is a healthcare
    app, so image results should stay clinical/educational rather than
    pulling in graphic medical imagery by accident.
    """
    if not SERPAPI_KEY:
        print("[ImageSearch] SERPAPI_KEY not set, skipping.")
        return []

    params = {
        "engine": "google_images",
        "q": query,
        "api_key": SERPAPI_KEY,
        "safe": "active",
    }

    try:
        response = httpx.get("https://serpapi.com/search", params=params, timeout=30.0)
        response.raise_for_status()
        data = response.json()
    except Exception as e:
        print(f"[ImageSearch] Error: {e}")
        return []

    results = []
    for item in data.get("images_results", [])[:num_results]:
        image_url = item.get("original") or item.get("thumbnail")
        if not image_url:
            continue
        results.append({
            "title": item.get("title", ""),
            "image_url": image_url,
            "thumbnail_url": item.get("thumbnail", image_url),
            "source": item.get("source", ""),
            "link": item.get("link", ""),
        })

    print(f"[ImageSearch] '{query}' -> {len(results)} images")

    return results