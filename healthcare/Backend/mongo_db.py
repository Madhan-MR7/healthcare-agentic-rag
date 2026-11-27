"""
mongo_db.py — MongoDB persistence layer.

MongoDB is now mandatory (not optional): once login exists, chat history
has to belong to *someone*, so there's no coherent "run without a
database" mode anymore.

Collections:
  users     — {_id, email (unique), password_hash, name, created_at}
  chats     — {_id, user_id, title, created_at}
  messages  — {_id, chat_id, role, content, source, confidence, citations, images, created_at}
"""

from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from bson.errors import InvalidId
from pymongo import ASCENDING, MongoClient
from pymongo.errors import DuplicateKeyError

import config

client = MongoClient(config.MONGO_URI)
db = client[config.MONGO_DB_NAME]

users_col = db["users"]
chats_col = db["chats"]
messages_col = db["messages"]

# Unique index on email — enforced at the DB layer so a race between two
# concurrent signups can't both succeed.
users_col.create_index([("email", ASCENDING)], unique=True)
chats_col.create_index([("user_id", ASCENDING)])
messages_col.create_index([("chat_id", ASCENDING)])


def _oid(id_str: str) -> ObjectId:
    try:
        return ObjectId(id_str)
    except InvalidId:
        raise ValueError(f"Invalid id: {id_str}")


def _serialize_user(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "email": doc["email"],
        "name": doc.get("name", ""),
        "created_at": doc["created_at"].isoformat(),
    }


# --- users ---------------------------------------------------------------

def create_user(email: str, password_hash: str, name: str = "") -> dict:
    """Create a new user. Raises ValueError if the email is already taken."""
    doc = {
        "email": email.lower().strip(),
        "password_hash": password_hash,
        "name": name.strip(),
        "created_at": datetime.now(timezone.utc),
    }
    try:
        result = users_col.insert_one(doc)
    except DuplicateKeyError:
        raise ValueError("An account with this email already exists")
    doc["_id"] = result.inserted_id
    return _serialize_user(doc)


def get_user_by_email(email: str) -> Optional[dict]:
    """Returns the raw doc (including password_hash) for login verification."""
    return users_col.find_one({"email": email.lower().strip()})


def get_user_by_id(user_id: str) -> Optional[dict]:
    try:
        doc = users_col.find_one({"_id": _oid(user_id)})
    except ValueError:
        return None
    return _serialize_user(doc) if doc else None


# --- chats -----------------------------------------------------------------

def create_chat(user_id: str, title: str = "New chat") -> dict:
    doc = {
        "user_id": user_id,
        "title": title,
        "created_at": datetime.now(timezone.utc),
    }
    result = chats_col.insert_one(doc)
    return {
        "id": str(result.inserted_id),
        "title": doc["title"],
        "created_at": doc["created_at"].isoformat(),
    }


def list_chats(user_id: str) -> list[dict]:
    docs = chats_col.find({"user_id": user_id}).sort("created_at", -1)
    return [
        {"id": str(d["_id"]), "title": d["title"], "created_at": d["created_at"].isoformat()}
        for d in docs
    ]


def chat_belongs_to_user(chat_id: str, user_id: str) -> bool:
    """Ownership check used before returning/appending messages — a user
    can't read another user's chat by guessing a chatId."""
    try:
        doc = chats_col.find_one({"_id": _oid(chat_id)}, {"user_id": 1})
    except ValueError:
        return False
    return doc is not None and doc["user_id"] == user_id


def delete_chat(chat_id: str) -> None:
    """Deletes a chat and all of its messages. Caller must have already
    verified chat_belongs_to_user — this function doesn't check
    ownership itself."""
    try:
        oid = _oid(chat_id)
    except ValueError:
        return
    chats_col.delete_one({"_id": oid})
    messages_col.delete_many({"chat_id": chat_id})


# --- messages ----------------------------------------------------------

def add_message(chat_id: str, role: str, content: str, source: Optional[str] = None,
                 confidence: Optional[float] = None, citations: Optional[list] = None,
                 images: Optional[list] = None) -> dict:
    doc = {
        "chat_id": chat_id,
        "role": role,
        "content": content,
        "source": source,
        "confidence": confidence,
        "citations": citations or [],
        "images": images or [],
        "created_at": datetime.now(timezone.utc),
    }
    result = messages_col.insert_one(doc)
    doc["id"] = str(result.inserted_id)
    doc.pop("_id", None)
    doc["created_at"] = doc["created_at"].isoformat()
    return doc


def list_messages(chat_id: str) -> list[dict]:
    docs = messages_col.find({"chat_id": chat_id}).sort("created_at", 1)
    out = []
    for d in docs:
        out.append({
            "id": str(d["_id"]),
            "role": d["role"],
            "content": d["content"],
            "source": d.get("source"),
            "confidence": d.get("confidence"),
            "citations": d.get("citations", []),
            "images": d.get("images", []),
            "created_at": d["created_at"].isoformat(),
        })
    return out