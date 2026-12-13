import sys
from pathlib import Path
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[3]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from chatbot.rag import GroundedRAGChatbot  # noqa: E402

router = APIRouter(tags=["chatbot"])

_chatbot_instance: GroundedRAGChatbot | None = None


def get_chatbot() -> GroundedRAGChatbot:
    global _chatbot_instance
    if _chatbot_instance is None:
        _chatbot_instance = GroundedRAGChatbot()
    return _chatbot_instance


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=1000)
    language: str = "en"


@router.post("/chat")
def chat_endpoint(req: ChatRequest, bot: GroundedRAGChatbot = Depends(get_chatbot)):
    """Grounded FAQ support chatbot endpoint (isolated from DB and blockchain)."""
    return bot.ask(req.message, language=req.language)
