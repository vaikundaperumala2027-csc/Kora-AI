import hashlib
import json
import os
import secrets
import time
import uuid
from hmac import compare_digest
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.requests import Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from . import models
from .database import Base, engine, get_db
from .providers import (
    CloudflareImageProvider,
    GeminiProvider,
    OpenAIProvider,
    ProviderError,
    ProviderSettings,
    ProviderUnavailable,
    provider,
)

Base.metadata.create_all(bind=engine)  # Development bootstrap; use Alembic migrations before production.
app = FastAPI(title="KORA API", version="0.5.0", description="KORA hybrid AI platform API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization", "X-Kora-Api-Key", "X-Kora-Poll-Secret"],
)


@app.middleware("http")
async def require_api_key(request: Request, call_next):
    if not request.url.path.startswith("/api/v1/") or request.url.path == "/api/v1/health":
        return await call_next(request)
    expected = os.getenv("KORA_API_TOKEN", "").strip()
    if not expected:
        if os.getenv("KORA_ENV", "development").lower() == "production":
            from fastapi.responses import JSONResponse

            return JSONResponse(
                status_code=503,
                content={"detail": "The API access token is not configured on this server."},
            )
        return await call_next(request)
    supplied = request.headers.get("x-kora-api-key", "")
    if not compare_digest(supplied, expected):
        from fastapi.responses import JSONResponse

        return JSONResponse(status_code=401, content={"detail": "A valid KORA API key is required."})
    return await call_next(request)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=12000)
    conversation_id: int | None = None

class ChatResponse(BaseModel):
    response: str
    provider: str
    conversation_id: int

class ImageGenerationRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=4000)

    @field_validator("prompt")
    @classmethod
    def normalize_prompt(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Prompt must contain non-whitespace characters.")
        return normalized

class ImageGenerationResponse(BaseModel):
    image: str
    mime_type: str = "image/png"
    provider: str


class DiagramRequest(BaseModel):
    description: str = Field(min_length=5, max_length=4000)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        normalized = value.strip()
        if len(normalized) < 5:
            raise ValueError("Describe the process in at least 5 characters.")
        return normalized


class DiagramResponse(BaseModel):
    mermaid: str
    provider: str


class DesktopRegistrationRequest(BaseModel):
    name: str = Field(default="My Windows PC", min_length=1, max_length=120)


class PairingClaimRequest(BaseModel):
    code: str = Field(min_length=16, max_length=64)
    name: str = Field(default="My phone", min_length=1, max_length=120)


class RemoteActionRequest(BaseModel):
    action: Literal["show_desktop", "open_desktop_folder", "open_gmail", "youtube_search"]
    query: str | None = Field(default=None, max_length=160)

    @field_validator("query")
    @classmethod
    def validate_query(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.strip()
            if not value or any(ord(char) < 32 or ord(char) == 127 for char in value):
                raise ValueError("The search query must contain printable characters.")
        return value


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _bearer_token(request: Request) -> str:
    value = request.headers.get("authorization", "")
    scheme, _, token = value.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="A device bearer token is required.")
    return token.strip()


def _authenticated_desktop(request: Request, db: Session) -> models.RemoteDesktop:
    token = _bearer_token(request)
    desktop = (
        db.query(models.RemoteDesktop)
        .filter(models.RemoteDesktop.token_hash == _token_hash(token))
        .first()
    )
    if not desktop or desktop.status != "active":
        raise HTTPException(status_code=401, detail="This desktop connection is not active.")
    return desktop


def _authenticated_pairing(request: Request, db: Session) -> models.RemotePairing:
    token = _bearer_token(request)
    pairing = (
        db.query(models.RemotePairing)
        .filter(models.RemotePairing.mobile_token_hash == _token_hash(token))
        .first()
    )
    if not pairing or pairing.state != "paired" or pairing.expires_at <= time.time():
        raise HTTPException(status_code=401, detail="This phone is not currently paired.")
    return pairing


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

@app.get("/api/v1/capabilities")
def capabilities():
    settings = provider.settings
    image_provider = _image_provider_id(settings)
    if image_provider == "cloudflare":
        image_available = bool(
            settings.cloudflare_account_id
            and settings.cloudflare_api_token
            and settings.cloudflare_api_token.get_secret_value()
        )
        image_detail = (
            "Ready - Cloudflare Workers AI includes 10,000 free Neurons per day."
            if image_available
            else (
                "Set KORA_CLOUDFLARE_ACCOUNT_ID and KORA_CLOUDFLARE_API_TOKEN "
                "in apps/backend/.env to use the Cloudflare free allocation."
            )
        )
        image_provider_name = f"cloudflare:{settings.cloudflare_image_model}"
    elif image_provider == "gemini":
        image_available = bool(settings.gemini_api_key and settings.gemini_api_key.get_secret_value())
        image_detail = (
            "Ready"
            if image_available
            else "Set KORA_GEMINI_API_KEY in apps/backend/.env to enable Gemini image generation."
        )
        image_provider_name = f"gemini:{settings.gemini_image_model}"
    elif image_provider == "openai":
        image_available = bool(settings.openai_api_key and settings.openai_api_key.get_secret_value())
        image_detail = (
            "Ready"
            if image_available
            else "Set KORA_OPENAI_API_KEY in apps/backend/.env to enable image generation."
        )
        image_provider_name = "openai:gpt-image-1"
    else:
        image_available = False
        image_detail = "KORA_IMAGE_PROVIDER must be cloudflare, gemini, or openai."
        image_provider_name = image_provider
    return {
        "image_generation": {
            "available": image_available,
            "provider": image_provider_name,
            "detail": image_detail,
        },
        "voice_recognition": {"available": True, "provider": "browser"},
        "device_pairing": {
            "available": True,
            "detail": "Pair a phone from the Windows app. Pairing requires PC approval.",
        },
    }

def _image_provider_id(settings: ProviderSettings) -> str:
    return settings.image_provider.strip().lower()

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

@app.post("/api/v1/images/generate", response_model=ImageGenerationResponse)
def generate_image(request: ImageGenerationRequest):
    settings = provider.settings
    image_provider_id = _image_provider_id(settings)
    if image_provider_id == "cloudflare":
        image_provider = CloudflareImageProvider(settings)
    elif image_provider_id == "gemini":
        image_provider = GeminiProvider(settings)
    elif image_provider_id == "openai":
        image_provider = OpenAIProvider(settings)
    else:
        raise HTTPException(
            status_code=503,
            detail="KORA_IMAGE_PROVIDER must be cloudflare, gemini, or openai.",
        )
    try:
        generated = image_provider.generate_image(request.prompt.strip())
        if image_provider_id == "openai":
            image = generated
            mime_type = "image/png"
            provider_name = f"openai:{OpenAIProvider.image_model}"
        else:
            image, mime_type = generated
            model = (
                settings.cloudflare_image_model
                if image_provider_id == "cloudflare"
                else settings.gemini_image_model
            )
            provider_name = f"{image_provider_id}:{model}"
    except ProviderUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return ImageGenerationResponse(image=image, mime_type=mime_type, provider=provider_name)


@app.post("/api/v1/diagrams/generate", response_model=DiagramResponse)
def generate_diagram(request: DiagramRequest):
    prompt = (
        "Create a neat, readable Mermaid flowchart from the user's process description. "
        "Return only Mermaid source starting with 'flowchart TD' (no fences or explanation). "
        "Use short labels, clear decision branches, and no HTML, click directives, links, or styling. "
        "Keep it under 8000 characters.\n\n"
        f"Process description:\n{request.description}"
    )
    try:
        diagram = provider.generate_reply([{"role": "user", "content": prompt}]).strip()
    except ProviderUnavailable as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    except ProviderError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    if diagram.startswith("```"):
        diagram = diagram.strip("`").removeprefix("mermaid").strip()
    if (
        len(diagram) > 8000
        or not diagram.startswith(("flowchart ", "graph "))
        or any(marker in diagram.lower() for marker in ("click ", "javascript:", "<script"))
    ):
        raise HTTPException(status_code=502, detail="The AI returned an invalid flowchart. Try a simpler description.")
    return DiagramResponse(mermaid=diagram, provider=f"{provider.provider_id}:{provider.model}")


@app.post("/api/v1/remote/desktops")
def register_remote_desktop(
    request: DesktopRegistrationRequest,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop_token = secrets.token_urlsafe(32)
    desktop = models.RemoteDesktop(
        id=str(uuid.uuid4()),
        name=request.name.strip(),
        token_hash=_token_hash(desktop_token),
        created_at=time.time(),
    )
    db.add(desktop)
    db.commit()
    return {"desktop_id": desktop.id, "desktop_token": desktop_token}


@app.post("/api/v1/remote/desktops/{desktop_id}/pairings")
def start_remote_pairing(
    desktop_id: str,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop = _authenticated_desktop(request, db)
    if desktop.id != desktop_id:
        raise HTTPException(status_code=404, detail="Desktop not found.")
    now = time.time()
    db.query(models.RemotePairing).filter(
        models.RemotePairing.desktop_id == desktop.id,
        models.RemotePairing.state == "code_active",
    ).update({"state": "expired"}, synchronize_session=False)
    code = secrets.token_urlsafe(18)
    pairing = models.RemotePairing(
        id=str(uuid.uuid4()),
        desktop_id=desktop.id,
        pair_code_hash=_token_hash(code),
        poll_secret_hash="",
        mobile_token_hash=_token_hash(secrets.token_urlsafe(32)),
        state="code_active",
        expires_at=now + 300,
        created_at=now,
    )
    db.add(pairing)
    db.commit()
    return {"pairing_id": pairing.id, "code": code, "expires_in_seconds": 300}


@app.post("/api/v1/remote/pair")
def claim_remote_pairing(
    request: PairingClaimRequest,
    db: Session = Depends(get_db),  # noqa: B008
):
    pairing = (
        db.query(models.RemotePairing)
        .filter(models.RemotePairing.pair_code_hash == _token_hash(request.code.strip()))
        .first()
    )
    now = time.time()
    if not pairing or pairing.state != "code_active" or pairing.expires_at <= now:
        raise HTTPException(status_code=404, detail="Pairing code is invalid or expired.")
    desktop = db.get(models.RemoteDesktop, pairing.desktop_id)
    if not desktop or desktop.status != "active":
        raise HTTPException(status_code=404, detail="The desktop is not available.")
    mobile_token = secrets.token_urlsafe(32)
    poll_secret = secrets.token_urlsafe(32)
    pairing.mobile_name = request.name.strip()
    pairing.mobile_token_hash = _token_hash(mobile_token)
    pairing.poll_secret_hash = _token_hash(poll_secret)
    pairing.state = "pending_approval"
    pairing.expires_at = now + 300
    db.commit()
    return {
        "pairing_id": pairing.id,
        "poll_secret": poll_secret,
        "mobile_token": mobile_token,
        "state": pairing.state,
        "expires_in_seconds": 300,
    }


@app.get("/api/v1/remote/pairings/{pairing_id}")
def get_remote_pairing_status(
    pairing_id: str,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    pairing = db.get(models.RemotePairing, pairing_id)
    poll_secret = request.headers.get("x-kora-poll-secret", "")
    if not pairing or not compare_digest(pairing.poll_secret_hash, _token_hash(poll_secret)):
        raise HTTPException(status_code=404, detail="Pairing request not found.")
    if pairing.state == "pending_approval" and pairing.expires_at <= time.time():
        pairing.state = "expired"
        db.commit()
    desktop = db.get(models.RemoteDesktop, pairing.desktop_id)
    return {"state": pairing.state, "desktop_name": desktop.name if desktop else "Windows PC"}


@app.get("/api/v1/remote/desktops/pairings")
def list_remote_pairings(
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop = _authenticated_desktop(request, db)
    now = time.time()
    pairings = (
        db.query(models.RemotePairing)
        .filter(
            models.RemotePairing.desktop_id == desktop.id,
            models.RemotePairing.state.in_(["pending_approval", "paired"]),
        )
        .order_by(models.RemotePairing.created_at.desc())
        .all()
    )
    result = []
    for pairing in pairings:
        if pairing.state == "pending_approval" and pairing.expires_at <= now:
            pairing.state = "expired"
            continue
        result.append(
            {
                "pairing_id": pairing.id,
                "name": pairing.mobile_name or "Phone",
                "state": pairing.state,
            }
        )
    db.commit()
    return {"pairings": result}


@app.post("/api/v1/remote/desktops/pairings/{pairing_id}/approve")
def approve_remote_pairing(
    pairing_id: str,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop = _authenticated_desktop(request, db)
    pairing = db.get(models.RemotePairing, pairing_id)
    if not pairing or pairing.desktop_id != desktop.id:
        raise HTTPException(status_code=404, detail="Pairing request not found.")
    if pairing.state != "pending_approval" or pairing.expires_at <= time.time():
        pairing.state = "expired" if pairing.state == "pending_approval" else pairing.state
        db.commit()
        raise HTTPException(status_code=409, detail="This pairing request is no longer active.")
    pairing.state = "paired"
    pairing.expires_at = time.time() + 60 * 60 * 24 * 30
    db.commit()
    return {"state": pairing.state, "name": pairing.mobile_name}


@app.post("/api/v1/remote/desktops/pairings/{pairing_id}/reject")
def reject_remote_pairing(
    pairing_id: str,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop = _authenticated_desktop(request, db)
    pairing = db.get(models.RemotePairing, pairing_id)
    if not pairing or pairing.desktop_id != desktop.id:
        raise HTTPException(status_code=404, detail="Pairing request not found.")
    if pairing.state != "pending_approval":
        raise HTTPException(status_code=409, detail="This pairing request is no longer pending.")
    pairing.state = "rejected"
    db.commit()
    return {"state": pairing.state}


@app.delete("/api/v1/remote/desktops/pairings/{pairing_id}")
def revoke_remote_pairing(
    pairing_id: str,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop = _authenticated_desktop(request, db)
    pairing = db.get(models.RemotePairing, pairing_id)
    if not pairing or pairing.desktop_id != desktop.id:
        raise HTTPException(status_code=404, detail="Paired phone not found.")
    pairing.state = "revoked"
    db.query(models.RemoteAction).filter(
        models.RemoteAction.pairing_id == pairing.id,
        models.RemoteAction.state.in_(["queued", "delivered"]),
    ).update({"state": "revoked"}, synchronize_session=False)
    db.commit()
    return {"state": pairing.state}


@app.post("/api/v1/remote/actions")
def queue_remote_action(
    request_body: RemoteActionRequest,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    pairing = _authenticated_pairing(request, db)
    if request_body.action == "youtube_search" and not request_body.query:
        raise HTTPException(status_code=422, detail="A YouTube search query is required.")
    if request_body.action != "youtube_search" and request_body.query is not None:
        raise HTTPException(status_code=422, detail="This action does not accept a query.")
    now = time.time()
    db.query(models.RemoteAction).filter(
        models.RemoteAction.pairing_id == pairing.id,
        models.RemoteAction.state.in_(["queued", "delivered"]),
        models.RemoteAction.expires_at <= now,
    ).update({"state": "expired"}, synchronize_session=False)
    recent_actions = (
        db.query(models.RemoteAction)
        .filter(
            models.RemoteAction.pairing_id == pairing.id,
            models.RemoteAction.created_at >= now - 60,
        )
        .count()
    )
    pending_actions = (
        db.query(models.RemoteAction)
        .filter(
            models.RemoteAction.pairing_id == pairing.id,
            models.RemoteAction.state.in_(["queued", "delivered"]),
        )
        .count()
    )
    if recent_actions >= 20 or pending_actions:
        raise HTTPException(status_code=429, detail="Wait for the current action to finish before sending another.")
    remote_action = models.RemoteAction(
        id=str(uuid.uuid4()),
        pairing_id=pairing.id,
        action=request_body.action,
        query=request_body.query,
        state="queued",
        expires_at=now + 60,
        created_at=now,
    )
    db.add(remote_action)
    db.commit()
    return {"action_id": remote_action.id, "state": remote_action.state}


@app.get("/api/v1/remote/actions/{action_id}")
def get_remote_action_status(
    action_id: str,
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    pairing = _authenticated_pairing(request, db)
    action = db.get(models.RemoteAction, action_id)
    if not action or action.pairing_id != pairing.id:
        raise HTTPException(status_code=404, detail="Remote action not found.")
    if action.state in {"queued", "delivered"} and action.expires_at <= time.time():
        action.state = "expired"
        db.commit()
    return {"state": action.state, "result": action.result}


@app.get("/api/v1/remote/desktops/actions/next")
def get_next_remote_action(
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop = _authenticated_desktop(request, db)
    now = time.time()
    expired = (
        db.query(models.RemoteAction)
        .join(models.RemotePairing)
        .filter(
            models.RemotePairing.desktop_id == desktop.id,
            models.RemoteAction.state == "queued",
            models.RemoteAction.expires_at <= now,
        )
        .all()
    )
    for action in expired:
        action.state = "expired"
    remote_action = (
        db.query(models.RemoteAction)
        .join(models.RemotePairing)
        .filter(
            models.RemotePairing.desktop_id == desktop.id,
            models.RemotePairing.state == "paired",
            models.RemoteAction.state == "queued",
            models.RemoteAction.expires_at > now,
        )
        .order_by(models.RemoteAction.created_at.asc())
        .first()
    )
    if not remote_action:
        db.commit()
        return {"action": None}
    remote_action.state = "delivered"
    db.commit()
    return {
        "action": {
            "action_id": remote_action.id,
            "action": remote_action.action,
            "query": remote_action.query,
        }
    }


@app.post("/api/v1/remote/desktops/actions/{action_id}/result")
def complete_remote_action(
    action_id: str,
    body: dict[str, str],
    request: Request,
    db: Session = Depends(get_db),  # noqa: B008
):
    desktop = _authenticated_desktop(request, db)
    action = db.get(models.RemoteAction, action_id)
    pairing = db.get(models.RemotePairing, action.pairing_id) if action else None
    if not action or not pairing or pairing.desktop_id != desktop.id:
        raise HTTPException(status_code=404, detail="Remote action not found.")
    if action.state != "delivered":
        raise HTTPException(status_code=409, detail="This remote action is no longer running.")
    outcome = body.get("outcome", "")
    if outcome not in {"completed", "error"}:
        raise HTTPException(status_code=422, detail="Outcome must be completed or error.")
    action.state = outcome
    action.result = body.get("result", "")[:500]
    db.commit()
    return {"state": action.state}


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
