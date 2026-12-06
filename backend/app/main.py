import json
import logging
import re
import secrets
import threading
import time
from contextlib import asynccontextmanager
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from io import BytesIO
from urllib.parse import urlencode
from zipfile import BadZipFile, ZipFile

import httpx
from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, joinedload

from .config import settings
from .database import Base, SessionLocal, engine, get_db
from .models import Activity, Conflict, Dependency, EntityAlias, Memory, Relation, Source, User
from .schemas import ChatRequest, DependencyCreate, DependencyReview, EntityAliasCreate, GoogleExchangeRequest, MemoryCorrection, MemoryCreate, ResolutionRequest, SearchRequest, TokenView, UserCreate, UserLogin
from .security import consume_oauth_exchange_code, create_access_token, create_oauth_exchange_code, create_oauth_state, current_user, hash_password, verify_oauth_state, verify_password
from .services.documents import OCRPageLimitError, OCRUnavailableError, PDFTooLargeError, extract_pdf_sections, ocr_runtime_available
from .services.memory_engine import as_utc, key
from .services.processor import process_memory, utcnow
from .services.retrieval import answer_question
from .services import chat as chat_service
from .services.benchmark import run_benchmark

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("memorymesh")


def _normalize_stored_keys() -> None:
    """Bring entity keys saved by older versions in line with the current key() rules (idempotent)."""
    db = SessionLocal()
    try:
        changed = 0
        for m in db.scalars(select(Memory)).all():
            new = key(m.entity)
            if m.entity_key != new:
                m.entity_key = new
                changed += 1
        for a in db.scalars(select(EntityAlias)).all():
            a.canonical_key, a.normalized_alias = key(a.canonical_entity), key(a.alias)
        db.commit()
        if changed:
            logger.info("Normalized %s stored entity keys", changed)
    except SQLAlchemyError:
        db.rollback()
        logger.warning("Stored key normalization skipped", exc_info=True)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.environment.lower() == "production" and "development-only" in settings.jwt_secret:
        raise RuntimeError("JWT_SECRET must be configured before starting in production")
    # create_all supports simple local startup; production deploys should run `alembic upgrade head`.
    Base.metadata.create_all(bind=engine)
    _normalize_stored_keys()
    logger.info("MemoryMesh database ready; deterministic processing enabled; LLM configured=%s", bool(settings.openai_api_key))
    yield


# Serverless platforms may not run the lifespan hook before the first request, so make sure tables exist on import too.
try:
    Base.metadata.create_all(bind=engine)
except SQLAlchemyError:
    logger.warning("Could not create tables at import; the lifespan hook will retry", exc_info=True)

app = FastAPI(title="MemoryMesh API", version="1.0.0", description="Conflict-aware, temporal long-term memory API", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

_hits: dict[str, list[float]] = defaultdict(list)
_rate_lock = threading.Lock()

# Per-account brute-force protection, on top of the per-IP write limit below.
LOGIN_MAX_FAILURES = 10
LOGIN_LOCK_SECONDS = 15 * 60
_failed_logins: dict[str, list[float]] = defaultdict(list)
_login_lock = threading.Lock()

RESERVED_EMAILS = {"demo@memorymesh.com"}
SERVER_MANAGED_SETTINGS = {"demo_seeded", "demo_seed_version"}
MAX_SETTINGS_BYTES = 16_000
MAX_DOCUMENT_STATEMENTS = 100
MEMORY_SORT_FIELDS = {"recorded_at", "confidence", "entity", "attribute", "value", "status", "valid_from", "valid_to", "context"}
OAUTH_NONCE_COOKIE = "mm_oauth_nonce"


def _login_locked(email: str) -> bool:
    now = time.time()
    with _login_lock:
        recent = [t for t in _failed_logins.get(email, []) if now - t < LOGIN_LOCK_SECONDS]
        _failed_logins[email] = recent
        return len(recent) >= LOGIN_MAX_FAILURES


def _record_login_failure(email: str) -> None:
    with _login_lock:
        _failed_logins[email].append(time.time())
        if len(_failed_logins) > 4096:
            now = time.time()
            for k in [k for k, v in _failed_logins.items() if not v or now - v[-1] >= LOGIN_LOCK_SECONDS]:
                del _failed_logins[k]


@app.middleware("http")
async def security_headers(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    return response


@app.middleware("http")
async def rate_limit(request, call_next):
    if request.url.path in {"/api/auth/login", "/api/auth/register", "/api/auth/demo", "/api/auth/google/exchange", "/api/memories", "/api/upload", "/api/entity-aliases", "/api/chat"} and request.method in {"POST", "PUT"}:
        forwarded = request.headers.get("x-forwarded-for", "") if settings.trust_proxy_headers else ""
        identity = forwarded.split(",")[0].strip() or (request.client.host if request.client else "unknown")
        now = time.time()
        with _rate_lock:
            recent = [t for t in _hits.get(identity, []) if now - t < 60]
            if len(recent) >= settings.rate_limit_per_minute:
                return JSONResponse(status_code=429, content={"detail": "Too many requests; try again shortly."})
            recent.append(now)
            _hits[identity] = recent
            if len(_hits) > 512:
                stale = [k for k, v in _hits.items() if not v or now - v[-1] >= 60]
                for k in stale:
                    del _hits[k]
    return await call_next(request)


def user_view(u: User) -> dict:
    is_demo = u.email == "demo@memorymesh.com" or bool((u.settings or {}).get("demo_seeded"))
    return {
        "id": u.id,
        "email": u.email,
        "display_name": u.display_name,
        "auth_provider": u.auth_provider or ("demo" if is_demo else "local"),
        "is_demo": is_demo,
    }


def memory_view(m: Memory) -> dict:
    source = m.source
    return {"id": m.id, "entity": m.entity, "entity_type": m.entity_type, "attribute": m.attribute, "value": m.value, "normalized_value": m.normalized_value, "statement": m.statement, "context": m.context, "status": m.status, "confidence": m.confidence, "confidence_factors": m.confidence_factors, "extraction_method": m.extraction_method, "verification_status": m.verification_status, "supporting_text": m.supporting_text, "document_location": m.document_location, "source_id": m.source_id, "source": source_view(source) if source else None, "valid_from": m.valid_from, "valid_from_inferred": m.valid_from_inferred, "valid_to": m.valid_to, "recorded_at": m.recorded_at, "superseded_at": m.superseded_at, "superseded_by_id": m.superseded_by_id, "metadata": m.metadata_json}


def source_view(s: Source) -> dict:
    return {"id": s.id, "source_type": s.source_type, "name": s.name, "reference": s.reference, "author": s.author, "reliability": s.reliability, "recorded_at": s.recorded_at, "metadata": s.metadata_json}


def activity(db: Session, user_id: int, kind: str, message: str, payload: dict | None = None):
    db.add(Activity(user_id=user_id, event_type=kind, message=message, payload=payload or {}))


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    try:
        db.execute(select(1))
        database = "connected"
    except SQLAlchemyError:
        database = "unavailable"
    return {
        "status": "ok" if database == "connected" else "degraded",
        "database": database,
        "processing_mode": "deterministic_rules" if not settings.openai_api_key else "rules_with_optional_openai",
        "llm_available": bool(settings.openai_api_key),
        "google_oauth_configured": settings.google_oauth_configured,
        "ocr_available": ocr_runtime_available(),
        "graph": "relational_database",
        "version": app.version,
        "time": utcnow(),
    }


@app.get("/api/auth/providers")
def auth_providers():
    return {
        "google_enabled": settings.google_oauth_configured,
        "google_redirect_uri": settings.resolved_google_redirect_uri,
        "email_enabled": True,
        "demo_enabled": settings.demo_login_enabled,
    }


@app.post("/api/auth/register", response_model=TokenView, status_code=201)
def register(body: UserCreate, db: Session = Depends(get_db)):
    if body.email.lower() in RESERVED_EMAILS:
        raise HTTPException(status_code=403, detail="This email address is reserved. Use the demo workspace button instead.")
    if db.scalar(select(User).where(func.lower(User.email) == body.email.lower())):
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user = User(email=body.email.lower(), password_hash=hash_password(body.password), display_name=body.display_name, auth_provider="local")
    db.add(user)
    try:
        db.commit()
        db.refresh(user)
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    return {"access_token": create_access_token(user.id), "user": user_view(user)}


@app.post("/api/auth/login", response_model=TokenView)
def login(body: UserLogin, db: Session = Depends(get_db)):
    email = body.email.lower()
    if _login_locked(email):
        raise HTTPException(status_code=429, detail="Too many failed sign-in attempts for this account. Try again in 15 minutes.")
    user = db.scalar(select(User).where(func.lower(User.email) == email))
    if not user:
        _record_login_failure(email)
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    if user.auth_provider == "google" and not user.password_hash:
        raise HTTPException(status_code=401, detail="This account uses Google Sign-In. Continue with Google to sign in.")
    if not verify_password(body.password, user.password_hash):
        _record_login_failure(email)
        raise HTTPException(status_code=401, detail="Email or password is incorrect")
    with _login_lock:
        _failed_logins.pop(email, None)
    return {"access_token": create_access_token(user.id), "user": user_view(user)}


@app.post("/api/auth/demo", response_model=TokenView)
def demo_login(db: Session = Depends(get_db)):
    if not settings.demo_login_enabled:
        raise HTTPException(status_code=403, detail="Demo login is disabled in this environment")
    from seed import seed_demo_for_db
    user = seed_demo_for_db(db)
    return {"access_token": create_access_token(user.id), "user": user_view(user)}


@app.get("/api/auth/google/login")
def google_login():
    if not settings.google_oauth_configured:
        raise HTTPException(
            status_code=503,
            detail="Google OAuth is not configured on the server. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend/.env.",
        )
    nonce = secrets.token_urlsafe(24)
    params = urlencode({
        "client_id": settings.google_client_id,
        "redirect_uri": settings.resolved_google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": create_oauth_state(nonce),
        "access_type": "online",
        "prompt": "select_account",
    })
    response = RedirectResponse(url=f"https://accounts.google.com/o/oauth2/v2/auth?{params}", status_code=302)
    # Binds the OAuth round trip to this browser, preventing login CSRF with someone else's state.
    response.set_cookie(
        OAUTH_NONCE_COOKIE,
        nonce,
        max_age=600,
        httponly=True,
        samesite="lax",
        secure=settings.backend_url.lower().startswith("https://"),
        path="/api/auth/google",
    )
    return response


@app.get("/api/auth/google/callback")
def google_callback(request: Request, code: str | None = None, state: str | None = None, error: str | None = None, db: Session = Depends(get_db)):
    frontend_base = settings.frontend_url.rstrip("/")

    def fail(reason: str) -> RedirectResponse:
        # Only short codes travel in the URL; the frontend maps them to fixed messages.
        response = RedirectResponse(url=f"{frontend_base}/?{urlencode({'auth_error': reason})}", status_code=302)
        response.delete_cookie(OAUTH_NONCE_COOKIE, path="/api/auth/google")
        return response

    if error:
        return fail('cancelled')
    if not settings.google_oauth_configured:
        return fail('not_configured')
    if not code or not state or not verify_oauth_state(state, request.cookies.get(OAUTH_NONCE_COOKIE)):
        return fail('state')
    try:
        token_resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.resolved_google_redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        token_resp.raise_for_status()
        access_token = token_resp.json().get("access_token")
        if not access_token:
            raise ValueError("Missing Google access token")
        userinfo_resp = httpx.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        userinfo_resp.raise_for_status()
        profile = userinfo_resp.json()
    except Exception:
        logger.exception("Google OAuth token exchange failed")
        return fail('verify_failed')

    sub = str(profile.get("sub") or "").strip()
    email = str(profile.get("email") or "").strip().lower()
    email_verified = bool(profile.get("email_verified"))
    display_name = str(profile.get("name") or email.split("@")[0]).strip()[:120]
    if not sub or not email or not email_verified:
        return fail('unverified_email')
    if email == "demo@memorymesh.com":
        return fail('reserved')

    user = db.scalar(select(User).where(User.google_sub == sub))
    if not user:
        user = db.scalar(select(User).where(func.lower(User.email) == email))
        if user:
            if not user.google_sub:
                user.google_sub = sub
            if not user.display_name:
                user.display_name = display_name
        else:
            user = User(
                email=email,
                password_hash="",
                display_name=display_name,
                auth_provider="google",
                google_sub=sub,
                settings={},
            )
            db.add(user)
        db.commit()
        db.refresh(user)
    if not user.is_active:
        return fail('deactivated')

    exchange_code = create_oauth_exchange_code(user.id)
    response = RedirectResponse(url=f"{frontend_base}/?{urlencode({'oauth_code': exchange_code})}", status_code=302)
    response.delete_cookie(OAUTH_NONCE_COOKIE, path="/api/auth/google")
    return response


@app.post("/api/auth/google/exchange", response_model=TokenView)
def google_exchange(body: GoogleExchangeRequest, db: Session = Depends(get_db)):
    user_id = consume_oauth_exchange_code(body.code)
    if not user_id:
        raise HTTPException(status_code=401, detail="Google login session expired. Please sign in again.")
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account not available")
    return {"access_token": create_access_token(user.id), "user": user_view(user)}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return user_view(user)


@app.post("/api/memories", status_code=201)
def create_memory(body: MemoryCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        result = process_memory(db, user.id, body)
        db.commit()
        db.refresh(result["memory"])
        return {"memory": memory_view(result["memory"]), "source": source_view(result["source"]), "decision": result["decision"], "conflict_type": result["conflict_type"], "reason": result["reason"], "conflict_id": result["conflict"].id if result["conflict"] else None}
    except Exception as exc:
        db.rollback()
        if isinstance(exc, HTTPException):
            raise
        logger.exception("Memory processing failed")
        raise HTTPException(status_code=500, detail="Memory processing failed; no changes were committed")


def decode_text(content: bytes) -> str:
    """Read UTF-8 (with or without BOM), UTF-16 with BOM, or fall back to Windows-1252."""
    if content.startswith((b"\xff\xfe", b"\xfe\xff")):
        return content.decode("utf-16")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("cp1252", errors="replace")


@app.post("/api/upload", status_code=201)
async def upload_document(file: UploadFile = File(...), context: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    filename = (file.filename or "uploaded document")[:255]
    if context is not None:
        context = context.strip() or None
        if context and len(context) > 255:
            raise HTTPException(status_code=422, detail="The context must be at most 255 characters")
    suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
    if suffix not in {"txt", "pdf", "docx"}:
        raise HTTPException(status_code=415, detail="Supported document types are TXT, PDF, and DOCX")
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB upload limit")
    try:
        if suffix == "docx":
            with ZipFile(BytesIO(content)) as archive:
                entries = archive.infolist()
                expanded_size = sum(entry.file_size for entry in entries)
                if expanded_size > 50 * 1024 * 1024 or any(entry.file_size > 0 and entry.compress_size == 0 for entry in entries):
                    raise HTTPException(status_code=413, detail="Document expands beyond the safe processing limit")
        
        ocr_pages, upload_warnings = [], []
        if suffix == "txt":
            text_content = decode_text(content)
            sections = [(f"line {i + 1}", line.strip()) for i, line in enumerate(text_content.splitlines()) if line.strip()]
        elif suffix == "pdf":
            sections, ocr_pages, upload_warnings = extract_pdf_sections(content)
        else:
            from docx import Document
            doc = Document(BytesIO(content))
            sections = [(f"paragraph {i + 1}", p.text) for i, p in enumerate(doc.paragraphs) if p.text.strip()]
        sentences = [(loc, s.strip()) for loc, txt in sections for s in re.split(r"(?<=[.!?])\s+", txt) if len(s.strip()) >= 4]
        if not sentences:
            raise HTTPException(status_code=422, detail="No readable statements were found in this file")
        if len(sentences) > MAX_DOCUMENT_STATEMENTS:
            upload_warnings.append(f"Only the first {MAX_DOCUMENT_STATEMENTS} of {len(sentences)} statements were processed. Split the document to add the rest.")
        outputs = []
        db.begin_nested()
        for location, statement in sentences[:MAX_DOCUMENT_STATEMENTS]:
            payload = MemoryCreate(statement=statement[:10000], context=context, source_type="uploaded_document", source_name=filename, source_reference=filename, source_reliability=0.7)
            result = process_memory(db, user.id, payload, source_override={"source_type": "uploaded_document", "name": filename, "reference": filename, "author": None, "reliability": 0.7, "metadata": {"filename": filename, "ocr_pages": ocr_pages}}, doc_location=location)
            outputs.append({"memory_id": result["memory"].id, "decision": result["decision"], "location": location})
        activity(db, user.id, "document_ingested", f"Ingested {filename}: {len(outputs)} statements", {"filename": filename, "memory_ids": [x["memory_id"] for x in outputs]})
        db.commit()
        return {"filename": filename, "statements_processed": len(outputs), "ocr_pages": ocr_pages, "warnings": upload_warnings, "results": outputs}
    except HTTPException:
        db.rollback()
        raise
    except OCRUnavailableError as exc:
        db.rollback()
        raise HTTPException(status_code=503, detail=str(exc))
    except (OCRPageLimitError, PDFTooLargeError) as exc:
        db.rollback()
        raise HTTPException(status_code=413, detail=str(exc))
    except BadZipFile:
        db.rollback()
        raise HTTPException(status_code=422, detail="The DOCX file is invalid or corrupted")
    except Exception:
        db.rollback()
        logger.exception("Document ingestion failed")
        raise HTTPException(status_code=422, detail="The document could not be read; no memories were stored")


@app.get("/api/memories")
def list_memories(status: str | None = None, entity: str | None = None, context: str | None = None, source_id: int | None = None, q: str | None = None, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), sort: str = "recorded_at", order: str = "desc", db: Session = Depends(get_db), user: User = Depends(current_user)):
    if sort not in MEMORY_SORT_FIELDS:
        raise HTTPException(status_code=422, detail=f"sort must be one of: {', '.join(sorted(MEMORY_SORT_FIELDS))}")
    if order.lower() not in {"asc", "desc"}:
        raise HTTPException(status_code=422, detail="order must be asc or desc")
    stmt = select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user.id)
    if status: stmt = stmt.where(Memory.status == status)
    if entity: stmt = stmt.where(Memory.entity.ilike(f"%{entity}%"))
    if context: stmt = stmt.where(Memory.context.ilike(f"%{context}%"))
    if source_id: stmt = stmt.where(Memory.source_id == source_id)
    if q: stmt = stmt.where((Memory.statement.ilike(f"%{q}%")) | (Memory.entity.ilike(f"%{q}%")) | (Memory.value.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    sort_col = getattr(Memory, sort)
    stmt = stmt.order_by(sort_col.asc() if order.lower() == "asc" else sort_col.desc()).offset((page - 1) * page_size).limit(page_size)
    return {"items": [memory_view(m) for m in db.scalars(stmt).unique().all()], "total": total, "page": page, "page_size": page_size}


@app.get("/api/memories/{memory_id}")
def get_memory(memory_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    memory = db.scalar(select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user.id, Memory.id == memory_id))
    if not memory: raise HTTPException(status_code=404, detail="Memory not found")
    relations = db.scalars(select(Relation).where(Relation.user_id == user.id, (Relation.from_memory_id == memory_id) | (Relation.to_memory_id == memory_id))).all()
    return {**memory_view(memory), "relations": [{"type": r.relation_type, "label": r.label, "from_memory_id": r.from_memory_id, "to_memory_id": r.to_memory_id} for r in relations]}


@app.get("/api/memories/{memory_id}/history")
def memory_history(memory_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    base = db.get(Memory, memory_id)
    if not base or base.user_id != user.id: raise HTTPException(status_code=404, detail="Memory not found")
    rows = db.scalars(select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user.id, Memory.entity_key == base.entity_key, Memory.attribute_key == base.attribute_key, Memory.context == base.context).order_by(Memory.valid_from.asc())).unique().all()
    return {"items": [memory_view(m) for m in rows]}


@app.post("/api/memories/{memory_id}/correct", status_code=201)
def correct_memory(memory_id: int, body: MemoryCorrection, db: Session = Depends(get_db), user: User = Depends(current_user)):
    old = db.get(Memory, memory_id)
    if not old or old.user_id != user.id: raise HTTPException(status_code=404, detail="Memory not found")
    if old.status in {"corrected", "archived", "rejected"}:
        hint = f" Correct memory #{old.superseded_by_id} instead." if old.status == "corrected" and old.superseded_by_id else ""
        raise HTTPException(status_code=409, detail=f"This memory is {old.status} and can no longer be corrected.{hint}")
    source = Source(user_id=user.id, source_type="user_correction", name="User correction", reliability=0.9, metadata_json={"corrects_memory_id": old.id})
    db.add(source)
    db.flush()
    new = Memory(user_id=user.id, source_id=source.id, entity=old.entity, entity_key=old.entity_key, entity_type=old.entity_type, attribute=old.attribute, attribute_key=old.attribute_key, value=body.value, normalized_value=re.sub(r"\s+", " ", body.value.lower()).strip(), statement=f"Correction: {old.entity} {old.attribute} is {body.value}", context=old.context, status=old.status if old.status != "disputed" else "active", confidence=min(1, old.confidence + .05), confidence_factors={**old.confidence_factors, "correction": body.note}, extraction_method="user_correction", verification_status="user_corrected", supporting_text=body.note, valid_from=body.valid_from or old.valid_from, valid_from_inferred=old.valid_from_inferred if body.valid_from is None else False, valid_to=old.valid_to, recorded_at=utcnow(), metadata_json={**old.metadata_json, "corrects_memory_id": old.id})
    db.add(new)
    db.flush()
    old.status = "corrected"
    old.superseded_at = utcnow()
    old.superseded_by_id = new.id
    for dep in db.scalars(select(Dependency).where(Dependency.user_id == user.id, Dependency.parent_memory_id == old.id)).all():
        dep.status = "revalidate"
        dep.reviewed_at = None
        dep.review_note = None
    for c in db.scalars(select(Conflict).where(Conflict.user_id == user.id, Conflict.status == "pending", (Conflict.incoming_memory_id == old.id) | (Conflict.existing_memory_id == old.id))).all():
        c.status = "resolved"
        c.resolution = "REPLACE"
        c.resolution_note = f"Resolved via correction #{new.id}"
        c.resolved_at = utcnow()
    db.add(Relation(user_id=user.id, from_memory_id=new.id, to_memory_id=old.id, relation_type="MEMORY_CORRECTS_MEMORY", label=body.note))
    activity(db, user.id, "memory_corrected", f"Corrected memory {memory_id}", {"old_memory_id": memory_id, "new_memory_id": new.id, "note": body.note})
    db.commit()
    db.refresh(new)
    return memory_view(new)


@app.post("/api/memories/{memory_id}/archive")
def archive_memory(memory_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    memory = db.get(Memory, memory_id)
    if not memory or memory.user_id != user.id: raise HTTPException(status_code=404, detail="Memory not found")
    if memory.status == "archived":
        return {"id": memory.id, "status": memory.status}
    memory.status = "archived"
    for c in db.scalars(select(Conflict).where(Conflict.user_id == user.id, Conflict.status == "pending", Conflict.incoming_memory_id == memory.id)).all():
        c.status = "resolved"
        c.resolution = "REJECT"
        c.resolution_note = "Incoming memory archived"
        c.resolved_at = utcnow()
    for c in db.scalars(select(Conflict).where(Conflict.user_id == user.id, Conflict.status == "pending", Conflict.existing_memory_id == memory.id)).all():
        incoming = db.get(Memory, c.incoming_memory_id)
        if incoming and incoming.status == "disputed":
            incoming.status = "active"
        c.status = "resolved"
        c.resolution = "REPLACE"
        c.resolution_note = "Existing memory archived; the new information was kept"
        c.resolved_at = utcnow()
    activity(db, user.id, "memory_archived", f"Archived memory {memory_id}", {"memory_id": memory_id})
    db.commit()
    return {"id": memory.id, "status": memory.status}


@app.get("/api/conflicts")
def list_conflicts(status: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Conflict).where(Conflict.user_id == user.id)
    if status: stmt = stmt.where(Conflict.status == status)
    conflicts = db.scalars(stmt.order_by(Conflict.created_at.desc())).all()
    output = []
    for c in conflicts:
        old, new = db.get(Memory, c.existing_memory_id) if c.existing_memory_id else None, db.get(Memory, c.incoming_memory_id)
        output.append({"id": c.id, "conflict_type": c.conflict_type, "status": c.status, "recommended_decision": c.recommended_decision, "reason": c.reason, "confidence": c.confidence, "human_approval_required": c.human_approval_required, "evidence": c.evidence, "resolution": c.resolution, "resolution_note": c.resolution_note, "created_at": c.created_at, "resolved_at": c.resolved_at, "existing_memory": memory_view(old) if old else None, "incoming_memory": memory_view(new) if new else None})
    return {"items": output, "total": len(output)}


@app.post("/api/conflicts/{conflict_id}/resolve")
def resolve_conflict(conflict_id: int, body: ResolutionRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.execute(select(User.id).where(User.id == user.id).with_for_update())
    conflict = db.get(Conflict, conflict_id)
    if not conflict or conflict.user_id != user.id: raise HTTPException(status_code=404, detail="Conflict not found")
    if conflict.status != "pending": raise HTTPException(status_code=409, detail="This conflict has already been resolved")
    old = db.get(Memory, conflict.existing_memory_id) if conflict.existing_memory_id else None
    new = db.get(Memory, conflict.incoming_memory_id)
    now = utcnow()
    action = body.action
    if action == "keep_existing":
        new.status = "rejected"
        resolution = "REJECT"
    elif action == "reject_new":
        new.status = "rejected"
        resolution = "REJECT"
    elif action == "keep_both":
        new.status = "active"
        resolution = "COEXIST"
    elif action in {"accept_new", "modify_existing"}:
        if action == "modify_existing":
            if not body.modified_value: raise HTTPException(status_code=422, detail="modified_value is required for this action")
            new.value = body.modified_value.strip()
            new.normalized_value = re.sub(r"\s+", " ", body.modified_value.lower()).strip()
            new.statement = f"{new.entity} {new.attribute} is {body.modified_value}"
            new.verification_status = "user_corrected"
        if old and old.status in {"archived", "corrected", "rejected"}:
            old = None
        if old:
            old.valid_to = new.valid_from or now
            old.superseded_at = now
            old.superseded_by_id = new.id
            old.status = "historical"
            db.add(Relation(user_id=user.id, from_memory_id=new.id, to_memory_id=old.id, relation_type="MEMORY_SUPERSEDES_MEMORY", label="user_resolved"))
            for dep in db.scalars(select(Dependency).where(Dependency.user_id == user.id, Dependency.parent_memory_id == old.id)).all():
                dep.status = "revalidate"
                dep.reviewed_at = None
                dep.review_note = None
        new.status = "active"
        resolution = "REPLACE" if old else "COEXIST"
    conflict.status = "resolved"
    conflict.resolution = resolution
    conflict.resolution_note = body.note
    conflict.resolved_at = now
    activity(db, user.id, "conflict_resolved", f"Resolved conflict {conflict.id}: {action}", {"conflict_id": conflict.id, "action": action})
    try:
        db.commit()
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Conflict resolution transaction failed")
        raise HTTPException(status_code=500, detail="Conflict resolution failed; no changes were committed")
    return {"id": conflict.id, "status": conflict.status, "resolution": resolution, "action": action, "memory": memory_view(new)}


@app.get("/api/timeline")
def timeline(entity: str | None = None, attribute: str | None = None, from_date: datetime | None = None, to_date: datetime | None = None, source_id: int | None = None, status: str | None = None, db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user.id)
    if entity: stmt = stmt.where(Memory.entity.ilike(f"%{entity}%"))
    if attribute: stmt = stmt.where(Memory.attribute.ilike(f"%{attribute}%"))
    if from_date: stmt = stmt.where((Memory.valid_to.is_(None)) | (Memory.valid_to >= from_date))
    if to_date: stmt = stmt.where((Memory.valid_from.is_(None)) | (Memory.valid_from <= to_date))
    if source_id: stmt = stmt.where(Memory.source_id == source_id)
    if status: stmt = stmt.where(Memory.status == status)
    rows = db.scalars(stmt.order_by(Memory.entity, Memory.attribute, Memory.valid_from)).unique().all()
    return {"items": [memory_view(m) for m in rows], "total": len(rows)}


@app.get("/api/sources")
def list_sources(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Source).where(Source.user_id == user.id).order_by(Source.recorded_at.desc())).all()
    return {"items": [{**source_view(s), "memory_count": db.scalar(select(func.count(Memory.id)).where(Memory.source_id == s.id)) or 0} for s in rows], "total": len(rows)}


@app.get("/api/graph")
def graph(db: Session = Depends(get_db), user: User = Depends(current_user)):
    memories = db.scalars(select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user.id)).unique().all()
    nodes, edges, seen_nodes, seen_edges = [], [], set(), set()
    for m in memories:
        entity_id = f"entity:{m.entity_key}"
        if entity_id not in seen_nodes:
            seen_nodes.add(entity_id)
            nodes.append({"id": entity_id, "type": "entity", "label": m.entity, "status": "entity"})
        nodes.append({"id": f"memory:{m.id}", "type": "memory", "label": f"{m.attribute}: {m.value}", "status": m.status, "memory": memory_view(m)})
        edges.append({"id": f"entity-memory:{m.id}", "source": entity_id, "target": f"memory:{m.id}", "type": "ENTITY_HAS_MEMORY", "label": "has memory"})
        if m.source_id:
            source_label = m.source.name if m.source else f"Source {m.source_id}"
            source_type = m.source.source_type if m.source else "unknown"
            sid = f"source:{source_type}:{key(source_label) or m.source_id}"
            if sid not in seen_nodes:
                seen_nodes.add(sid)
                nodes.append({"id": sid, "type": "source", "label": source_label, "status": "source"})
            edge_key = (f"memory:{m.id}", sid, "MEMORY_SUPPORTED_BY_SOURCE")
            if edge_key not in seen_edges:
                seen_edges.add(edge_key)
                edges.append({"id": f"source-memory:{m.id}", "source": f"memory:{m.id}", "target": sid, "type": "MEMORY_SUPPORTED_BY_SOURCE", "label": "supported by"})
        if m.context and m.context != "general":
            cid = f"context:{m.context}"
            if cid not in seen_nodes:
                seen_nodes.add(cid)
                nodes.append({"id": cid, "type": "context", "label": m.context, "status": "context"})
            edges.append({"id": f"context-memory:{m.id}", "source": f"memory:{m.id}", "target": cid, "type": "MEMORY_VALID_IN_CONTEXT", "label": "valid in"})
    relations = db.scalars(select(Relation).where(Relation.user_id == user.id)).all()
    for r in relations:
        if r.from_memory_id and r.to_memory_id:
            edges.append({"id": f"relation:{r.id}", "source": f"memory:{r.from_memory_id}", "target": f"memory:{r.to_memory_id}", "type": r.relation_type, "label": r.label})
    deps = db.scalars(select(Dependency).where(Dependency.user_id == user.id)).all()
    for d in deps:
        edges.append({"id": f"dependency:{d.id}", "source": f"memory:{d.parent_memory_id}", "target": f"memory:{d.dependent_memory_id}", "type": "MEMORY_DEPENDS_ON_MEMORY", "label": d.relationship, "status": d.status})
    return {"nodes": nodes, "edges": edges}


@app.get("/api/entity-aliases")
def list_entity_aliases(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(EntityAlias).where(EntityAlias.user_id == user.id).order_by(EntityAlias.canonical_entity, EntityAlias.alias)).all()
    entities = db.execute(select(Memory.entity, func.count(Memory.id)).where(Memory.user_id == user.id).group_by(Memory.entity, Memory.entity_key).order_by(Memory.entity)).all()
    return {
        "items": [{"id": row.id, "canonical_entity": row.canonical_entity, "alias": row.alias, "created_at": row.created_at} for row in rows],
        "entities": [{"entity": entity, "memory_count": count} for entity, count in entities],
    }


@app.post("/api/entity-aliases", status_code=201)
def add_entity_alias(body: EntityAliasCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    canonical_key = key(body.canonical_entity)
    alias_key = key(body.alias)
    if not canonical_key or not alias_key:
        raise HTTPException(status_code=422, detail="Entity names must contain letters or numbers")
    if canonical_key == alias_key:
        raise HTTPException(status_code=422, detail="An alias must differ from its canonical entity")
    if db.scalar(select(EntityAlias.id).where(EntityAlias.user_id == user.id, EntityAlias.normalized_alias == canonical_key)):
        raise HTTPException(status_code=422, detail="Choose the canonical entity as the alias target; alias chains are not allowed")
    canonical_entity = db.scalar(select(Memory.entity).where(Memory.user_id == user.id, Memory.entity_key == canonical_key).order_by(Memory.id).limit(1))
    if not canonical_entity:
        raise HTTPException(status_code=404, detail="The canonical entity must already exist in this workspace")
    colliding_entity = db.scalar(select(Memory.entity).where(Memory.user_id == user.id, Memory.entity_key == alias_key).limit(1))
    if colliding_entity:
        raise HTTPException(status_code=409, detail="This name already has stored memories as a separate entity; automatic merging is blocked")
    existing = db.scalar(select(EntityAlias).where(EntityAlias.user_id == user.id, EntityAlias.normalized_alias == alias_key))
    if existing:
        if existing.canonical_key == canonical_key:
            return {"id": existing.id, "canonical_entity": existing.canonical_entity, "alias": existing.alias, "created_at": existing.created_at}
        raise HTTPException(status_code=409, detail="This alias is already assigned to another entity")
    item = EntityAlias(user_id=user.id, canonical_entity=canonical_entity, canonical_key=canonical_key, alias=body.alias, normalized_alias=alias_key)
    db.add(item)
    activity(db, user.id, "entity_alias_added", f"Added {body.alias} as an alias for {canonical_entity}", {"alias": body.alias, "canonical_entity": canonical_entity})
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="This alias was assigned by another request; refresh and try again")
    db.refresh(item)
    return {"id": item.id, "canonical_entity": item.canonical_entity, "alias": item.alias, "created_at": item.created_at}


@app.delete("/api/entity-aliases/{alias_id}")
def delete_entity_alias(alias_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    item = db.get(EntityAlias, alias_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Entity alias not found")
    removed = {"alias": item.alias, "canonical_entity": item.canonical_entity}
    db.delete(item)
    activity(db, user.id, "entity_alias_removed", f"Removed {item.alias} as an alias for {item.canonical_entity}", removed)
    db.commit()
    return {"deleted": True, "id": alias_id}


@app.get("/api/dependencies")
def list_dependencies(db: Session = Depends(get_db), user: User = Depends(current_user)):
    rows = db.scalars(select(Dependency).where(Dependency.user_id == user.id)).all()
    return {"items": [{"id": d.id, "parent": memory_view(db.get(Memory, d.parent_memory_id)), "dependent": memory_view(db.get(Memory, d.dependent_memory_id)), "relationship": d.relationship, "status": d.status, "reviewed_at": d.reviewed_at, "review_note": d.review_note, "created_at": d.created_at} for d in rows]}


@app.post("/api/dependencies", status_code=201)
def add_dependency(body: DependencyCreate, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if body.parent_memory_id == body.dependent_memory_id: raise HTTPException(status_code=422, detail="A memory cannot depend on itself")
    parent, dependent = db.get(Memory, body.parent_memory_id), db.get(Memory, body.dependent_memory_id)
    if not parent or parent.user_id != user.id or not dependent or dependent.user_id != user.id: raise HTTPException(status_code=404, detail="Both memories must exist in your account")
    exists = db.scalar(select(Dependency).where(Dependency.user_id == user.id, Dependency.parent_memory_id == parent.id, Dependency.dependent_memory_id == dependent.id))
    if exists: raise HTTPException(status_code=409, detail="This dependency already exists")
    edges: dict[int, list[int]] = defaultdict(list)
    for p_id, d_id in db.execute(select(Dependency.parent_memory_id, Dependency.dependent_memory_id).where(Dependency.user_id == user.id)).all():
        edges[p_id].append(d_id)
    stack, seen = [dependent.id], set()
    while stack:
        node = stack.pop()
        if node == parent.id:
            raise HTTPException(status_code=422, detail="This link would create a loop: the parent already depends on this memory, directly or indirectly")
        if node not in seen:
            seen.add(node)
            stack.extend(edges.get(node, []))
    dep = Dependency(user_id=user.id, parent_memory_id=parent.id, dependent_memory_id=dependent.id, relationship=body.relationship)
    db.add(dep)
    activity(db, user.id, "dependency_added", f"Linked memory {dependent.id} to {parent.id}", {"parent_memory_id": parent.id, "dependent_memory_id": dependent.id})
    db.commit()
    db.refresh(dep)
    return {"id": dep.id, "parent_memory_id": dep.parent_memory_id, "dependent_memory_id": dep.dependent_memory_id, "status": dep.status}


@app.delete("/api/dependencies/{dependency_id}")
def delete_dependency(dependency_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    dep = db.get(Dependency, dependency_id)
    if not dep or dep.user_id != user.id: raise HTTPException(status_code=404, detail="Dependency not found")
    db.delete(dep)
    db.commit()
    return {"deleted": True, "id": dependency_id}


@app.post("/api/dependencies/{dependency_id}/revalidate")
def revalidate_dependency(dependency_id: int, body: DependencyReview, db: Session = Depends(get_db), user: User = Depends(current_user)):
    dep = db.get(Dependency, dependency_id)
    if not dep or dep.user_id != user.id: raise HTTPException(status_code=404, detail="Dependency not found")
    dep.status = "verified"
    dep.reviewed_at = utcnow()
    dep.review_note = body.note
    activity(db, user.id, "dependency_revalidated", f"Revalidated dependency {dependency_id}", {"dependency_id": dependency_id, "note": body.note})
    db.commit()
    return {"id": dep.id, "status": dep.status, "reviewed_at": dep.reviewed_at, "review_note": dep.review_note}


@app.post("/api/search")
def search(body: SearchRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    result = answer_question(db, user.id, body.question, body.as_of)
    activity(db, user.id, "memory_search", body.question, {"memory_ids": [m["id"] for m in result["memories"]]})
    db.commit()
    return {**result, "processing_mode": "deterministic_structured_retrieval", "llm_available": bool(settings.openai_api_key)}


@app.post("/api/chat")
def chat(body: ChatRequest, db: Session = Depends(get_db), user: User = Depends(current_user)):
    """Answer from verified memory, or learn the statements in the message through the decision engine."""
    history = [t.model_dump() for t in body.history]
    try:
        if chat_service.is_question(body.message):
            result = chat_service.answer(db, user.id, body.message, history, body.as_of)
            activity(db, user.id, "memory_chat", body.message, {"mode": "answer", "memory_ids": [c["id"] for c in result["citations"]]})
        else:
            result = chat_service.learn(db, user.id, body.message)
            activity(db, user.id, "memory_chat", body.message, {"mode": "learned", "memory_ids": [o["memory"]["id"] for o in result["outcomes"]]})
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        logger.exception("Memory chat failed")
        raise HTTPException(status_code=500, detail="The chat message could not be processed; nothing was saved")
    return {**result, "llm_available": bool(settings.openai_api_key)}


@app.get("/api/benchmark")
def benchmark(user: User = Depends(current_user)):
    """Reproducible accuracy comparison against naive memory strategies (isolated, deterministic)."""
    return run_benchmark()


@app.get("/api/dashboard/stats")
def dashboard_stats(db: Session = Depends(get_db), user: User = Depends(current_user)):
    now = utcnow()
    start = now.date() - timedelta(days=6)
    memories = db.scalars(select(Memory).where(Memory.user_id == user.id)).all()
    conflicts = db.scalars(select(Conflict).where(Conflict.user_id == user.id)).all()
    activities = db.scalars(select(Activity).where(Activity.user_id == user.id).order_by(Activity.created_at.desc()).limit(12)).all()
    daily_rows = db.execute(select(func.date(Activity.created_at), func.count(Activity.id)).where(Activity.user_id == user.id, Activity.created_at >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc)).group_by(func.date(Activity.created_at))).all()
    daily_counts = {str(day): count for day, count in daily_rows}
    active = [m for m in memories if m.status in {"active", "future"} and (m.valid_from is None or as_utc(m.valid_from) <= now) and (m.valid_to is None or now < as_utc(m.valid_to))]
    return {"total_memories": len(memories), "active_memories": len(active), "historical_memories": sum(m.status == "historical" for m in memories), "superseded_memories": sum(m.superseded_at is not None for m in memories), "pending_conflicts": sum(c.status == "pending" for c in conflicts), "resolved_conflicts": sum(c.status == "resolved" for c in conflicts), "rejected_memories": sum(m.status == "rejected" for m in memories), "source_count": db.scalar(select(func.count(Source.id)).where(Source.user_id == user.id)) or 0, "average_confidence": round(sum(m.confidence for m in memories) / len(memories), 3) if memories else 0, "activity_by_day": [{"date": (start + timedelta(days=offset)).isoformat(), "count": daily_counts.get((start + timedelta(days=offset)).isoformat(), 0)} for offset in range(7)], "recent_activity": [{"id": a.id, "event_type": a.event_type, "message": a.message, "payload": a.payload, "created_at": a.created_at} for a in activities], "status_breakdown": {s: sum(m.status == s for m in memories) for s in sorted({m.status for m in memories})}}


@app.get("/api/analytics/confidence")
def confidence_analytics(db: Session = Depends(get_db), user: User = Depends(current_user)):
    memories = db.scalars(select(Memory).options(joinedload(Memory.source)).where(Memory.user_id == user.id)).unique().all()
    return {"items": [{"memory_id": m.id, "entity": m.entity, "value": m.value, "confidence": m.confidence, "factors": m.confidence_factors, "source_reliability": m.source.reliability if m.source else None, "verification_status": m.verification_status, "status": m.status} for m in memories], "average": round(sum(m.confidence for m in memories) / len(memories), 3) if memories else 0}


@app.get("/api/activity")
def list_activity(page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200), db: Session = Depends(get_db), user: User = Depends(current_user)):
    stmt = select(Activity).where(Activity.user_id == user.id).order_by(Activity.created_at.desc())
    total = db.scalar(select(func.count(Activity.id)).where(Activity.user_id == user.id)) or 0
    items = db.scalars(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [{"id": a.id, "event_type": a.event_type, "message": a.message, "payload": a.payload, "created_at": a.created_at} for a in items], "total": total}


@app.get("/api/settings")
def get_settings(user: User = Depends(current_user)):
    is_demo = user.email == "demo@memorymesh.com" or bool((user.settings or {}).get("demo_seeded"))
    return {
        "display_name": user.display_name,
        "email": user.email,
        "auth_provider": user.auth_provider or ("demo" if is_demo else "local"),
        "is_demo": is_demo,
        "settings": user.settings or {},
        "processing_mode": "deterministic_rules" if not settings.openai_api_key else "rules_with_optional_openai",
        "ai_provider_configured": bool(settings.openai_api_key),
        "google_oauth_configured": settings.google_oauth_configured,
        "embedding_model": settings.embedding_model,
    }


@app.put("/api/settings")
def update_settings(body: dict, db: Session = Depends(get_db), user: User = Depends(current_user)):
    if "display_name" in body:
        name = body["display_name"]
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 120:
            raise HTTPException(status_code=422, detail="Display name must be 1 to 120 characters")
        user.display_name = name.strip()
    if "settings" in body:
        incoming = body["settings"]
        if not isinstance(incoming, dict): raise HTTPException(status_code=422, detail="settings must be an object")
        if len(json.dumps(incoming, default=str)) > MAX_SETTINGS_BYTES:
            raise HTTPException(status_code=413, detail=f"Settings must be at most {MAX_SETTINGS_BYTES // 1000} KB")
        current = user.settings or {}
        merged = {k: v for k, v in incoming.items() if k not in SERVER_MANAGED_SETTINGS}
        merged.update({k: current[k] for k in SERVER_MANAGED_SETTINGS if k in current})
        user.settings = merged
    db.commit()
    return {"display_name": user.display_name, "settings": {k: v for k, v in (user.settings or {}).items() if k not in SERVER_MANAGED_SETTINGS}}


@app.get("/")
def root():
    return {"name": "MemoryMesh", "description": "Conflict-aware long-term AI memory", "docs": "/docs", "health": "/api/health"}

