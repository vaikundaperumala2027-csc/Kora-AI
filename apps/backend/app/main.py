from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import text

from .database import Base, engine, get_db
from . import models  # noqa: F401 - registers SQLAlchemy models
from .providers import ProviderError, ProviderUnavailable, provider

Base.metadata.create_all(bind=engine)  # Development bootstrap; use Alembic migrations before production.
app = FastAPI(title="KORA API", version="0.3.0", description="KORA hybrid AI platform API")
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

@app.get("/api/v1/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
        database = "connected"
    except Exception:
        database = "unavailable"
    return {"status": "healthy" if database == "connected" else "degraded", "service": "kora-api", "version": app.version, "database": database}

@app.get("/api/v1/providers")
def providers():
    return {"providers": [provider.status()]}

@app.get("/api/v1/agents")
def agents():
    return {"agents": [], "note": "Agents are not implemented in this foundation release."}

@app.get("/api/v1/conversations")
def list_conversations(db: Session = Depends(get_db)):
    rows = db.query(models.Conversation).order_by(models.Conversation.updated_at.desc()).all()
    return [{"id": c.id, "title": c.title, "updated_at": c.updated_at} for c in rows]

@app.get("/api/v1/conversations/{conversation_id}/messages")
def get_messages(conversation_id: int, db: Session = Depends(get_db)):
    conversation = db.get(models.Conversation, conversation_id)
    if not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return [{"id": m.id, "role": m.role, "content": m.content, "provider": m.provider, "created_at": m.created_at} for m in conversation.messages]

@app.post("/api/v1/chat", response_model=ChatResponse)
def chat(request: ChatRequest, db: Session = Depends(get_db)):
    conversation = db.get(models.Conversation, request.conversation_id) if request.conversation_id else None
    if request.conversation_id and not conversation:
        raise HTTPException(status_code=404, detail="Conversation not found")
    if not conversation:
        conversation = models.Conversation(title=request.message[:60])
        db.add(conversation)
        db.flush()
    history = (
        db.query(models.Message)
        .filter(models.Message.conversation_id == conversation.id)
        .order_by(models.Message.id.asc())
        .all()
    )
    messages = [
        {"role": message.role, "content": message.content}
        for message in history[-20:]
    ]
    messages.append({"role": "user", "content": request.message})
    try:
        reply = provider.generate_reply(messages)
    except ProviderUnavailable as error:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ProviderError as error:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(error)) from error

    db.add(models.Message(conversation_id=conversation.id, role="user", content=request.message, provider="user"))
    db.add(
        models.Message(
            conversation_id=conversation.id,
            role="assistant",
            content=reply,
            provider=f"ollama:{provider.settings.ollama_model}",
        )
    )
    conversation.updated_at = models.utcnow()
    db.commit()
    db.refresh(conversation)
    return ChatResponse(
        response=reply,
        provider=f"ollama:{provider.settings.ollama_model}",
        conversation_id=conversation.id,
    )
