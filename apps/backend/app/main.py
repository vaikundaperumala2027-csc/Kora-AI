import json

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import models
from .database import Base, engine, get_db
from .providers import ProviderError, ProviderUnavailable, provider

Base.metadata.create_all(bind=engine)  # Development bootstrap; use Alembic migrations before production.
app = FastAPI(title="KORA API", version="0.4.0", description="KORA hybrid AI platform API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: int | None = None

class ChatResponse(BaseModel):
    response: str
    provider: str
    conversation_id: int

def get_chat_messages(conversation: models.Conversation, db: Session, message: str) -> list[dict[str, str]]:
    history = (
        db.query(models.Message)
        .filter(models.Message.conversation_id == conversation.id)
        .order_by(models.Message.id.asc())
        .all()
    )
    messages = [
        {"role": item.role, "content": item.content}
        for item in history[-provider.settings.chat_history_limit :]
    ]
    messages.append({"role": "user", "content": message})
    return messages

def create_conversation(db: Session, conversation_id: int | None, message: str) -> models.Conversation:
    conversation = db.get(models.Conversation, conversation_id) if conversation_id else None
    if conversation_id and not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if not conversation:
        conversation = models.Conversation(title=message[:60])
        db.add(conversation)
        db.flush()
    return conversation

def persist_chat(
    db: Session,
    conversation: models.Conversation,
    message: str,
    reply: str,
    provider_id: str,
    model: str,
) -> None:
    db.add(models.Message(conversation_id=conversation.id, role="user", content=message, provider="user"))
    db.add(
        models.Message(
            conversation_id=conversation.id,
            role="assistant",
            content=reply,
            provider=f"{provider_id}:{model}",
        )
    )
    conversation.updated_at = models.utcnow()
    db.commit()

@app.get("/api/v1/health")
def health(db: Session = Depends(get_db)):  # noqa: B008
    try:
        db.execute(text("SELECT 1"))
        database = "connected"
    except SQLAlchemyError:
        database = "unavailable"
    return {"status": "healthy" if database == "connected" else "degraded", "service": "kora-api", "version": app.version, "database": database}

@app.get("/api/v1/providers")
def providers():
    return {"providers": [provider.status()]}

@app.get("/api/v1/agents")
def agents():
    return {"agents": [], "note": "Agents are not implemented in this foundation release."}

@app.get("/api/v1/conversations")
def list_conversations(db: Session = Depends(get_db)):  # noqa: B008
    rows = db.query(models.Conversation).order_by(models.Conversation.updated_at.desc()).all()
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]

@app.get("/api/v1/conversations/{conversation_id}/messages")
def get_messages(conversation_id: int, db: Session = Depends(get_db)):  # noqa: B008
    conversation = db.get(models.Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return [{"id": m.id, "role": m.role, "content": m.content, "provider": m.provider, "created_at": m.created_at} for m in conversation.messages]

@app.post("/api/v1/chat", response_model=ChatResponse)
def chat(request: ChatRequest, db: Session = Depends(get_db)):  # noqa: B008
    conversation = create_conversation(db, request.conversation_id, request.message)
    messages = get_chat_messages(conversation, db, request.message)
    try:
        reply = provider.generate_reply(messages)
    except ProviderUnavailable as error:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ProviderError as error:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(error)) from error

    persist_chat(db, conversation, request.message, reply, provider.provider_id, provider.model)
    db.refresh(conversation)
    return ChatResponse(
        response=reply,
        provider=f"{provider.provider_id}:{provider.model}",
        conversation_id=conversation.id,
    )

@app.post("/api/v1/chat/stream")
def stream_chat(request: ChatRequest, db: Session = Depends(get_db)):  # noqa: B008
    conversation = create_conversation(db, request.conversation_id, request.message)
    messages = get_chat_messages(conversation, db, request.message)
    conversation_id = conversation.id
    provider_id = provider.provider_id
    model = provider.model

    def events():
        response_parts: list[str] = []
        try:
            for chunk in provider.stream_reply(messages):
                response_parts.append(chunk)
                yield f"data: {json.dumps({'type': 'delta', 'content': chunk})}\n\n"
            reply = "".join(response_parts).strip()
            if not reply:
                raise ProviderError(f"{provider_id} returned an empty assistant response.")
            persist_chat(db, conversation, request.message, reply, provider_id, model)
            yield (
                f"data: {json.dumps({'type': 'done', 'conversation_id': conversation_id, 'provider': f'{provider_id}:{model}'})}\n\n"
            )
        except ProviderUnavailable as error:
            db.rollback()
            yield f"data: {json.dumps({'type': 'error', 'detail': str(error)})}\n\n"
        except ProviderError as error:
            db.rollback()
            yield f"data: {json.dumps({'type': 'error', 'detail': str(error)})}\n\n"
        except SQLAlchemyError:
            db.rollback()
            yield f"data: {json.dumps({'type': 'error', 'detail': 'Could not save this conversation.'})}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream")
