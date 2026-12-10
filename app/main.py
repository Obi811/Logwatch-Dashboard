"""LogWatch Dashboard – zentrale FastAPI-Anwendung.

Serverseitig gerendert (Jinja2). Interner Admin-Login (Session-Cookie), eine
Upload-API für die Windows-Clients (Token-geschützt, KEIN Login), Fehler-Historie,
Kopier-Erkennung und Auswertungen.
"""
from __future__ import annotations

import json
import logging
import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, Form, HTTPException, Request, UploadFile
from fastapi.responses import (
    FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from .auth import (
    current_user, hash_password, login_user, logout_user, verify_password,
)
from .api import router as api_router
from .crypto import encrypt
from .db import SessionLocal, get_db
from .deletion import hard_delete_customer
from . import anonymize
from . import export_data
from .login_guard import LoginRateLimiter, audit_login, client_key
from . import mailer
from .models import (
    DIGEST_INTERVALS, DIGEST_NONE, ROLE_ADMIN, ROLE_KUNDE, ROLE_USER, ROLES,
    STATUS_CLOSED, STATUS_OPEN,
    Comment, Customer, ErrorCode, ErrorReport, HardwareFingerprint, Machine,
    SmtpSettings, SpindleRuntime, SpindleSpeedRuntime, ToolRuntime, User,
)
from .settings import get_settings
from .version_check import cached_update_check

_settings = get_settings()
_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
logger = logging.getLogger("logwatch.main")

# /docs + /openapi.json sind aktiv, damit App-Entwickler eine klare API-Referenz
# haben (Swagger-UI). Das Web-UI bleibt unverändert session-basiert.
app = FastAPI(
    title="LogWatch Dashboard",
    description="Dashboard-Weboberfläche plus App-/REST-API unter `/api/v1`.",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)
app.add_middleware(
    SessionMiddleware,
    secret_key=_settings.secret_key,
    max_age=60 * 60 * 12,
    # Secure-Flag für das Session-Cookie (nur über HTTPS senden). Hinter HTTPS
    # (cPanel/Produktiv) via SESSION_COOKIE_SECURE=1 aktivieren; Default aus,
    # damit lokaler/HTTP-Zugriff (z.B. VM-Healthcheck) weiter funktioniert.
    https_only=_settings.session_cookie_secure,
    # SameSite-Attribut (CSRF-Abschwächung), konfigurierbar über
    # SESSION_COOKIE_SAMESITE (Standard "lax").
    same_site=_settings.session_cookie_samesite,
)

# CORS für die App-/REST-API: erlaubt Zugriff aus einer mobilen App o.ä. von einer
# anderen Origin. Erlaubte Origins über API_CORS_ORIGINS konfigurierbar.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_settings.api_cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Proxy-Header auswerten (X-Forwarded-Proto/-For): sorgt dafür, dass hinter einem
# Reverse-Proxy (nginx auf der VM) bzw. hinter Apache/Passenger (cPanel) das
# korrekte Schema (https) erkannt wird – wichtig für absolute URLs und das
# Secure-Cookie-Verhalten. trusted_hosts="*", da der direkte Peer immer der
# vorgelagerte, vertrauenswürdige Proxy ist.
app.add_middleware(ProxyHeadersMiddleware, trusted_hosts="*")

# Schutz gegen Host-Header-Spoofing. Standard "*" (alle Hosts) erhält das
# bisherige Verhalten; produktiv über ALLOWED_HOSTS einschränken.
if _settings.allowed_hosts != ["*"]:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=_settings.allowed_hosts)

# App-/REST-API (JSON, Token-Auth) einhängen.
app.include_router(api_router)

templates = Jinja2Templates(directory=os.path.join(_BASE_DIR, "templates"))


def _hms(seconds) -> str:
    """Jinja-Filter: Sekunden → ``HH:MM:SS`` (Stunden dürfen > 24 sein)."""
    try:
        total = int(seconds or 0)
    except (TypeError, ValueError):
        total = 0
    if total < 0:
        total = 0
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


templates.env.filters["hms"] = _hms
app.mount("/static", StaticFiles(directory=os.path.join(_BASE_DIR, "static")), name="static")

# Login-Härtung: prozessinterner Rate-Limiter (Brute-Force-Schutz). Mit
# LOGIN_MAX_ATTEMPTS=0 deaktiviert (bisheriges Verhalten).
_login_limiter = LoginRateLimiter(
    max_attempts=_settings.login_max_attempts,
    lockout_seconds=_settings.login_lockout_seconds,
)


# ----------------------------------------------------------------------------
# Hilfsfunktionen / Auth
# ----------------------------------------------------------------------------
class NotAuthenticated(Exception):
    """Wird geworfen, wenn eine geschützte Seite ohne Login aufgerufen wird."""


class Forbidden(Exception):
    """Wird geworfen, wenn eine Admin-Seite von einem Nicht-Admin aufgerufen wird."""


def require_user(request: Request) -> str:
    user = current_user(request)
    if not user:
        raise NotAuthenticated()
    return user


def require_admin(request: Request, db: Session = Depends(get_db)) -> User:
    """Dependency: verlangt eine angemeldete Sitzung MIT Admin-Rolle.

    Liefert das ``User``-Objekt des eingeloggten Admins. Nicht angemeldet →
    Weiterleitung zum Login; angemeldet aber keine Admin-Rolle → Flash-Fehler
    und Weiterleitung zur Startseite (``Forbidden``).
    """
    username = current_user(request)
    if not username:
        raise NotAuthenticated()
    u = db.scalar(select(User).where(User.username == username))
    if u is None:
        raise NotAuthenticated()
    if u.role != ROLE_ADMIN:
        raise Forbidden()
    return u


def require_user_obj(request: Request, db: Session = Depends(get_db)) -> User:
    """Dependency: liefert das ``User``-Objekt der angemeldeten Sitzung.

    Wird für die Rollen-/Kunden-Sichtbarkeit (Scoping) benötigt. Nicht angemeldet
    oder Benutzer gelöscht → ``NotAuthenticated`` (Redirect zum Login)."""
    username = current_user(request)
    if not username:
        raise NotAuthenticated()
    u = db.scalar(select(User).where(User.username == username))
    if u is None:
        raise NotAuthenticated()
    return u


def _kunde_machine_ids(db: Session, user_obj: User) -> list[str]:
    """Maschinen-IDs, die ein Kunden-Login sehen darf (seines Kunden)."""
    if user_obj.customer_id is None:
        return []
    rows = db.execute(
        select(Machine.machine_id).where(Machine.customer_id == user_obj.customer_id)
    ).scalars().all()
    return list(rows)


def _scoped_machine_ids(db: Session, user_obj: User) -> list[str] | None:
    """Erlaubte Maschinen-IDs für den Benutzer.

    ``None`` bedeutet „keine Einschränkung" (Admin/Benutzer sehen alles). Für die
    Rolle ``kunde`` wird die Liste der eigenen Maschinen zurückgegeben (ggf. leer).
    """
    if user_obj.role == ROLE_KUNDE:
        return _kunde_machine_ids(db, user_obj)
    return None


def _assert_report_visible(db: Session, user_obj: User, report: ErrorReport) -> None:
    """Wirft ``Forbidden``, wenn ein Kunde einen fremden Bericht öffnen will."""
    allowed = _scoped_machine_ids(db, user_obj)
    if allowed is not None and report.machine_id not in allowed:
        raise Forbidden()


def require_not_kunde(request: Request, db: Session = Depends(get_db)) -> User:
    """Dependency für Seiten, die Kunden nicht sehen dürfen (z.B. Warnungen)."""
    u = require_user_obj(request, db)
    if u.role == ROLE_KUNDE:
        raise Forbidden()
    return u


@app.exception_handler(NotAuthenticated)
async def _not_auth_handler(request: Request, exc: NotAuthenticated):
    return RedirectResponse("/login", status_code=303)


@app.exception_handler(Forbidden)
async def _forbidden_handler(request: Request, exc: Forbidden):
    flash(request, "Diese Seite ist nur für Administratoren zugänglich.", "error")
    return RedirectResponse("/", status_code=303)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


_FLASH_KEY = "_flash"


def flash(request: Request, message: str, category: str = "success") -> None:
    """Hinterlegt eine einmalige Meldung in der Session (Post/Redirect/Get)."""
    msgs = request.session.get(_FLASH_KEY, [])
    msgs.append({"message": message, "category": category})
    request.session[_FLASH_KEY] = msgs


def _pop_flashes(request: Request) -> list[dict]:
    """Liest und entfernt die Flash-Meldungen aus der Session."""
    msgs = request.session.pop(_FLASH_KEY, [])
    return msgs if isinstance(msgs, list) else []


def _role_of_username(username: str | None) -> str | None:
    """Liefert die Rolle eines Benutzers (per kurzlebiger Session) oder ``None``."""
    if not username:
        return None
    db = SessionLocal()
    try:
        u = db.scalar(select(User).where(User.username == username))
        return u.role if u else None
    finally:
        db.close()


def _is_admin_username(username: str | None) -> bool:
    """Prüft (per kurzlebiger Session), ob ``username`` die Admin-Rolle hat."""
    return _role_of_username(username) == ROLE_ADMIN


def _ctx(request: Request, user: str, **extra) -> dict:
    role = _role_of_username(user)
    ctx = {
        "request": request,
        "user": user,
        "is_admin": role == ROLE_ADMIN,
        "is_kunde": role == ROLE_KUNDE,
        "flashes": _pop_flashes(request),
        "update": cached_update_check(
            enabled=_settings.update_check_enabled,
            token=_settings.github_pat or None,
        ),
    }
    ctx.update(extra)
    return ctx


def _machine_has_copy_warning(db: Session, machine_id: str) -> bool:
    """True, wenn für eine Maschine >= 2 unterschiedliche Hardware-IDs bekannt sind."""
    n = db.scalar(
        select(func.count(func.distinct(HardwareFingerprint.hardware_id)))
        .where(HardwareFingerprint.machine_id == machine_id)
        .where(HardwareFingerprint.hardware_id != "")
    )
    return (n or 0) >= 2


def _machines_with_copy_warning(db: Session) -> list[str]:
    """Liste aller Maschinen-IDs mit >= 2 verschiedenen Hardware-IDs."""
    rows = db.execute(
        select(HardwareFingerprint.machine_id)
        .where(HardwareFingerprint.hardware_id != "")
        .group_by(HardwareFingerprint.machine_id)
        .having(func.count(func.distinct(HardwareFingerprint.hardware_id)) >= 2)
    ).all()
    return [r[0] for r in rows]


# ----------------------------------------------------------------------------
# Healthcheck
# ----------------------------------------------------------------------------
@app.get("/healthz")
def healthz():
    return {"status": "ok"}


# ----------------------------------------------------------------------------
# Login / Logout
# ----------------------------------------------------------------------------
@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if current_user(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"request": request, "error": None})


@app.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    client_ip = request.client.host if request.client else None
    key = client_key(client_ip, username)

    # 1) Brute-Force-Sperre prüfen (sofern aktiviert).
    allowed, retry_after = _login_limiter.check(key)
    if not allowed:
        minutes = max(1, retry_after // 60)
        audit_login(username, client_ip, success=False, reason="gesperrt",
                    audit_log_path=_settings.login_audit_log)
        return templates.TemplateResponse(
            request,
            "login.html",
            {"request": request,
             "error": "Zu viele Fehlversuche. Bitte versuchen Sie es in etwa "
                      f"{minutes} Minute(n) erneut."},
            status_code=429,
            headers={"Retry-After": str(retry_after)},
        )

    user = db.scalar(select(User).where(User.username == username))
    if user and verify_password(password, user.password_hash):
        _login_limiter.register_success(key)
        audit_login(username, client_ip, success=True,
                    audit_log_path=_settings.login_audit_log)
        login_user(request, user.username)
        return RedirectResponse("/", status_code=303)

    # 2) Fehlversuch verbuchen + protokollieren.
    _login_limiter.register_failure(key)
    audit_login(username, client_ip, success=False, reason="falsche-daten",
                audit_log_path=_settings.login_audit_log)
    return templates.TemplateResponse(
        request,
        "login.html",
        {"request": request, "error": "Benutzername oder Passwort ist falsch."},
        status_code=401,
    )


@app.get("/logout")
def logout(request: Request):
    logout_user(request)
    return RedirectResponse("/login", status_code=303)


# ----------------------------------------------------------------------------
# Benutzerverwaltung (nur eingeloggte Admins/Mitarbeiter)
# ----------------------------------------------------------------------------
_USERNAME_RE = re.compile(r"^[A-Za-z0-9._@+-]{3,100}$")
_MIN_PASSWORD_LEN = 8


def _admin_count(db: Session) -> int:
    """Anzahl der Benutzer mit Admin-Rolle (für den Letzter-Admin-Schutz)."""
    return db.scalar(
        select(func.count(User.id)).where(User.role == ROLE_ADMIN)) or 0


@app.get("/users", response_class=HTMLResponse)
def users_list(request: Request, admin: User = Depends(require_admin),
               db: Session = Depends(get_db)):
    users = db.execute(select(User).order_by(User.username)).scalars().all()
    customers = db.execute(select(Customer).order_by(Customer.name)).scalars().all()
    return templates.TemplateResponse(request, "users.html", _ctx(
        request, admin.username, users=users, customers=customers,
        min_pw_len=_MIN_PASSWORD_LEN,
        ROLE_ADMIN=ROLE_ADMIN, ROLE_USER=ROLE_USER, ROLE_KUNDE=ROLE_KUNDE))


@app.post("/users/create")
def users_create(request: Request,
                 username: str = Form(...),
                 password: str = Form(...),
                 password2: str = Form(...),
                 role: str = Form(ROLE_USER),
                 customer_id: str = Form(""),
                 admin: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    username = (username or "").strip()
    if not _USERNAME_RE.match(username):
        flash(request, "Ungültiger Benutzername: 3–100 Zeichen, erlaubt sind "
                       "Buchstaben, Ziffern und . _ @ + -", "error")
        return RedirectResponse("/users", status_code=303)
    if role not in ROLES:
        flash(request, "Ungültige Rolle.", "error")
        return RedirectResponse("/users", status_code=303)
    # Für ein Kunden-Login muss ein gültiger Kunde ausgewählt sein.
    cust_fk = None
    if role == ROLE_KUNDE:
        cid = (customer_id or "").strip()
        customer = db.get(Customer, int(cid)) if cid.isdigit() else None
        if customer is None:
            flash(request, "Für ein Kunden-Login muss ein gültiger Kunde "
                           "ausgewählt werden.", "error")
            return RedirectResponse("/users", status_code=303)
        cust_fk = customer.id
    if len(password) < _MIN_PASSWORD_LEN:
        flash(request, f"Das Passwort muss mindestens {_MIN_PASSWORD_LEN} "
                       "Zeichen lang sein.", "error")
        return RedirectResponse("/users", status_code=303)
    if password != password2:
        flash(request, "Die beiden Passwörter stimmen nicht überein.", "error")
        return RedirectResponse("/users", status_code=303)
    exists = db.scalar(select(User).where(func.lower(User.username) == username.lower()))
    if exists is not None:
        flash(request, f"Der Benutzer „{username}“ existiert bereits.", "error")
        return RedirectResponse("/users", status_code=303)

    db.add(User(username=username, password_hash=hash_password(password),
                role=role, customer_id=cust_fk))
    db.commit()
    rolle = {ROLE_ADMIN: "Administrator", ROLE_KUNDE: "Kunde"}.get(role, "Benutzer")
    flash(request, f"Benutzer „{username}“ ({rolle}) wurde angelegt.", "success")
    return RedirectResponse("/users", status_code=303)


@app.post("/users/{user_id}/password")
def users_change_password(user_id: int, request: Request,
                          password: str = Form(...),
                          password2: str = Form(...),
                          admin: User = Depends(require_admin),
                          db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    if len(password) < _MIN_PASSWORD_LEN:
        flash(request, f"Das Passwort muss mindestens {_MIN_PASSWORD_LEN} "
                       "Zeichen lang sein.", "error")
        return RedirectResponse("/users", status_code=303)
    if password != password2:
        flash(request, "Die beiden Passwörter stimmen nicht überein.", "error")
        return RedirectResponse("/users", status_code=303)
    target.password_hash = hash_password(password)
    db.commit()
    flash(request, f"Passwort für „{target.username}“ wurde geändert.", "success")
    return RedirectResponse("/users", status_code=303)


@app.post("/users/{user_id}/role")
def users_change_role(user_id: int, request: Request,
                      role: str = Form(...),
                      admin: User = Depends(require_admin),
                      db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    if role not in ROLES:
        flash(request, "Ungültige Rolle.", "error")
        return RedirectResponse("/users", status_code=303)
    # Kunden-Logins werden über das Anlegen-Formular (mit Kundenzuordnung) erstellt,
    # nicht per Inline-Rollenwechsel.
    if role == ROLE_KUNDE:
        flash(request, "Kunden-Logins bitte über „Benutzer anlegen“ mit "
                       "Kundenauswahl erstellen.", "error")
        return RedirectResponse("/users", status_code=303)
    # Letzter-Admin-Schutz: der einzige verbleibende Admin darf nicht herabgestuft
    # werden, sonst käme niemand mehr an die Benutzerverwaltung.
    if (target.role == ROLE_ADMIN and role != ROLE_ADMIN
            and _admin_count(db) <= 1):
        flash(request, "Der letzte verbleibende Administrator kann nicht "
                       "herabgestuft werden.", "error")
        return RedirectResponse("/users", status_code=303)
    if target.role == role:
        flash(request, f"„{target.username}“ hat diese Rolle bereits.", "error")
        return RedirectResponse("/users", status_code=303)
    target.role = role
    db.commit()
    rolle = "Administrator" if role == ROLE_ADMIN else "Benutzer"
    flash(request, f"Rolle von „{target.username}“ auf {rolle} geändert.", "success")
    return RedirectResponse("/users", status_code=303)


@app.post("/users/{user_id}/delete")
def users_delete(user_id: int, request: Request,
                 admin: User = Depends(require_admin),
                 db: Session = Depends(get_db)):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Benutzer nicht gefunden")
    if target.username == admin.username:
        flash(request, "Du kannst dein eigenes Konto nicht löschen.", "error")
        return RedirectResponse("/users", status_code=303)
    total = db.scalar(select(func.count(User.id))) or 0
    if total <= 1:
        flash(request, "Der letzte verbleibende Benutzer kann nicht gelöscht werden.", "error")
        return RedirectResponse("/users", status_code=303)
    # Letzter-Admin-Schutz: den einzigen Admin nicht löschen.
    if target.role == ROLE_ADMIN and _admin_count(db) <= 1:
        flash(request, "Der letzte verbleibende Administrator kann nicht "
                       "gelöscht werden.", "error")
        return RedirectResponse("/users", status_code=303)
    name = target.username
    db.delete(target)
    db.commit()
    flash(request, f"Benutzer „{name}“ wurde gelöscht.", "success")
    return RedirectResponse("/users", status_code=303)


# ----------------------------------------------------------------------------
# Übersicht (Dashboard-Startseite)
# ----------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
def overview(request: Request, user_obj: User = Depends(require_user_obj),
             db: Session = Depends(get_db)):
    user = user_obj.username
    scope = _scoped_machine_ids(db, user_obj)

    mstmt = select(func.count(Machine.machine_id))
    open_stmt = select(func.count(ErrorReport.id)).where(ErrorReport.status == STATUS_OPEN)
    closed_stmt = select(func.count(ErrorReport.id)).where(ErrorReport.status == STATUS_CLOSED)
    recent_stmt = select(ErrorReport).order_by(ErrorReport.received_at.desc()).limit(10)
    if scope is not None:
        mstmt = mstmt.where(Machine.machine_id.in_(scope))
        open_stmt = open_stmt.where(ErrorReport.machine_id.in_(scope))
        closed_stmt = closed_stmt.where(ErrorReport.machine_id.in_(scope))
        recent_stmt = select(ErrorReport).where(ErrorReport.machine_id.in_(scope))\
            .order_by(ErrorReport.received_at.desc()).limit(10)

    machine_count = db.scalar(mstmt) or 0
    open_count = db.scalar(open_stmt) or 0
    closed_count = db.scalar(closed_stmt) or 0
    # Kopier-Warnungen zeigen wir Kunden nicht an.
    warn_machines = [] if scope is not None else _machines_with_copy_warning(db)

    recent = db.execute(recent_stmt).scalars().all()

    return templates.TemplateResponse(request, "overview.html", _ctx(
        request, user,
        machine_count=machine_count,
        open_count=open_count,
        closed_count=closed_count,
        warn_count=len(warn_machines),
        recent=recent,
    ))


# ----------------------------------------------------------------------------
# Maschinen
# ----------------------------------------------------------------------------
@app.get("/machines", response_class=HTMLResponse)
def machines_list(request: Request, user_obj: User = Depends(require_user_obj),
                  q: str = "", db: Session = Depends(get_db)):
    user = user_obj.username
    scope = _scoped_machine_ids(db, user_obj)
    stmt = select(Machine).order_by(Machine.last_seen.desc())
    if scope is not None:
        stmt = stmt.where(Machine.machine_id.in_(scope))
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where((Machine.machine_id.ilike(like)) | (Machine.company.ilike(like)))
    machines = db.execute(stmt).scalars().all()

    warn_set = set() if scope is not None else set(_machines_with_copy_warning(db))
    rows = []
    for m in machines:
        open_n = db.scalar(
            select(func.count(ErrorReport.id))
            .where(ErrorReport.machine_id == m.machine_id)
            .where(ErrorReport.status == STATUS_OPEN)) or 0
        total_n = db.scalar(
            select(func.count(ErrorReport.id))
            .where(ErrorReport.machine_id == m.machine_id)) or 0
        rows.append({"m": m, "open": open_n, "total": total_n,
                     "warn": m.machine_id in warn_set})
    return templates.TemplateResponse(request, "machines.html", _ctx(
        request, user, rows=rows, q=q))


@app.get("/machines/{machine_id}", response_class=HTMLResponse)
def machine_detail(machine_id: str, request: Request,
                   user_obj: User = Depends(require_user_obj), db: Session = Depends(get_db)):
    user = user_obj.username
    scope = _scoped_machine_ids(db, user_obj)
    if scope is not None and machine_id not in scope:
        raise Forbidden()
    machine = db.get(Machine, machine_id)
    if not machine:
        raise HTTPException(status_code=404, detail="Maschine nicht gefunden")
    fingerprints = db.execute(
        select(HardwareFingerprint)
        .where(HardwareFingerprint.machine_id == machine_id)
        .order_by(HardwareFingerprint.last_seen.desc())
    ).scalars().all()
    reports = db.execute(
        select(ErrorReport)
        .where(ErrorReport.machine_id == machine_id)
        .order_by(ErrorReport.received_at.desc())
    ).scalars().all()
    tool_runtimes = db.execute(
        select(ToolRuntime)
        .where(ToolRuntime.machine_id == machine_id)
        .order_by(ToolRuntime.tool_no)
    ).scalars().all()
    tools_updated_at = max((t.updated_at for t in tool_runtimes), default=None)

    # Spindel-Laufzeiten (Gesamt je Spindel) + Drehzahl-Aufschlüsselung laden.
    spindle_runtimes = db.execute(
        select(SpindleRuntime)
        .where(SpindleRuntime.machine_id == machine_id)
        .order_by(SpindleRuntime.spindle_no)
    ).scalars().all()
    speed_rows = db.execute(
        select(SpindleSpeedRuntime)
        .where(SpindleSpeedRuntime.machine_id == machine_id)
        .order_by(SpindleSpeedRuntime.runtime_s.desc())
    ).scalars().all()
    # Drehzahl-Zeilen je Spindel-Nummer gruppieren (bereits nach runtime_s absteigend).
    spindle_speeds: dict[int, list[SpindleSpeedRuntime]] = {}
    for sr in speed_rows:
        spindle_speeds.setdefault(sr.spindle_no, []).append(sr)

    return templates.TemplateResponse(request, "machine_detail.html", _ctx(
        request, user,
        machine=machine,
        fingerprints=fingerprints,
        reports=reports,
        tool_runtimes=tool_runtimes,
        tools_updated_at=tools_updated_at,
        spindle_runtimes=spindle_runtimes,
        spindle_speeds=spindle_speeds,
        warn=_machine_has_copy_warning(db, machine_id),
    ))


@app.post("/machines/{machine_id}/notify-tool-runtime")
def machine_set_notify_tool_runtime(machine_id: str, request: Request,
                                    notify_tool_runtime: str = Form(""),
                                    admin: User = Depends(require_admin),
                                    db: Session = Depends(get_db)):
    """Schaltet die E-Mail-Benachrichtigung bei Laufzeitüberschreitung um (Admin)."""
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise HTTPException(status_code=404, detail="Maschine nicht gefunden")
    enabled = (notify_tool_runtime or "").strip() in ("1", "on", "true", "yes")
    machine.notify_tool_runtime = enabled
    db.commit()
    if enabled:
        flash(request, "E-Mail-Benachrichtigung bei Laufzeitüberschreitung "
                       "aktiviert.", "success")
    else:
        flash(request, "E-Mail-Benachrichtigung bei Laufzeitüberschreitung "
                       "deaktiviert.", "success")
    return RedirectResponse(f"/machines/{machine_id}", status_code=303)


@app.post("/machines/{machine_id}/teamviewer-id")
def machine_set_teamviewer_id(machine_id: str, request: Request,
                              teamviewer_id: str = Form(""),
                              admin: User = Depends(require_admin),
                              db: Session = Depends(get_db)):
    """Setzt/ändert die TeamViewer-ID einer Maschine (nur Admin)."""
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise HTTPException(status_code=404, detail="Maschine nicht gefunden")
    value = (teamviewer_id or "").strip()[:64]
    machine.teamviewer_id = value
    db.commit()
    if value:
        flash(request, "TeamViewer-ID gespeichert.", "success")
    else:
        flash(request, "TeamViewer-ID entfernt.", "success")
    return RedirectResponse(f"/machines/{machine_id}", status_code=303)


# ----------------------------------------------------------------------------
# Fehlerberichte (Historie)
# ----------------------------------------------------------------------------
@app.get("/reports", response_class=HTMLResponse)
def reports_list(request: Request, user_obj: User = Depends(require_user_obj),
                 status: str = "", machine_id: str = "", company: str = "",
                 db: Session = Depends(get_db)):
    user = user_obj.username
    scope = _scoped_machine_ids(db, user_obj)
    stmt = select(ErrorReport)
    if scope is not None:
        stmt = stmt.where(ErrorReport.machine_id.in_(scope))
    if status in (STATUS_OPEN, STATUS_CLOSED):
        stmt = stmt.where(ErrorReport.status == status)
    if machine_id.strip():
        stmt = stmt.where(ErrorReport.machine_id == machine_id.strip())
    if company.strip():
        like = f"%{company.strip()}%"
        stmt = stmt.join(Machine, Machine.machine_id == ErrorReport.machine_id)\
            .where(Machine.company.ilike(like))
    stmt = stmt.order_by(ErrorReport.received_at.desc()).limit(500)
    reports = db.execute(stmt).scalars().all()

    # Firma je Report für die Anzeige nachladen
    companies = {m.machine_id: m.company for m in db.execute(select(Machine)).scalars().all()}
    return templates.TemplateResponse(request, "reports.html", _ctx(
        request, user,
        reports=reports,
        companies=companies,
        status=status,
        machine_id=machine_id,
        company=company,
        STATUS_OPEN=STATUS_OPEN,
        STATUS_CLOSED=STATUS_CLOSED,
    ))


@app.get("/reports/{report_id}", response_class=HTMLResponse)
def report_detail(report_id: int, request: Request,
                  user_obj: User = Depends(require_user_obj), db: Session = Depends(get_db)):
    user = user_obj.username
    report = db.get(ErrorReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Fehlerbericht nicht gefunden")
    _assert_report_visible(db, user_obj, report)
    machine = db.get(Machine, report.machine_id)
    lines = report.error_lines.split("\n") if report.error_lines else []
    comments = db.execute(
        select(Comment).where(Comment.report_id == report_id)
        .order_by(Comment.created_at)
    ).scalars().all()
    # Autor-Benutzernamen für die Anzeige (auch wenn ein Autor zwischenzeitlich
    # gelöscht wurde, zeigt das Template dann „unbekannt“).
    me = db.scalar(select(User).where(User.username == user))
    return templates.TemplateResponse(request, "report_detail.html", _ctx(
        request, user,
        report=report,
        machine=machine,
        lines=lines,
        comments=comments,
        current_user_id=(me.id if me else None),
        STATUS_OPEN=STATUS_OPEN,
        STATUS_CLOSED=STATUS_CLOSED,
    ))


@app.post("/reports/{report_id}/comments")
def comment_add(report_id: int, request: Request,
                body: str = Form(...), user_obj: User = Depends(require_not_kunde),
                db: Session = Depends(get_db)):
    report = db.get(ErrorReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Fehlerbericht nicht gefunden")
    me = user_obj
    text_body = (body or "").strip()
    if not text_body:
        flash(request, "Der Kommentar darf nicht leer sein.", "error")
        return RedirectResponse(f"/reports/{report_id}", status_code=303)
    db.add(Comment(report_id=report_id, user_id=me.id, body=text_body))
    db.commit()
    flash(request, "Kommentar wurde hinzugefügt.", "success")
    return RedirectResponse(f"/reports/{report_id}", status_code=303)


@app.post("/comments/{comment_id}/delete")
def comment_delete(comment_id: int, request: Request,
                   user_obj: User = Depends(require_not_kunde),
                   db: Session = Depends(get_db)):
    comment = db.get(Comment, comment_id)
    if comment is None:
        raise HTTPException(status_code=404, detail="Kommentar nicht gefunden")
    report_id = comment.report_id
    me = user_obj
    # Löschen darf nur der Autor selbst oder ein Administrator.
    if comment.user_id != me.id and me.role != ROLE_ADMIN:
        flash(request, "Du darfst nur eigene Kommentare löschen.", "error")
        return RedirectResponse(f"/reports/{report_id}", status_code=303)
    db.delete(comment)
    db.commit()
    flash(request, "Kommentar wurde gelöscht.", "success")
    return RedirectResponse(f"/reports/{report_id}", status_code=303)


@app.post("/reports/{report_id}/close")
def report_close(report_id: int, request: Request,
                 note: str = Form(""), user_obj: User = Depends(require_not_kunde),
                 db: Session = Depends(get_db)):
    user = user_obj.username
    report = db.get(ErrorReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Fehlerbericht nicht gefunden")
    report.status = STATUS_CLOSED
    report.closed_at = _utcnow()
    report.closed_by = user
    if note.strip():
        report.note = note.strip()
    db.commit()
    return RedirectResponse(f"/reports/{report_id}", status_code=303)


@app.post("/reports/{report_id}/reopen")
def report_reopen(report_id: int, request: Request,
                  user_obj: User = Depends(require_not_kunde), db: Session = Depends(get_db)):
    report = db.get(ErrorReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Fehlerbericht nicht gefunden")
    report.status = STATUS_OPEN
    report.closed_at = None
    report.closed_by = None
    db.commit()
    return RedirectResponse(f"/reports/{report_id}", status_code=303)


@app.get("/reports/{report_id}/logfile")
def report_logfile(report_id: int, request: Request,
                   user_obj: User = Depends(require_user_obj), db: Session = Depends(get_db)):
    report = db.get(ErrorReport, report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Fehlerbericht nicht gefunden")
    _assert_report_visible(db, user_obj, report)
    if not report.log_path or not os.path.isfile(report.log_path):
        raise HTTPException(status_code=404, detail="Keine Logdatei vorhanden")
    filename = report.log_filename or os.path.basename(report.log_path)
    return FileResponse(report.log_path, media_type="application/octet-stream", filename=filename)


# ----------------------------------------------------------------------------
# Kopier-Warnungen
# ----------------------------------------------------------------------------
@app.get("/warnings", response_class=HTMLResponse)
def warnings_page(request: Request, user_obj: User = Depends(require_not_kunde),
                  db: Session = Depends(get_db)):
    user = user_obj.username
    warn_ids = _machines_with_copy_warning(db)
    items = []
    for mid in warn_ids:
        machine = db.get(Machine, mid)
        fps = db.execute(
            select(HardwareFingerprint)
            .where(HardwareFingerprint.machine_id == mid)
            .where(HardwareFingerprint.hardware_id != "")
            .order_by(HardwareFingerprint.last_seen.desc())
        ).scalars().all()
        items.append({"machine": machine, "fingerprints": fps})
    return templates.TemplateResponse(request, "warnings.html", _ctx(
        request, user, items=items))


# ----------------------------------------------------------------------------
# Statistiken / Auswertungen
# ----------------------------------------------------------------------------
@app.get("/statistik", response_class=HTMLResponse)
def statistik_page(request: Request, user_obj: User = Depends(require_user_obj),
                   db: Session = Depends(get_db)):
    user = user_obj.username
    scope = _scoped_machine_ids(db, user_obj)

    mstmt = select(func.count(Machine.machine_id))
    open_stmt = select(func.count(ErrorReport.id)).where(ErrorReport.status == STATUS_OPEN)
    closed_stmt = select(func.count(ErrorReport.id)).where(ErrorReport.status == STATUS_CLOSED)
    total_stmt = select(func.count(ErrorReport.id))
    top_stmt = (
        select(ErrorReport.machine_id, func.count(ErrorReport.id).label("n"))
        .group_by(ErrorReport.machine_id)
        .order_by(func.count(ErrorReport.id).desc())
        .limit(10)
    )
    if scope is not None:
        mstmt = mstmt.where(Machine.machine_id.in_(scope))
        open_stmt = open_stmt.where(ErrorReport.machine_id.in_(scope))
        closed_stmt = closed_stmt.where(ErrorReport.machine_id.in_(scope))
        total_stmt = total_stmt.where(ErrorReport.machine_id.in_(scope))
        top_stmt = top_stmt.where(ErrorReport.machine_id.in_(scope))

    machine_count = db.scalar(mstmt) or 0
    open_count = db.scalar(open_stmt) or 0
    closed_count = db.scalar(closed_stmt) or 0
    total_count = db.scalar(total_stmt) or 0
    warn_count = 0 if scope is not None else len(_machines_with_copy_warning(db))

    # Top-Maschinen nach Fehleranzahl
    top_rows = db.execute(top_stmt).all()
    companies = {m.machine_id: m.company for m in db.execute(select(Machine)).scalars().all()}
    top_machines = [{"machine_id": r[0], "company": companies.get(r[0], ""), "n": r[1]}
                    for r in top_rows]

    return templates.TemplateResponse(request, "statistik.html", _ctx(
        request, user,
        machine_count=machine_count,
        open_count=open_count,
        closed_count=closed_count,
        total_count=total_count,
        warn_count=warn_count,
        top_machines=top_machines,
    ))


@app.get("/api/stats/errors-per-day")
def stats_errors_per_day(request: Request, user_obj: User = Depends(require_user_obj),
                         days: int = 30, db: Session = Depends(get_db)):
    days = max(1, min(days, 365))
    since = _utcnow() - timedelta(days=days - 1)
    scope = _scoped_machine_ids(db, user_obj)
    stmt = (
        select(func.date(ErrorReport.received_at).label("d"),
               func.count(ErrorReport.id).label("n"))
        .where(ErrorReport.received_at >= since)
        .group_by(func.date(ErrorReport.received_at))
        .order_by(func.date(ErrorReport.received_at))
    )
    if scope is not None:
        stmt = stmt.where(ErrorReport.machine_id.in_(scope))
    rows = db.execute(stmt).all()
    counts = {str(r[0]): r[1] for r in rows}

    labels: list[str] = []
    values: list[int] = []
    base = since.date()
    for i in range(days):
        d = (base + timedelta(days=i)).isoformat()
        labels.append(d)
        values.append(int(counts.get(d, 0)))
    return JSONResponse({"labels": labels, "values": values})


# ----------------------------------------------------------------------------
# Kundenverwaltung (nur Admin)
# ----------------------------------------------------------------------------
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@app.get("/customers", response_class=HTMLResponse)
def customers_list(request: Request, admin: User = Depends(require_admin),
                   q: str = "", db: Session = Depends(get_db)):
    # Techniker-Suche: Teilstring (case-insensitive) über Name, Firma-Kontakt
    # und E-Mail. Leeres q = alle Kunden.
    stmt = select(Customer).order_by(Customer.name)
    query = (q or "").strip()
    if query:
        like = f"%{query}%"
        stmt = stmt.where(
            Customer.name.ilike(like)
            | Customer.email.ilike(like)
            | Customer.contact.ilike(like))
    customers = db.execute(stmt).scalars().all()
    rows = []
    for c in customers:
        machine_count = db.scalar(
            select(func.count(Machine.machine_id))
            .where(Machine.customer_id == c.id)) or 0
        login_count = db.scalar(
            select(func.count(User.id)).where(User.customer_id == c.id)) or 0
        rows.append({"c": c, "machines": machine_count, "logins": login_count})
    # Alle Kunden (ungefiltert) für die Zuordnungs-Dropdowns.
    all_customers = db.execute(select(Customer).order_by(Customer.name)).scalars().all()
    # Alle Maschinen für die Zuordnungs-Dropdowns (inkl. aktuell zugeordneter Kunde).
    machines = db.execute(select(Machine).order_by(Machine.machine_id)).scalars().all()
    return templates.TemplateResponse(request, "customers.html", _ctx(
        request, admin.username, rows=rows, machines=machines,
        customers=all_customers, q=query, DIGEST_INTERVALS=DIGEST_INTERVALS))


@app.get("/customers/{customer_id}", response_class=HTMLResponse)
def customer_detail(customer_id: int, request: Request,
                    admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    """Kunden-Detailseite: zeigt alle Maschinen des Kunden mit Link zur Maschine."""
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    machines = db.execute(
        select(Machine)
        .where(Machine.customer_id == customer_id)
        .order_by(Machine.machine_id)
    ).scalars().all()
    rows = []
    for m in machines:
        open_n = db.scalar(
            select(func.count(ErrorReport.id))
            .where(ErrorReport.machine_id == m.machine_id)
            .where(ErrorReport.status == STATUS_OPEN)) or 0
        total_n = db.scalar(
            select(func.count(ErrorReport.id))
            .where(ErrorReport.machine_id == m.machine_id)) or 0
        rows.append({"m": m, "open": open_n, "total": total_n})
    logins = db.execute(
        select(User).where(User.customer_id == customer_id).order_by(User.username)
    ).scalars().all()
    return templates.TemplateResponse(request, "customer_detail.html", _ctx(
        request, admin.username, customer=customer, rows=rows, logins=logins))


def _validate_customer_form(request: Request, name: str, email: str,
                            digest_interval: str) -> str | None:
    """Prüft die gemeinsamen Pflichtfelder und liefert bei Fehlern eine Meldung."""
    if not name.strip():
        return "Bitte einen Namen / eine Firma angeben."
    if not _EMAIL_RE.match(email.strip()):
        return "Bitte eine gültige E-Mail-Adresse angeben."
    if digest_interval not in DIGEST_INTERVALS:
        return "Ungültiges Versand-Intervall."
    return None


@app.post("/customers/create")
def customers_create(request: Request,
                     name: str = Form(...),
                     email: str = Form(...),
                     contact: str = Form(""),
                     note: str = Form(""),
                     notify_on_error: str = Form(""),
                     digest_interval: str = Form(DIGEST_NONE),
                     admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    err = _validate_customer_form(request, name, email, digest_interval)
    if err:
        flash(request, err, "error")
        return RedirectResponse("/customers", status_code=303)
    db.add(Customer(
        name=name.strip(), email=email.strip(),
        contact=contact.strip(), note=note.strip(),
        notify_on_error=bool(notify_on_error), digest_interval=digest_interval,
    ))
    db.commit()
    flash(request, f"Kunde „{name.strip()}“ wurde angelegt.", "success")
    return RedirectResponse("/customers", status_code=303)


@app.post("/customers/{customer_id}/edit")
def customers_edit(customer_id: int, request: Request,
                   name: str = Form(...),
                   email: str = Form(...),
                   contact: str = Form(""),
                   note: str = Form(""),
                   notify_on_error: str = Form(""),
                   digest_interval: str = Form(DIGEST_NONE),
                   admin: User = Depends(require_admin),
                   db: Session = Depends(get_db)):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    err = _validate_customer_form(request, name, email, digest_interval)
    if err:
        flash(request, err, "error")
        return RedirectResponse("/customers", status_code=303)
    customer.name = name.strip()
    customer.email = email.strip()
    customer.contact = contact.strip()
    customer.note = note.strip()
    customer.notify_on_error = bool(notify_on_error)
    customer.digest_interval = digest_interval
    db.commit()
    flash(request, f"Kunde „{customer.name}“ wurde aktualisiert.", "success")
    return RedirectResponse("/customers", status_code=303)


@app.post("/customers/{customer_id}/delete")
def customers_delete(customer_id: int, request: Request,
                     admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    name = customer.name
    # Maschinen und Kunden-Logins werden per FK ON DELETE SET NULL entkoppelt;
    # zur Sicherheit setzen wir die Zuordnung hier explizit zurück.
    for m in db.execute(select(Machine).where(Machine.customer_id == customer_id)).scalars().all():
        m.customer_id = None
    for u in db.execute(select(User).where(User.customer_id == customer_id)).scalars().all():
        u.customer_id = None
    db.delete(customer)
    db.commit()
    flash(request, f"Kunde „{name}“ wurde gelöscht.", "success")
    return RedirectResponse("/customers", status_code=303)


@app.post("/customers/{customer_id}/delete-hard")
def customers_delete_hard(customer_id: int, request: Request,
                          admin: User = Depends(require_admin),
                          db: Session = Depends(get_db)):
    """Vollständige (harte) Kundenlöschung für das DSGVO-Löschkonzept (Art. 17).

    Löscht den Kunden inkl. seiner Maschinen, Fehlerberichte, Kommentare,
    Hardware-Fingerprints und der Logdateien auf der Platte. Kunden-Logins
    werden nur entkoppelt (nicht gelöscht). Dies ist eine bewusste Admin-Aktion,
    getrennt von der Standardlöschung (SET NULL).
    """
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    name = customer.name
    result = hard_delete_customer(db, customer)
    flash(request,
          f"Kunde „{name}“ wurde vollständig gelöscht "
          f"({result['machines_deleted']} Maschine(n), "
          f"{result['reports_deleted']} Bericht(e), "
          f"{result['logfiles_deleted']} Logdatei(en)).",
          "success")
    return RedirectResponse("/customers", status_code=303)


@app.get("/customers/{customer_id}/export")
def customers_export_json(customer_id: int,
                          admin: User = Depends(require_admin),
                          db: Session = Depends(get_db)):
    """Datenexport (Betroffenenauskunft/Portabilitaet, DSGVO Art. 15/20) als JSON."""
    data = export_data.export_customer(db, customer_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    body = export_data.to_json(data)
    filename = f"kunde-{customer_id}-export.json"
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/customers/{customer_id}/export.csv")
def customers_export_csv(customer_id: int,
                         admin: User = Depends(require_admin),
                         db: Session = Depends(get_db)):
    """Datenexport der Fehlerberichte eines Kunden als CSV."""
    data = export_data.export_customer(db, customer_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    body = export_data.reports_to_csv(data)
    filename = f"kunde-{customer_id}-berichte.csv"
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/machines/{machine_id}/export")
def machine_export_json(machine_id: str,
                        admin: User = Depends(require_admin),
                        db: Session = Depends(get_db)):
    """Datenexport aller zu einer Maschine gespeicherten Daten als JSON."""
    data = export_data.export_machine(db, machine_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Maschine nicht gefunden")
    body = export_data.to_json(data)
    filename = f"maschine-{machine_id}-export.json"
    return Response(
        content=body,
        media_type="application/json; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/customers/assign-machine")
def customers_assign_machine(request: Request,
                             machine_id: str = Form(...),
                             customer_id: str = Form(""),
                             admin: User = Depends(require_admin),
                             db: Session = Depends(get_db)):
    machine = db.get(Machine, machine_id)
    if machine is None:
        raise HTTPException(status_code=404, detail="Maschine nicht gefunden")
    cid = (customer_id or "").strip()
    if not cid:
        machine.customer_id = None
        db.commit()
        flash(request, f"Maschine „{machine_id}“ ist jetzt intern (kein Kunde).",
              "success")
        return RedirectResponse("/customers", status_code=303)
    customer = db.get(Customer, int(cid)) if cid.isdigit() else None
    if customer is None:
        flash(request, "Ungültiger Kunde für die Zuordnung.", "error")
        return RedirectResponse("/customers", status_code=303)
    machine.customer_id = customer.id
    db.commit()
    flash(request, f"Maschine „{machine_id}“ wurde „{customer.name}“ zugeordnet.",
          "success")
    return RedirectResponse("/customers", status_code=303)


@app.post("/customers/{customer_id}/test-mail")
def customers_test_mail(customer_id: int, request: Request,
                        admin: User = Depends(require_admin),
                        db: Session = Depends(get_db)):
    customer = db.get(Customer, customer_id)
    if customer is None:
        raise HTTPException(status_code=404, detail="Kunde nicht gefunden")
    result = mailer.send_customer_digest(db, customer, dry_run=False)
    if result.get("sent"):
        flash(request, f"Sammelbericht an „{customer.name}“ ({customer.email}) "
                       "wurde versendet.", "success")
    else:
        flash(request, "Versand nicht möglich: "
                       f"{result.get('error', 'unbekannter Fehler')}", "error")
    return RedirectResponse("/customers", status_code=303)


# ----------------------------------------------------------------------------
# Fehlercode-Katalog (nur Admin)
# ----------------------------------------------------------------------------
# Regex für Fehlercode-Token der Form "S-FFFF-N" (S/FFFF/N = Dezimalzahlen).
_ERROR_CODE_RE = re.compile(r"\b\d+-\d+-\d+\b")

# Seitengröße der Katalog-Liste (Pagination).
_ERROR_CODE_PAGE_SIZE = 50


@app.get("/error-codes", response_class=HTMLResponse)
def error_codes_list(request: Request, admin: User = Depends(require_admin),
                     db: Session = Depends(get_db),
                     q: str = "", severity: str = "", notify: str = "",
                     page: int = 1):
    """Admin-Liste des Fehlercode-Katalogs mit Suche, Filter und Pagination."""
    query = select(ErrorCode)

    search = (q or "").strip()
    if search:
        like = f"%{search}%"
        query = query.where(ErrorCode.code.ilike(like) | ErrorCode.text.ilike(like))

    sev = (severity or "").strip()
    if sev in ("1", "2", "3"):
        query = query.where(ErrorCode.severity == int(sev))

    notify_filter = (notify or "").strip()
    if notify_filter == "on":
        query = query.where(ErrorCode.notify.is_(True))
    elif notify_filter == "off":
        query = query.where(ErrorCode.notify.is_(False))

    total = db.scalar(
        select(func.count()).select_from(query.subquery())) or 0

    try:
        page = max(1, int(page))
    except (ValueError, TypeError):
        page = 1
    page_count = max(1, (total + _ERROR_CODE_PAGE_SIZE - 1) // _ERROR_CODE_PAGE_SIZE)
    if page > page_count:
        page = page_count
    offset = (page - 1) * _ERROR_CODE_PAGE_SIZE

    codes = db.execute(
        query.order_by(ErrorCode.code).offset(offset).limit(_ERROR_CODE_PAGE_SIZE)
    ).scalars().all()

    notify_count = db.scalar(
        select(func.count(ErrorCode.id)).where(ErrorCode.notify.is_(True))) or 0

    return templates.TemplateResponse(request, "error_codes.html", _ctx(
        request, admin.username, codes=codes, total=total, notify_count=notify_count,
        q=search, severity=sev, notify=notify_filter,
        page=page, page_count=page_count, page_size=_ERROR_CODE_PAGE_SIZE))


def _error_codes_redirect(request: Request) -> RedirectResponse:
    """Leitet nach einer Änderung zurück zur Liste und behält die Filter/Seite bei."""
    ref = request.headers.get("referer")
    if ref and "/error-codes" in ref:
        return RedirectResponse(ref, status_code=303)
    return RedirectResponse("/error-codes", status_code=303)


def _parse_code_segments(code: str) -> tuple[int | None, int | None, int | None]:
    """Zerlegt einen Code "S-FFFF-N" in (severity, facility, index). Fehlertolerant."""
    parts = code.split("-")
    if len(parts) == 3 and all(p.isdigit() for p in parts):
        return int(parts[0]), int(parts[1]), int(parts[2])
    return None, None, None


@app.post("/error-codes/create")
def error_codes_create(request: Request,
                       code: str = Form(...),
                       text: str = Form(""),
                       facility_name: str = Form(""),
                       notify: str = Form(""),
                       active: str = Form(""),
                       admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    code = (code or "").strip()
    if not code:
        flash(request, "Bitte einen Fehlercode angeben.", "error")
        return RedirectResponse("/error-codes", status_code=303)
    existing = db.scalar(select(ErrorCode).where(ErrorCode.code == code))
    if existing is not None:
        flash(request, f"Der Fehlercode „{code}“ existiert bereits.", "error")
        return RedirectResponse("/error-codes", status_code=303)
    sev, fac, idx = _parse_code_segments(code)
    db.add(ErrorCode(
        code=code, severity=sev, facility=fac, idx=idx,
        text=(text or "").strip(), facility_name=(facility_name or "").strip(),
        notify=bool(notify), active=bool(active),
    ))
    db.commit()
    flash(request, f"Fehlercode „{code}“ wurde angelegt.", "success")
    return RedirectResponse("/error-codes", status_code=303)


@app.post("/error-codes/{code_id}/edit")
def error_codes_edit(code_id: int, request: Request,
                     text: str = Form(""),
                     facility_name: str = Form(""),
                     notify: str = Form(""),
                     active: str = Form(""),
                     admin: User = Depends(require_admin),
                     db: Session = Depends(get_db)):
    ec = db.get(ErrorCode, code_id)
    if ec is None:
        raise HTTPException(status_code=404, detail="Fehlercode nicht gefunden")
    ec.text = (text or "").strip()
    ec.facility_name = (facility_name or "").strip()
    ec.notify = bool(notify)
    ec.active = bool(active)
    db.commit()
    flash(request, f"Fehlercode „{ec.code}“ wurde aktualisiert.", "success")
    return _error_codes_redirect(request)


@app.post("/error-codes/{code_id}/toggle-notify")
def error_codes_toggle_notify(code_id: int, request: Request,
                              admin: User = Depends(require_admin),
                              db: Session = Depends(get_db)):
    """Schaltet das notify-Flag eines Codes um (Inline-Umschalter in der Liste)."""
    ec = db.get(ErrorCode, code_id)
    if ec is None:
        raise HTTPException(status_code=404, detail="Fehlercode nicht gefunden")
    ec.notify = not ec.notify
    db.commit()
    state = "aktiviert" if ec.notify else "deaktiviert"
    flash(request, f"Benachrichtigung für „{ec.code}“ {state}.", "success")
    return _error_codes_redirect(request)


@app.post("/error-codes/{code_id}/delete")
def error_codes_delete(code_id: int, request: Request,
                       admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    ec = db.get(ErrorCode, code_id)
    if ec is None:
        raise HTTPException(status_code=404, detail="Fehlercode nicht gefunden")
    code = ec.code
    db.delete(ec)
    db.commit()
    flash(request, f"Fehlercode „{code}“ wurde gelöscht.", "success")
    return _error_codes_redirect(request)


# ----------------------------------------------------------------------------
# SMTP-Einstellungen (nur Admin)
# ----------------------------------------------------------------------------
@app.get("/settings/smtp", response_class=HTMLResponse)
def smtp_settings_page(request: Request, admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    row = db.get(SmtpSettings, 1)
    config = mailer.get_smtp_config(db)
    # Passwort wird NIE ins Formular zurückgegeben; wir zeigen nur an, ob eines
    # hinterlegt ist.
    has_password = bool(row and (row.password_enc or "").strip())
    return templates.TemplateResponse(request, "settings_smtp.html", _ctx(
        request, admin.username,
        row=row, config=config, has_password=has_password))


@app.post("/settings/smtp")
def smtp_settings_save(request: Request,
                       host: str = Form(""),
                       port: str = Form("587"),
                       username: str = Form(""),
                       password: str = Form(""),
                       from_email: str = Form(""),
                       from_name: str = Form("LogWatch Dashboard"),
                       security: str = Form("starttls"),
                       admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    if security not in ("starttls", "ssl", "none"):
        security = "starttls"
    try:
        port_int = int(port)
    except (ValueError, TypeError):
        port_int = 587
    row = db.get(SmtpSettings, 1)
    if row is None:
        row = SmtpSettings(id=1)
        db.add(row)
    row.host = host.strip()
    row.port = port_int
    row.username = username.strip()
    row.from_email = from_email.strip()
    row.from_name = from_name.strip() or "LogWatch Dashboard"
    row.security = security
    # Passwort nur überschreiben, wenn ein neues eingegeben wurde; Fernet-verschlüsselt.
    if password:
        row.password_enc = encrypt(password)
    db.commit()
    flash(request, "SMTP-Einstellungen wurden gespeichert.", "success")
    return RedirectResponse("/settings/smtp", status_code=303)


@app.post("/settings/smtp/test")
def smtp_settings_test(request: Request,
                       test_email: str = Form(...),
                       admin: User = Depends(require_admin),
                       db: Session = Depends(get_db)):
    to = (test_email or "").strip()
    if not _EMAIL_RE.match(to):
        flash(request, "Bitte eine gültige Empfänger-Adresse für den Test angeben.",
              "error")
        return RedirectResponse("/settings/smtp", status_code=303)
    ok, err = mailer.send_test_mail(db, to)
    if ok:
        flash(request, f"Test-Mail wurde an {to} versendet.", "success")
    else:
        flash(request, f"Test-Mail fehlgeschlagen: {err}", "error")
    return RedirectResponse("/settings/smtp", status_code=303)


# ----------------------------------------------------------------------------
# Upload-API (Token-geschützt, KEIN Login)
# ----------------------------------------------------------------------------
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]")


def _parse_timestamp(value: str | None) -> datetime:
    if not value:
        return _utcnow()
    try:
        s = value.replace("Z", "+00:00")
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return _utcnow()


@app.post("/api/v1/reports")
async def api_upload_report(
    request: Request,
    payload: str = Form(...),
    logfile: UploadFile | None = None,
    db: Session = Depends(get_db),
):
    # 1) Token prüfen
    token = request.headers.get("X-Upload-Token", "")
    if not _settings.upload_token or token != _settings.upload_token:
        raise HTTPException(status_code=401, detail="Ungültiges Upload-Token")

    # 2) Payload parsen
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise ValueError("payload ist kein JSON-Objekt")
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Ungültiges payload-JSON: {exc}")

    machine_id = str(data.get("machine_id") or "").strip()
    if not machine_id:
        raise HTTPException(status_code=400, detail="machine_id fehlt")

    company = str(data.get("company") or "").strip()
    hardware_id = str(data.get("hardware_id") or "").strip()
    teamviewer_id = str(data.get("teamviewer_id") or "").strip()
    hostname = str(data.get("hostname") or "").strip()
    timestamp = _parse_timestamp(data.get("timestamp"))
    error_lines = data.get("error_lines") or []
    if isinstance(error_lines, str):
        error_lines = [error_lines]
    error_lines_text = "\n".join(str(x) for x in error_lines)
    try:
        error_count = int(data.get("error_count") or len(error_lines))
    except (ValueError, TypeError):
        error_count = len(error_lines)
    log_filename = str(data.get("log_filename") or "").strip()

    # DSGVO – optionale Datenminimierung beim Import (Standard aus). Aktiviert
    # werden Fehlerzeilen bereinigt und der Hostname pseudonymisiert, bevor sie
    # gespeichert werden. Hardware-/TeamViewer-IDs bleiben unberührt, da sie für
    # die Kopier-Erkennung funktional benötigt werden.
    if _settings.anonymize_on_import:
        fields = anonymize.anonymize_report_fields(
            hostname=hostname, error_lines=error_lines_text,
            hardware_id=hardware_id, teamviewer_id=teamviewer_id,
            salt=_settings.secret_key,
            anonymize_lines=True, pseudonymize_hostname=True,
            pseudonymize_hardware=False,
        )
        hostname = fields["hostname"]
        error_lines_text = fields["error_lines"]

    now = _utcnow()

    # 3) Maschine upserten
    machine = db.get(Machine, machine_id)
    if machine is None:
        machine = Machine(machine_id=machine_id, company=company,
                          first_seen=now, last_seen=now)
        db.add(machine)
    else:
        machine.last_seen = now
        if company:
            machine.company = company
    # TeamViewer-ID an der Maschine nur setzen/aktualisieren, wenn mitgeliefert
    # (nie mit leer überschreiben).
    if teamviewer_id:
        machine.teamviewer_id = teamviewer_id[:64]

    # 4) Hardware-Fingerprint upserten (eindeutig je machine_id + hardware_id)
    if hardware_id:
        fp = db.scalar(
            select(HardwareFingerprint)
            .where(HardwareFingerprint.machine_id == machine_id)
            .where(HardwareFingerprint.hardware_id == hardware_id)
        )
        if fp is None:
            fp = HardwareFingerprint(
                machine_id=machine_id, hardware_id=hardware_id,
                teamviewer_id=teamviewer_id, hostname=hostname,
                first_seen=now, last_seen=now)
            db.add(fp)
        else:
            fp.last_seen = now
            if teamviewer_id:
                fp.teamviewer_id = teamviewer_id
            if hostname:
                fp.hostname = hostname

    # 5) Logdatei speichern (optional)
    saved_path = ""
    saved_name = log_filename
    if logfile is not None and logfile.filename:
        raw = await logfile.read()
        if raw:
            base = log_filename or logfile.filename or "logfile.log"
            base = _SAFE_NAME_RE.sub("_", os.path.basename(base))[:120] or "logfile.log"
            unique = f"{machine_id}_{now.strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:8]}_{base}"
            unique = _SAFE_NAME_RE.sub("_", unique)
            saved_path = os.path.join(_settings.upload_dir, unique)
            with open(saved_path, "wb") as fh:
                fh.write(raw)
            saved_name = base

    # 6) Fehlerbericht anlegen
    report = ErrorReport(
        machine_id=machine_id, hardware_id=hardware_id, teamviewer_id=teamviewer_id,
        hostname=hostname, timestamp=timestamp, received_at=now,
        error_count=error_count, error_lines=error_lines_text,
        log_filename=saved_name, log_path=saved_path, status=STATUS_OPEN,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    # 7) Sofortige Fehler-Benachrichtigung (best effort) — darf die API-Antwort
    # niemals beeinflussen; alle Fehler werden im Mailer selbst abgefangen.
    try:
        mailer.send_error_notification(db, report)
    except Exception:  # pragma: no cover - doppelte Absicherung
        logger.exception("Fehler-Benachrichtigung fehlgeschlagen")

    copy_warning = _machine_has_copy_warning(db, machine_id)
    return JSONResponse(
        {"status": "ok", "report_id": report.id, "copy_warning": copy_warning},
        status_code=201,
    )



def _to_int_or_none(value) -> int | None:
    """Wandelt einen Wert robust in int um (None/leer/ungültig → None)."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (ValueError, TypeError):
        try:
            return int(float(value))
        except (ValueError, TypeError):
            return None


def _to_float_or_none(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


@app.post("/api/v1/tool-runtimes")
async def api_upload_tool_runtimes(
    request: Request,
    db: Session = Depends(get_db),
):
    """Nimmt die Werkzeug-Laufzeiten einer Maschine entgegen (Token, KEIN Login).

    Authentifizierung identisch zu ``/api/v1/reports`` (Upload-Token im Header
    ``X-Upload-Token``). Body ist JSON mit ``machine_id`` (gleiches Schema wie der
    Report-Upload) und einer Liste ``tools``:

        {"machine_id": "M-1", "company": "Acme",
         "tools": [{"tool_no": 14, "type": 14, "act_runtime_s": 97822,
                    "max_runtime_s": 36000, "avg_time_per_unit_s": 0,
                    "diameter": 12.0}, ...]}

    Je Werkzeug wird per (machine_id, tool_no) ein UPSERT ausgeführt. Antwort ist
    eine kleine JSON-Zusammenfassung (Anzahl gespeichert, Liste der überschrittenen
    Werkzeug-Nummern). Bei Laufzeitüberschreitung UND aktivierter Maschinen-Option
    ``notify_tool_runtime`` wird (best effort) eine Sammel-E-Mail versendet.
    """
    # 1) Token prüfen (identisch zum Report-Upload)
    token = request.headers.get("X-Upload-Token", "")
    if not _settings.upload_token or token != _settings.upload_token:
        raise HTTPException(status_code=401, detail="Ungültiges Upload-Token")

    # 2) Payload parsen (JSON-Body)
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError("Body ist kein JSON-Objekt")
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Ungültiges JSON: {exc}")

    machine_id = str(data.get("machine_id") or "").strip()
    if not machine_id:
        raise HTTPException(status_code=400, detail="machine_id fehlt")

    company = str(data.get("company") or "").strip()
    teamviewer_id = str(data.get("teamviewer_id") or "").strip()
    tools = data.get("tools")
    if not isinstance(tools, list):
        raise HTTPException(status_code=400, detail="'tools' muss eine Liste sein")

    now = _utcnow()

    # 3) Maschine upserten (wie beim Report-Upload)
    machine = db.get(Machine, machine_id)
    if machine is None:
        machine = Machine(machine_id=machine_id, company=company,
                          first_seen=now, last_seen=now)
        db.add(machine)
        db.flush()
    else:
        machine.last_seen = now
        if company:
            machine.company = company
    # TeamViewer-ID nur setzen/aktualisieren, wenn mitgeliefert (nie leeren).
    if teamviewer_id:
        machine.teamviewer_id = teamviewer_id[:64]

    # 4) Werkzeuge UPSERTen
    stored = 0
    overrun_tool_nos: list[int] = []
    overrun_rows: list[ToolRuntime] = []
    for raw in tools:
        if not isinstance(raw, dict):
            continue
        tool_no = _to_int_or_none(raw.get("tool_no"))
        if tool_no is None:
            continue
        tool_type = _to_int_or_none(raw.get("type", raw.get("tool_type")))
        act = _to_int_or_none(raw.get("act_runtime_s")) or 0
        mx = _to_int_or_none(raw.get("max_runtime_s")) or 0
        avg = _to_int_or_none(raw.get("avg_time_per_unit_s"))
        diameter = _to_float_or_none(raw.get("diameter"))

        row = db.scalar(
            select(ToolRuntime)
            .where(ToolRuntime.machine_id == machine_id)
            .where(ToolRuntime.tool_no == tool_no)
        )
        if row is None:
            row = ToolRuntime(machine_id=machine_id, tool_no=tool_no)
            db.add(row)
        row.tool_type = tool_type
        row.act_runtime_s = act
        row.max_runtime_s = mx
        row.avg_time_per_unit_s = avg
        row.diameter = diameter
        row.updated_at = now
        stored += 1

        if mx and act > mx:
            overrun_tool_nos.append(tool_no)
            overrun_rows.append(row)

    db.commit()

    # 5) Optionale Benachrichtigung bei Überschreitung (best effort, darf die
    # API-Antwort NIE beeinflussen).
    if overrun_rows:
        try:
            mailer.send_tool_runtime_overrun_notification(db, machine, overrun_rows)
        except Exception:  # pragma: no cover - doppelte Absicherung
            logger.exception("Laufzeit-Benachrichtigung fehlgeschlagen")

    return JSONResponse(
        {"status": "ok", "stored": stored,
         "overruns": sorted(overrun_tool_nos)},
        status_code=201,
    )


@app.post("/api/v1/spindle-runtimes")
async def api_upload_spindle_runtimes(
    request: Request,
    db: Session = Depends(get_db),
):
    """Nimmt die Spindel-Laufzeiten einer Maschine entgegen (Token, KEIN Login).

    Authentifizierung identisch zu ``/api/v1/tool-runtimes`` (Upload-Token im
    Header ``X-Upload-Token``). Body ist JSON mit ``machine_id`` und einer Liste
    ``spindles``:

        {"machine_id": "M-1", "company": "Acme",
         "spindles": [{"spindle_no": 1, "total_runtime_s": 3010660,
                       "speeds": [{"label": "6000", "runtime_s": 1954419},
                                  {"label": "Unknown", "runtime_s": 909}]}, ...]}

    Je Spindel wird per (machine_id, spindle_no) ein UPSERT auf die Gesamtlaufzeit
    ausgeführt. Die Drehzahl-Aufschlüsselung wird je Spindel vollständig ersetzt
    (die Datei wird jeweils komplett hochgeladen). Die Spindel kennt KEIN Limit –
    daher keine Überschreitungslogik und keine E-Mail.
    """
    # 1) Token prüfen (identisch zum Report-/Werkzeug-Upload)
    token = request.headers.get("X-Upload-Token", "")
    if not _settings.upload_token or token != _settings.upload_token:
        raise HTTPException(status_code=401, detail="Ungültiges Upload-Token")

    # 2) Payload parsen (JSON-Body)
    try:
        data = await request.json()
        if not isinstance(data, dict):
            raise ValueError("Body ist kein JSON-Objekt")
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=f"Ungültiges JSON: {exc}")

    machine_id = str(data.get("machine_id") or "").strip()
    if not machine_id:
        raise HTTPException(status_code=400, detail="machine_id fehlt")

    company = str(data.get("company") or "").strip()
    teamviewer_id = str(data.get("teamviewer_id") or "").strip()
    spindles = data.get("spindles")
    if not isinstance(spindles, list):
        raise HTTPException(status_code=400, detail="'spindles' muss eine Liste sein")

    now = _utcnow()

    # 3) Maschine upserten (wie beim Werkzeug-Upload)
    machine = db.get(Machine, machine_id)
    if machine is None:
        machine = Machine(machine_id=machine_id, company=company,
                          first_seen=now, last_seen=now)
        db.add(machine)
        db.flush()
    else:
        machine.last_seen = now
        if company:
            machine.company = company
    # TeamViewer-ID nur setzen/aktualisieren, wenn mitgeliefert (nie leeren).
    if teamviewer_id:
        machine.teamviewer_id = teamviewer_id[:64]

    # 4) Spindeln UPSERTen + Drehzahl-Zeilen vollständig ersetzen
    spindles_stored = 0
    speeds_stored = 0
    for raw in spindles:
        if not isinstance(raw, dict):
            continue
        spindle_no = _to_int_or_none(raw.get("spindle_no"))
        if spindle_no is None:
            continue
        total = _to_int_or_none(raw.get("total_runtime_s")) or 0

        row = db.scalar(
            select(SpindleRuntime)
            .where(SpindleRuntime.machine_id == machine_id)
            .where(SpindleRuntime.spindle_no == spindle_no)
        )
        if row is None:
            row = SpindleRuntime(machine_id=machine_id, spindle_no=spindle_no)
            db.add(row)
        row.total_runtime_s = total
        row.updated_at = now
        spindles_stored += 1

        # Drehzahl-Aufschlüsselung dieser Spindel komplett ersetzen.
        db.query(SpindleSpeedRuntime).filter(
            SpindleSpeedRuntime.machine_id == machine_id,
            SpindleSpeedRuntime.spindle_no == spindle_no,
        ).delete(synchronize_session=False)

        speeds = raw.get("speeds")
        if isinstance(speeds, list):
            seen_labels: set[str] = set()
            for sp in speeds:
                if not isinstance(sp, dict):
                    continue
                label = str(sp.get("label") or "").strip()
                if not label or label in seen_labels:
                    continue
                seen_labels.add(label)
                runtime_s = _to_int_or_none(sp.get("runtime_s")) or 0
                db.add(SpindleSpeedRuntime(
                    machine_id=machine_id, spindle_no=spindle_no,
                    speed_label=label, runtime_s=runtime_s, updated_at=now))
                speeds_stored += 1

    db.commit()

    return JSONResponse(
        {"status": "ok", "spindles_stored": spindles_stored,
         "speeds_stored": speeds_stored},
        status_code=201,
    )
