import os
from dotenv import load_dotenv

load_dotenv()

# =====================================================
# API KEYS
# =====================================================

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SERPAPI_KEY    = os.getenv("SERPAPI_KEY")

# =====================================================
# QDRANT
# =====================================================

QDRANT_URL      = os.getenv("QDRANT_URL", "http://localhost:6333")
COLLECTION_NAME = "healthcare_kb"

# =====================================================
# MONGO (optional — flip to False for a stateless / no-DB run)
# =====================================================

MONGO_ENABLED = True
MONGO_URI     = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = "healthcare_rag"

# =====================================================
# AUTH / JWT
# =====================================================

# Generate a real one with: python -c "import secrets; print(secrets.token_hex(32))"
# and put it in .env as JWT_SECRET=<the output> — never commit a real
# secret to source control, and never ship the dev fallback below.
JWT_SECRET          = os.getenv("JWT_SECRET", "dev-insecure-secret-change-me")
JWT_ALGORITHM        = "HS256"
JWT_EXPIRE_MINUTES   = 60 * 24 * 7  # 7 days

if JWT_SECRET == "dev-insecure-secret-change-me":
    print(
        "WARNING: JWT_SECRET is not set in .env — using an insecure default. "
        "Tokens signed with this are not safe for real use."
    )

# =====================================================
# MODELS  (same as fitgpt)
# =====================================================

EMBED_MODEL_NAME     = "BAAI/bge-m3"
RERANKER_MODEL_NAME  = "BAAI/bge-reranker-v2-m3"
GEMINI_MODEL         = "gemini-2.5-flash"

# =====================================================
# RETRIEVAL
# =====================================================

DENSE_TOP_K  = 15
SPARSE_TOP_K = 15
TOP_N        = 5   # how many chunks to feed the LLM as context

# Sigmoid-scaled cross-encoder relevance floor (0..1). Below this, the
# knowledge base is considered "not confident enough" and the agent
# falls back to a live web search instead of answering from the KB.
# Same mechanism fitgpt used to drop bad candidates — here the drop
# triggers a fallback instead of an empty result.
RELEVANCE_SCORE_THRESHOLD = 0.35

# Healthcare content benefits from a stricter floor than a fitness
# exercise lookup: a wrong exercise match is a minor inconvenience,
# a wrong medical KB match presented as confident fact is not. Tune
# this against your own corpus (print scores for known-relevant vs
# known-irrelevant queries and set it between the two clusters) —
# 0.35 is a conservative starting point, not a validated number.

# =====================================================
# WEB SEARCH FALLBACK (SerpAPI, general web search)
# =====================================================

SERPAPI_ENGINE       = "google"
SERPAPI_NUM_RESULTS  = 5
SERPAPI_IMAGE_NUM_RESULTS = 3

# Prefer higher-trust health sources when they appear in results.
# This does not restrict the search — it only affects how results
# are prioritized when building context for generation.
TRUSTED_HEALTH_DOMAINS = [
    "who.int", "cdc.gov", "nih.gov", "ncbi.nlm.nih.gov", "mayoclinic.org",
    "medlineplus.gov", "nhs.uk", "clevelandclinic.org", "hopkinsmedicine.org",
    "heartandstroke.ca", "escardio.org", "heart.org",
]

# =====================================================
# TOPIC LABELS
# =====================================================

# ingest.py tags every chunk with a topic derived from its filename
# (e.g. "heartdisease.pdf" -> "Heartdisease"). Add nicer display names
# here for any filename stem you're using — anything not listed falls
# back to a simple title-cased version of the filename automatically,
# so you don't have to keep this in sync with every file you add.
TOPIC_LABEL_OVERRIDES = {
    "heartdisease": "Heart Disease",
    "hypertension": "Hypertension",
    "diabetes": "Diabetes",
    "nutrition": "Nutrition",
}