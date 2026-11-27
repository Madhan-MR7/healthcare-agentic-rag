import re

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import auth
import config
import mongo_db
from auth_routes import router as auth_router
from rag_core import answer_query

app = FastAPI(title="Healthcare Agentic RAG API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# /auth/signup, /auth/login, /auth/me all live in auth_routes.py
app.include_router(auth_router)

# =====================================================
# OFF-TOPIC / GREETING SHORT-CIRCUIT (same idea as fitgpt)
# =====================================================

GREETING_PATTERNS = [
    r"^\s*(hi+|hii+|hey+|hello+|yo|sup|hola)\b.*$",
    r"^\s*(good\s*(morning|afternoon|evening|night))\b.*$",
    r"^\s*(bye|goodbye|see\s*ya|cya)\b.*$",
    r"^\s*(who\s*are\s*you|what\s*can\s*you\s*do|help)\s*[!.?]*\s*$",
    r"^\s*(how\s*are\s*you|what'?s\s*up|how'?s\s*it\s*going|ok(ay)?|cool|nice|great)\s*[!.?]*\s*$",
]

# Thanks/closing phrases get their own looser pattern, since these tend
# to come with trailing padding ("thank you so much", "thanks a lot!")
# that the exact-match patterns above miss — and a missed match here
# means the query falls through to the full RAG pipeline (including an
# image search) for what is really just a courtesy close.
THANKS_PATTERN = r"^\s*(thanks?|thank\s*you|ty|thx)\b.*$"

OFF_TOPIC_RESPONSE = (
    "Hi! I'm a healthcare information assistant — ask me about conditions, "
    "symptoms (in general terms), treatments, or wellness topics, and I'll "
    "answer from our knowledge base or a live web search if needed. This "
    "isn't a substitute for professional medical advice."
)

THANKS_RESPONSE = (
    "You're welcome! Let me know if you have any other health questions."
)


def is_greeting(query: str) -> bool:
    lower = query.lower().strip()
    if not lower:
        return True
    return any(re.match(p, lower) for p in GREETING_PATTERNS)


def is_thanks(query: str) -> bool:
    lower = query.lower().strip()
    return bool(re.match(THANKS_PATTERN, lower))


# =====================================================
# REQUEST / RESPONSE MODELS
# =====================================================

class ChatRequest(BaseModel):
    query: str
    chatId: str
    # userId is NOT accepted from the client anymore — it comes from the
    # JWT via auth.get_current_user, so a user can't impersonate someone
    # else by editing the request body.


class CreateChatRequest(BaseModel):
    title: str = "New Chat"


# =====================================================
# CHAT ENDPOINT
# =====================================================

@app.post("/chat")
async def chat(request: ChatRequest, current_user: dict = Depends(auth.get_current_user)):
    user_id = current_user["id"]
    query = request.query.strip()

    if not mongo_db.chat_belongs_to_user(request.chatId, user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")

    if not query:
        return {"answer": "Please enter a question.", "source": "none", "images": []}

    mongo_db.add_message(request.chatId, role="user", content=query)

    if is_greeting(query) or is_thanks(query):
        answer = THANKS_RESPONSE if is_thanks(query) else OFF_TOPIC_RESPONSE
        result = {"answer": answer, "source": "none", "images": []}
        mongo_db.add_message(
            request.chatId,
            role="assistant",
            content=result["answer"],
            source=result["source"],
            images=result.get("images"),
        )
        return result

    try:
        result = answer_query(query)
    except Exception as e:
        result = {"answer": f"Something went wrong: {str(e)[:300]}", "source": "error", "images": []}

    mongo_db.add_message(
        request.chatId,
        role="assistant",
        content=result.get("answer", ""),
        source=result.get("source"),
        confidence=result.get("confidence"),
        citations=result.get("citations"),
        images=result.get("images"),
    )
    return result


# =====================================================
# CHAT MANAGEMENT
# =====================================================

@app.post("/chats")
def create_chat(request: CreateChatRequest, current_user: dict = Depends(auth.get_current_user)):
    return mongo_db.create_chat(current_user["id"], request.title)


@app.get("/chats")
def get_chats(current_user: dict = Depends(auth.get_current_user)):
    return mongo_db.list_chats(current_user["id"])


@app.delete("/chats/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(chat_id: str, current_user: dict = Depends(auth.get_current_user)):
    if not mongo_db.chat_belongs_to_user(chat_id, current_user["id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    mongo_db.delete_chat(chat_id)
    return None


@app.get("/messages/{chat_id}")
def get_messages(chat_id: str, current_user: dict = Depends(auth.get_current_user)):
    if not mongo_db.chat_belongs_to_user(chat_id, current_user["id"]):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found")
    return mongo_db.list_messages(chat_id)


# =====================================================
# HEALTH CHECK
# =====================================================

@app.get("/")
def root():
    return {"status": "running", "service": "Healthcare Agentic RAG API"}


@app.get("/test-db")
def test_db():
    try:
        mongo_db.client.admin.command("ping")
        return {"message": "MongoDB connected successfully"}
    except Exception as e:
        return {"error": str(e)}