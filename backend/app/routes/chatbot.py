from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

if TYPE_CHECKING:
    from chatbot.rag import GroundedRAGChatbot

router = APIRouter(tags=["chatbot"])

_chatbot_instance: GroundedRAGChatbot | None = None


def get_chatbot() -> GroundedRAGChatbot:
    global _chatbot_instance
    if _chatbot_instance is None:
        from chatbot.rag import GroundedRAGChatbot

        persist_dir = os.getenv("CHROMA_PERSIST_DIR", "").strip()
        if not persist_dir and os.getenv("APP_ENV", "").lower() == "production":
            persist_dir = str(Path(tempfile.gettempdir()) / "votevault_chroma_db")
        _chatbot_instance = GroundedRAGChatbot(persist_dir=persist_dir or None)
    return _chatbot_instance


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    language: str = "en"


@router.post("/chat")
def chat_endpoint(req: ChatRequest, bot: GroundedRAGChatbot = Depends(get_chatbot)):
    """Grounded FAQ support chatbot endpoint (isolated from DB and blockchain)."""
    return bot.ask(req.message, language=req.language)
