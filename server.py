"""MindSpace HTTP server, session auth, and JSON REST API (Python stdlib)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import smtplib
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from email.message import EmailMessage
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

import db
import moderation

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _load_dotenv_file() -> None:
    env_path = os.path.join(BASE_DIR, ".env")
    if not os.path.isfile(env_path):
        return
    try:
        with open(env_path, encoding="utf-8") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, val = line.split("=", 1)
                key = key.strip()
                val = val.strip().strip('"').strip("'")
                if key:
                    os.environ.setdefault(key, val)
    except OSError:
        pass


_load_dotenv_file()
_ANON_LOCK_SECRET = os.environ.get("MINDSPACE_SECRET", "mindspace-local-anon-lock-key").encode("utf-8")

_SYNC_LOCK = threading.Lock()
_SYNC_SEQ = 0
_USER_SUBS: dict[int, list[queue.Queue]] = {}
_CAMPUS_SUBS: dict[int, list[queue.Queue]] = {}
_GLOBAL_SUBS: list[queue.Queue] = []


def _notify_realtime(
    user_ids: list[int] | None = None,
    campus_ids: list[int] | None = None,
    broadcast_all: bool = False,
    reason: str = "update",
) -> None:
    global _SYNC_SEQ
    with _SYNC_LOCK:
        _SYNC_SEQ += 1
        msg = json.dumps({"seq": _SYNC_SEQ, "reason": reason})
        targets: list[queue.Queue] = []
        if broadcast_all:
            targets.extend(_GLOBAL_SUBS)
            for qs in _USER_SUBS.values():
                targets.extend(qs)
        else:
            for uid in user_ids or []:
                targets.extend(_USER_SUBS.get(int(uid), []))
            for cid in campus_ids or []:
                targets.extend(_CAMPUS_SUBS.get(int(cid), []))
        seen: set[int] = set()
        for q in targets:
            if id(q) in seen:
                continue
            seen.add(id(q))
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass


def _subscribe_realtime(user_id: int, campus_id: int, is_global: bool = False) -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=32)
    with _SYNC_LOCK:
        _USER_SUBS.setdefault(int(user_id), []).append(q)
        _CAMPUS_SUBS.setdefault(int(campus_id), []).append(q)
        if is_global:
            _GLOBAL_SUBS.append(q)
    return q


def _unsubscribe_realtime(q: queue.Queue, user_id: int, campus_id: int) -> None:
    with _SYNC_LOCK:
        for d, k in ((_USER_SUBS, int(user_id)), (_CAMPUS_SUBS, int(campus_id))):
            lst = d.get(k)
            if lst and q in lst:
                lst.remove(q)
                if not lst:
                    d.pop(k, None)
        if q in _GLOBAL_SUBS:
            _GLOBAL_SUBS.remove(q)


def _anon_reaction_lock(user_id: int, thread_id: int) -> str:
    """One-way keyed hash so 1 account can toggle support once without storing user_id on anonymous tables."""
    return hmac.new(_ANON_LOCK_SECRET, f"{user_id}:{thread_id}".encode("utf-8"), hashlib.sha256).hexdigest()


def _claim_hash(claim_token: str) -> str:
    return hashlib.sha256(claim_token.encode("utf-8")).hexdigest()

def _load_campus_circles(conn: sqlite3.Connection, campus_id: int) -> list[dict[str, Any]]:
    rows = db.rows_to_dicts(
        conn.execute(
            "SELECT id, campus_id, name, description AS desc, tone, edited_by_admin FROM circles WHERE campus_id = ? AND deleted_by_admin = 0 ORDER BY id ASC",
            (campus_id,),
        ).fetchall()
    )
    return rows or [dict(c) for c in db.INTEREST_CIRCLES]


def _load_campus_counsellors(conn: sqlite3.Connection, campus_id: int) -> list[dict[str, Any]]:
    rows = db.rows_to_dicts(
        conn.execute(
            "SELECT * FROM campus_counsellors WHERE campus_id = ? AND deleted_by_admin = 0 ORDER BY id ASC",
            (campus_id,),
        ).fetchall()
    )
    out: list[dict[str, Any]] = []
    for r in rows:
        try:
            slots = json.loads(r.get("slots_json") or "[]")
            if not isinstance(slots, list):
                slots = []
        except json.JSONDecodeError:
            slots = []
        out.append(
            {
                "id": r["id"],
                "name": r["name"],
                "role": r["role_title"],
                "languages": r["languages"],
                "focus": r["focus"],
                "slots": slots,
                "is_placeholder": bool(r["is_placeholder"]),
                "edited_by_admin": bool(r.get("edited_by_admin")),
            }
        )
    return out


def _load_campus_helplines(conn: sqlite3.Connection, campus_id: int) -> list[dict[str, Any]]:
    rows = db.rows_to_dicts(
        conn.execute(
            "SELECT * FROM campus_helplines WHERE campus_id = ? AND deleted_by_admin = 0 ORDER BY id ASC",
            (campus_id,),
        ).fetchall()
    )
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "contact": r["contact"],
            "note": r["note"],
            "verified": bool(r["is_verified"]),
            "kind": r["kind"],
            "edited_by_admin": bool(r.get("edited_by_admin")),
        }
        for r in rows
    ]


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _sign_session(rand_part: str, user_id: int, is_preview: bool) -> str:
    payload = f"{rand_part}.{user_id}.{int(is_preview)}"
    sig = hmac.new(_ANON_LOCK_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    return f"{payload}.{sig}"


def _verify_signed_session(token: str) -> tuple[int, bool] | None:
    parts = token.split(".")
    if len(parts) != 4:
        return None
    rand_part, uid_str, prev_str, sig = parts
    try:
        uid = int(uid_str)
        is_preview = bool(int(prev_str))
    except ValueError:
        return None
    payload = f"{rand_part}.{uid}.{int(is_preview)}"
    expected = hmac.new(_ANON_LOCK_SECRET, payload.encode("utf-8"), hashlib.sha256).hexdigest()[:24]
    if not hmac.compare_digest(sig, expected):
        return None
    return uid, is_preview


def _sanitize_logo_url(raw: str) -> str:
    """Allow safe relative asset paths, https URLs, or small image data URIs."""
    val = str(raw or "").strip()
    if not val:
        return ""
    if len(val) > 280_000:
        return ""
    if val.startswith("/assets/") and ".." not in val:
        return val[:200]
    if re.match(r"^https://[^\s\"'<>]{4,240}$", val, re.IGNORECASE):
        return val[:260]
    if re.match(r"^data:image/(png|jpeg|jpg|webp|svg\+xml);base64,[A-Za-z0-9+/=]+$", val, re.IGNORECASE):
        return val
    return ""


def _email_matches_domain(email: str, domain: str) -> bool:
    """Return True if email belongs to domain or a subdomain of domain."""
    dom = str(domain or "").strip().lower().lstrip("@")
    em = db.normalize_email(email)
    if not dom or "@" not in em:
        return False
    em_dom = em.split("@", 1)[1]
    return em_dom == dom or em_dom.endswith(f".{dom}")


def _is_college_admin(user: dict[str, Any] | None) -> bool:
    return bool(user and user.get("role") == "college_admin")


def _is_platform_admin(user: dict[str, Any] | None) -> bool:
    return bool(user and user.get("role") == "platform_admin")


def _is_any_admin(user: dict[str, Any] | None) -> bool:
    return bool(user and user.get("role") in ("college_admin", "platform_admin"))


def _redact_deleted_item(item: dict[str, Any], text_fields: tuple[str, ...]) -> dict[str, Any]:
    """Hide removed offensive text while preserving admin tombstone metadata for all viewers."""
    if item.get("deleted_by_admin"):
        for field in text_fields:
            if field in item:
                item[field] = ""
    return item


class MindSpaceHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("directory", STATIC_DIR)
        super().__init__(*args, **kwargs)

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK, cookies: list[str] | None = None) -> None:
        raw = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for c in cookies or []:
            self.send_header("Set-Cookie", c)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json_body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
        except ValueError:
            return {}
        if length <= 0 or length > 1_000_000:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else {}
        except json.JSONDecodeError:
            return {}

    def _get_session_token(self) -> str | None:
        raw_cookie = self.headers.get("Cookie", "")
        if not raw_cookie:
            return None
        cookie = SimpleCookie()
        cookie.load(raw_cookie)
        morsel = cookie.get("mindspace_session")
        return morsel.value if morsel else None

    @staticmethod
    def _fetch_session_row(conn: sqlite3.Connection, token: str) -> sqlite3.Row | None:
        return conn.execute(
            """
            SELECT u.id, u.username, u.email, u.display_name, u.role, u.campus_id, u.interests, u.use_nickname,
                   u.private_reflections, u.mood_popup_enabled, u.gentle_notifications, u.low_bandwidth,
                   u.is_demo, u.demo_expires_at, u.verification_status, u.requested_role, u.email_verified,
                   u.approval_welcome_seen, u.full_name, u.phone, u.bio, u.avatar_url,
                   s.is_preview, s.demo_mode_active,
                   u.onboarding_done, u.consent_accepted, u.created_at,
                   COALESCE(c.name, 'Demo Campus Space') AS campus_name,
                   COALESCE(c.status, 'approved') AS campus_status,
                   COALESCE(c.domain, '') AS campus_domain,
                   COALESCE(c.logo_url, '') AS campus_logo_url
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            LEFT JOIN campuses c ON c.id = u.campus_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()

    def _get_current_user(self) -> dict[str, Any] | None:
        token = self._get_session_token()
        if not token:
            return None
        conn = db.get_connection()
        if db.purge_expired_demo_accounts(conn):
            conn.commit()
        row = self._fetch_session_row(conn, token)
        if not row and (os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")):
            recovered = _verify_signed_session(token)
            if recovered:
                rec_uid, rec_preview = recovered
                target_uid = 0
                if rec_preview:
                    target = conn.execute(
                        "SELECT id FROM users WHERE username = 'wellness_demo' AND role = 'wellness_team'"
                    ).fetchone()
                    target_uid = int(target["id"]) if target else 0
                elif rec_uid <= 2:
                    target = conn.execute("SELECT id, is_demo FROM users WHERE id = ?", (rec_uid,)).fetchone()
                    target_uid = int(target["id"]) if target and not target["is_demo"] else 0
                else:
                    # Scope recovered ephemeral demo accounts by deterministic hash of this session token
                    rec_uname = f"demo_rec_{_claim_hash(token)[:12]}"
                    target = conn.execute("SELECT id FROM users WHERE username = ?", (rec_uname,)).fetchone()
                    if target:
                        target_uid = int(target["id"])
                    else:
                        now = datetime.now()
                        now_str = now.strftime("%Y-%m-%d %H:%M")
                        exp_str = (now + timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
                        cur = conn.execute(
                            """
                            INSERT INTO users (
                                username, email, password_hash, display_name, role, campus_id, interests,
                                use_nickname, private_reflections, mood_popup_enabled, gentle_notifications,
                                low_bandwidth, is_demo, demo_expires_at, onboarding_done, consent_accepted, created_at
                            ) VALUES (?, '', ?, ?, 'student', 1, 'Coding and Technology,Reading,Fitness', 1, 1, 1, 1, 0, 1, ?, 1, 1, ?)
                            """,
                            (rec_uname, db.hash_password(secrets.token_hex(12)), f"GuestDemo_{rec_uname[-4:]}", exp_str, now_str),
                        )
                        target_uid = int(cur.lastrowid)
                if target_uid:
                    conn.execute(
                        "INSERT OR IGNORE INTO sessions (token, user_id, created_at, is_preview) VALUES (?, ?, ?, ?)",
                        (token, target_uid, datetime.now().strftime("%Y-%m-%d %H:%M"), int(rec_preview)),
                    )
                    conn.commit()
                    row = self._fetch_session_row(conn, token)
        conn.close()
        if not row:
            return None
        data = dict(row)
        data["role_label"] = db.ROLES.get(data.get("role", "student"), "Student")
        if data.get("is_demo") and data.get("demo_expires_at"):
            try:
                exp = datetime.strptime(data["demo_expires_at"], "%Y-%m-%d %H:%M:%S")
                secs = max(0, int((exp - datetime.now()).total_seconds()))
                data["demo_hours_left"] = max(1, (secs + 3599) // 3600)
            except ValueError:
                data["demo_hours_left"] = 24
        return data

    def _require_user(self) -> dict[str, Any] | None:
        user = self._get_current_user()
        if not user:
            self._send_json({"error": "Please sign in or choose the quick demo account first."}, status=HTTPStatus.UNAUTHORIZED)
            return None
        return user

    def _detect_device_label(self) -> str:
        ua = (self.headers.get("User-Agent") or "").lower()
        browser = "Chrome" if "chrome" in ua and "edg" not in ua else "Edge" if "edg" in ua else "Safari" if "safari" in ua and "chrome" not in ua else "Firefox" if "firefox" in ua else "API Client" if "python" in ua or "urllib" in ua else "Web Browser"
        os_name = "macOS" if "mac os" in ua or "macintosh" in ua else "Windows" if "windows" in ua else "Linux" if "linux" in ua else "iOS" if "iphone" in ua or "ipad" in ua else "Android" if "android" in ua else ""
        return f"{browser} ({os_name})" if os_name else browser

    def _create_session_cookie(self, user_id: int, is_preview: bool = False, max_age: int = 2592000) -> str:
        token = _sign_session(secrets.token_urlsafe(24), user_id, is_preview)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        device_label = self._detect_device_label()
        conn = db.get_connection()
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, is_preview, device_label, last_active_at) VALUES (?, ?, ?, ?, ?, ?)",
            (token, user_id, now_str, int(is_preview), device_label, now_str),
        )
        conn.commit()
        conn.close()
        if max_age and int(max_age) > 0:
            age = max(3600, int(max_age))
            return f"mindspace_session={token}; Path=/; Max-Age={age}; HttpOnly; SameSite=Lax"
        return f"mindspace_session={token}; Path=/; HttpOnly; SameSite=Lax"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return

        if path == "/api/bootstrap":
            self._handle_bootstrap()
            return
        if path == "/api/events":
            self._handle_sse_events()
            return
        if path == "/api/sync-state":
            self._handle_sync_state()
            return
        if path == "/api/institutions/search":
            self._handle_institutions_search(parsed.query)
            return
        if path == "/assets/pw_logo.jpg":
            logo_file = os.path.join(BASE_DIR, "pw_logo.jpg")
            if os.path.exists(logo_file):
                with open(logo_file, "rb") as f:
                    data = f.read()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

        if path.startswith("/api/"):
            self._send_json({"error": "Endpoint not found."}, status=HTTPStatus.NOT_FOUND)
            return

        # Support clean History API SPA paths on direct navigation and refresh
        spa_paths = {
            "/",
            "/landing",
            "/login",
            "/register",
            "/onboard-college",
            "/home",
            "/campus",
            "/anonymous",
            "/reflect",
            "/circles",
            "/buddies",
            "/support",
            "/insights",
            "/settings",
            "/feedback",
            "/announcements",
            "/verify-email",
            "/college-admin",
            "/platform-admin",
        }
        if path in spa_paths or "." not in os.path.basename(path):
            self.path = "/index.html"
        super().do_GET()

    def end_headers(self) -> None:
        req_path = urlparse(self.path).path
        if req_path.endswith((".js", ".css", ".html")) or req_path == "/":
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        super().end_headers()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        body = self._read_json_body()

        public_routes = {
            "/api/auth/register": self._handle_register,
            "/api/auth/register/verify": self._handle_register_verify_otp,
            "/api/auth/register/resend": self._handle_register_resend_otp,
            "/api/auth/login": self._handle_login,
            "/api/auth/demo": self._handle_demo_login,
            "/api/auth/preview": self._handle_preview_login,
            "/api/auth/logout": self._handle_logout,
            "/api/auth/forgot/request": self._handle_forgot_request,
            "/api/auth/forgot/verify": self._handle_forgot_verify,
            "/api/auth/forgot/reset": self._handle_forgot_reset,
            "/api/institutions/register-request": self._handle_institution_register_request,
        }
        if path in public_routes:
            public_routes[path](body)
            return

        user = self._require_user()
        if not user:
            return
        if user.get("is_preview") or (user.get("is_demo") and user.get("role") == "wellness_team"):
            self._send_json(
                {"error": "This preview is read-only. Sign in to use this feature."},
                status=HTTPStatus.FORBIDDEN,
            )
            return
        demo_exempt_routes = {
            "/api/demo-explore/enter",
            "/api/demo-explore/exit",
            "/api/approval-welcome/ack",
            "/api/reflections",
            "/api/reflections/reply",
            "/api/reflections/delete",
            "/api/checkin",
            "/api/checkin/delete",
            "/api/settings",
            "/api/settings/preferences",
            "/api/settings/change-password",
            "/api/settings/logout-others",
            "/api/account/export",
            "/api/account/delete",
        }
        if user.get("demo_mode_active") and path not in demo_exempt_routes:
            self._send_json(
                {
                    "error": "Demo College Explorer is read-only to keep real campus data isolated. Exit Demo Mode to interact with your own campus.",
                    "code": "demo_explorer_readonly",
                },
                status=HTTPStatus.FORBIDDEN,
            )
            return

        auth_routes = {
            "/api/demo-explore/enter": self._handle_demo_explore_enter,
            "/api/demo-explore/exit": self._handle_demo_explore_exit,
            "/api/approval-welcome/ack": self._handle_approval_welcome_ack,
            "/api/onboarding": self._handle_onboarding,
            "/api/settings": self._handle_update_settings,
            "/api/checkin": self._handle_checkin,
            "/api/checkin/delete": self._handle_delete_checkin,
            "/api/campus-posts": self._handle_create_campus_post,
            "/api/campus-posts/edit": self._handle_edit_campus_post,
            "/api/campus-posts/delete": self._handle_delete_campus_post,
            "/api/campus-posts/react": self._handle_react_campus_post,
            "/api/campus-posts/reply": self._handle_reply_campus_post,
            "/api/campus-posts/reply/edit": self._handle_edit_campus_reply,
            "/api/campus-posts/reply/delete": self._handle_delete_campus_reply,
            "/api/campus-posts/report": self._handle_report_campus_post,
            "/api/block-author": self._handle_block_author,
            "/api/unblock-author": self._handle_unblock_author,
            "/api/anonymous": self._handle_create_anonymous,
            "/api/anonymous/edit": self._handle_edit_anonymous,
            "/api/anonymous/delete": self._handle_delete_anonymous,
            "/api/anonymous/reply": self._handle_reply_anonymous,
            "/api/anonymous/reply/edit": self._handle_edit_anon_reply,
            "/api/anonymous/reply/delete": self._handle_delete_anon_reply,
            "/api/anonymous/support": self._handle_support_anonymous,
            "/api/anonymous/report": self._handle_report_anonymous,
            "/api/reflections": self._handle_create_reflection,
            "/api/reflections/reply": self._handle_reply_reflection,
            "/api/reflections/delete": self._handle_delete_reflection,
            "/api/circles/toggle": self._handle_circle_toggle,
            "/api/circles/posts": self._handle_create_circle_post,
            "/api/circles/edit": self._handle_edit_circle_post,
            "/api/circles/delete": self._handle_delete_circle_post,
            "/api/circles/react": self._handle_react_circle_post,
            "/api/circles/reply": self._handle_reply_circle_post,
            "/api/circles/reply/edit": self._handle_edit_circle_reply,
            "/api/circles/reply/delete": self._handle_delete_circle_reply,
            "/api/circles/report": self._handle_report_circle_post,
            "/api/buddies/create": self._handle_create_buddy,
            "/api/buddies/request": self._handle_send_buddy_request,
            "/api/buddies/withdraw": self._handle_withdraw_buddy_request,
            "/api/buddies/respond": self._handle_respond_buddy_request,
            "/api/challenges/toggle": self._handle_challenge_toggle,
            "/api/challenges/create": self._handle_create_challenge,
            "/api/events/rsvp": self._handle_event_rsvp,
            "/api/study-room/join": self._handle_study_room_join,
            "/api/study-room/leave": self._handle_study_room_leave,
            "/api/counsellors/book": self._handle_counsellor_book,
            "/api/privacy/clear": self._handle_privacy_clear,
            "/api/account/delete": self._handle_delete_account,
            "/api/account/export": self._handle_export_personal_data,
            "/api/settings/preferences": self._handle_update_preferences,
            "/api/settings/change-password": self._handle_change_password,
            "/api/settings/logout-others": self._handle_logout_other_devices,
            "/api/account/email/request": self._handle_email_change_request,
            "/api/account/email/verify": self._handle_email_change_verify,
            "/api/feedback": self._handle_submit_feedback,
            "/api/feedback/respond": self._handle_admin_feedback_update,
            "/api/college-admin/announcement": self._handle_ca_create_announcement,
            "/api/college-admin/announcement/update": self._handle_ca_update_announcement,
            "/api/college-admin/announcement/delete": self._handle_ca_delete_announcement,
            "/api/announcements/read": self._handle_mark_announcement_read,
            "/api/college-admin/event": self._handle_ca_create_event,
            "/api/college-admin/event/delete": self._handle_ca_delete_event,
            "/api/college-admin/profile": self._handle_ca_update_profile,
            "/api/college-admin/moderate": self._handle_ca_moderate_report,
            "/api/college-admin/member-status": self._handle_ca_update_member,
            "/api/admin/content/edit": self._handle_admin_content_edit,
            "/api/admin/content/delete": self._handle_admin_content_delete,
            "/api/admin/circles/edit": lambda u, b: self._handle_admin_content_edit(u, {**b, "content_type": "circle_meta"}),
            "/api/admin/circles/delete": lambda u, b: self._handle_admin_content_delete(u, {**b, "content_type": "circle_meta"}),
            "/api/admin/counsellors/edit": lambda u, b: self._handle_admin_content_edit(u, {**b, "content_type": "counsellor"}),
            "/api/admin/counsellors/delete": lambda u, b: self._handle_admin_content_delete(u, {**b, "content_type": "counsellor"}),
            "/api/admin/helplines/edit": lambda u, b: self._handle_admin_content_edit(u, {**b, "content_type": "helpline"}),
            "/api/admin/helplines/delete": lambda u, b: self._handle_admin_content_delete(u, {**b, "content_type": "helpline"}),
            "/api/auth/verify-email": self._handle_verify_registration_email,
            "/api/auth/resend-verify-email": self._handle_resend_verification_email,
            "/api/platform-admin/college-decision": self._handle_pa_college_decision,
            "/api/platform-admin/moderate": self._handle_pa_moderate_report,
            "/api/platform-admin/settings": self._handle_pa_update_settings,
            "/api/platform-admin/ai-config": self._handle_pa_ai_config,
            "/api/platform-admin/ai-test": self._handle_pa_ai_test,
        }
        handler = auth_routes.get(path)
        if handler is None:
            self._send_json({"error": "Endpoint not found."}, status=HTTPStatus.NOT_FOUND)
            return
        handler(user, body)

    # ---------------- AUTH ----------------
    def _handle_register(self, body: dict[str, Any]) -> None:
        raw_email = body.get("email") or ""
        email = db.normalize_email(raw_email)
        raw_username = (body.get("username") or "").strip().lower()[:30]
        password = (body.get("password") or "").strip()
        confirm_password = body.get("confirm_password")
        full_name = (body.get("full_name") or "").strip()[:60]
        display_name = (body.get("display_name") or full_name or "").strip()[:32]
        req_role = (body.get("role") or body.get("requested_role") or "student").strip()
        # Self-signup only grants student access directly; coordinator role enters an explicit approval request.
        role = "student"
        requested_role = req_role if req_role in ("club_lead", "wellness_team") else ""
        campus_id = _safe_int(body.get("campus_id"), 1) or 1
        new_campus_name = (body.get("new_campus_name") or "").strip()[:90]
        new_campus_city = (body.get("new_campus_city") or "India").strip()[:40]

        if not email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            self._send_json(
                {"error": "Please enter a valid email address (used privately to save your account and sign in)."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        if len(password) < 4:
            self._send_json({"error": "Password should be at least 4 characters."}, status=HTTPStatus.BAD_REQUEST)
            return
        if confirm_password is not None and str(confirm_password).strip() != password:
            self._send_json({"error": "Password and confirm password do not match."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn = db.get_connection()
        existing_email = conn.execute(
            "SELECT id FROM users WHERE email != '' AND LOWER(TRIM(email)) = ?", (email,)
        ).fetchone()
        if existing_email:
            conn.close()
            self._send_json(
                {"error": "An account with this email already exists. Try signing in instead."},
                status=HTTPStatus.CONFLICT,
            )
            return

        # Support either explicit valid username or auto-derived unique handle from email/display name
        username = raw_username
        if username:
            if not re.match(r"^[a-z0-9_.-]{3,30}$", username):
                conn.close()
                self._send_json(
                    {"error": "Username must be 3–30 characters using letters, numbers, underscores, dots, or hyphens (no spaces)."},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
            existing_user = conn.execute("SELECT id FROM users WHERE LOWER(TRIM(username)) = ?", (username,)).fetchone()
            if existing_user:
                conn.close()
                self._send_json(
                    {"error": "That username is already taken. Please pick another or leave username blank to auto-generate."},
                    status=HTTPStatus.CONFLICT,
                )
                return
        else:
            local_part = re.sub(r"[^a-z0-9_.-]+", "", email.split("@", 1)[0])[:18] or "student"
            candidate = local_part if len(local_part) >= 3 else f"{local_part}_stu"
            while conn.execute("SELECT id FROM users WHERE LOWER(TRIM(username)) = ?", (candidate,)).fetchone():
                candidate = f"{local_part[:14]}_{secrets.token_hex(2)}"
            username = candidate

        if not display_name:
            display_name = f"QuietLeaf_{secrets.randbelow(90) + 10}"
        else:
            name_safety = moderation.check_text_safety(display_name)
            if not name_safety["allowed"]:
                conn.close()
                self._send_safety_block(name_safety)
                return

        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M")
        now_sec_str = now.strftime("%Y-%m-%d %H:%M:%S")
        if new_campus_name:
            campus_safety = moderation.check_text_safety(new_campus_name)
            if not campus_safety["allowed"]:
                conn.close()
                self._send_safety_block(campus_safety)
                return
            row_c = conn.execute("SELECT id, status, domain FROM campuses WHERE LOWER(TRIM(name)) = LOWER(?)", (new_campus_name,)).fetchone()
            if row_c and row_c["status"] in ("rejected", "suspended"):
                conn.close()
                self._send_json(
                    {"error": "Selected campus space is currently unavailable."},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return
        else:
            row_c = conn.execute("SELECT id, status, domain FROM campuses WHERE id = ?", (campus_id,)).fetchone()
            if not row_c or row_c["status"] in ("rejected", "suspended"):
                conn.close()
                self._send_json(
                    {"error": "Selected campus space is currently unavailable. Please choose a registered institution."},
                    status=HTTPStatus.BAD_REQUEST,
                )
                return

        # Rate limit OTP generation per email (max 5 requests per 15 minutes)
        cutoff_str = (now - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        recent_cnt = conn.execute(
            "SELECT COUNT(*) AS cnt FROM pending_registrations WHERE LOWER(TRIM(email)) = ? AND created_at >= ?",
            (email, cutoff_str),
        ).fetchone()["cnt"]
        if int(recent_cnt) >= 5:
            conn.close()
            self._send_json(
                {"error": "Too many verification requests for this email. Please wait 15 minutes and try again."},
                status=HTTPStatus.TOO_MANY_REQUESTS,
            )
            return

        # Store pending registration WITHOUT creating an active user account or issuing a session cookie
        conn.execute("UPDATE pending_registrations SET used = 1 WHERE LOWER(TRIM(email)) = ? AND used = 0", (email,))
        otp = f"{secrets.randbelow(900000) + 100000}"
        pending_token = secrets.token_urlsafe(24)
        exp_str = (now + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            INSERT INTO pending_registrations (
                token, email, username, password_hash, display_name, requested_role,
                campus_id, new_campus_name, new_campus_city, otp_hash, attempts,
                resend_count, last_sent_at, expires_at, used, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, ?, ?, 0, ?)
            """,
            (
                pending_token,
                email,
                username,
                db.hash_password(password),
                display_name,
                requested_role,
                campus_id,
                new_campus_name,
                new_campus_city or "India",
                _claim_hash(otp),
                now_sec_str,
                exp_str,
                now_sec_str,
            ),
        )
        conn.commit()
        conn.close()

        delivery = self._send_otp_email_if_configured(email, username, otp, purpose="verify your MindSpace account")
        if delivery["delivery"] in ("not_configured", "failed"):
            conn_err = db.get_connection()
            conn_err.execute("UPDATE pending_registrations SET used = 1 WHERE token = ?", (pending_token,))
            conn_err.commit()
            conn_err.close()
            self._send_json(
                {"error": delivery.get("error") or "Unable to send verification email right now.", "code": "email_delivery_unavailable"},
                status=HTTPStatus.SERVICE_UNAVAILABLE,
            )
            return
        resp_payload: dict[str, Any] = {
            "ok": True,
            "authenticated": False,
            "account_created": False,
            "needs_email_verification": True,
            "verification_token": pending_token,
            "email": email,
            "masked_email": self._mask_email(email),
            "delivery": delivery["delivery"],
            "cooldown_seconds": 45,
            "expires_in_seconds": 600,
        }
        self._send_json(resp_payload)

    def _handle_register_verify_otp(self, body: dict[str, Any]) -> None:
        token = (body.get("verification_token") or "").strip()
        otp = (body.get("otp") or "").strip()
        if not token or not re.match(r"^\d{6}$", otp):
            self._send_json({"error": "Enter the 6-digit verification code sent to your email."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn = db.get_connection()
        pending = conn.execute(
            "SELECT * FROM pending_registrations WHERE token = ? AND used = 0",
            (token,),
        ).fetchone()
        if not pending:
            conn.close()
            self._send_json(
                {"error": "This verification session is invalid or has already been used. Please register again."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        now = datetime.now()
        now_sec_str = now.strftime("%Y-%m-%d %H:%M:%S")
        now_str = now.strftime("%Y-%m-%d %H:%M")
        if pending["expires_at"] < now_sec_str:
            conn.execute("UPDATE pending_registrations SET used = 1 WHERE id = ?", (pending["id"],))
            conn.commit()
            conn.close()
            self._send_json(
                {"error": "Your 6-digit verification code has expired. Please request a new code or register again.", "code": "otp_expired"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        if int(pending["attempts"]) >= 5:
            conn.close()
            self._send_json(
                {"error": "Too many incorrect OTP attempts. Please request a new verification code.", "code": "otp_rate_limited"},
                status=HTTPStatus.TOO_MANY_REQUESTS,
            )
            return

        if not secrets.compare_digest(pending["otp_hash"], _claim_hash(otp)):
            new_attempts = int(pending["attempts"]) + 1
            conn.execute("UPDATE pending_registrations SET attempts = ? WHERE id = ?", (new_attempts, pending["id"]))
            conn.commit()
            conn.close()
            remaining = max(0, 5 - new_attempts)
            self._send_json(
                {"error": f"Incorrect verification code. {remaining} attempt(s) remaining.", "code": "otp_invalid"},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        email = pending["email"]
        username = pending["username"]
        if conn.execute("SELECT id FROM users WHERE LOWER(TRIM(email)) = ?", (email,)).fetchone():
            conn.execute("UPDATE pending_registrations SET used = 1 WHERE id = ?", (pending["id"],))
            conn.commit()
            conn.close()
            self._send_json({"error": "An account with this email already exists. Please sign in."}, status=HTTPStatus.CONFLICT)
            return
        while conn.execute("SELECT id FROM users WHERE LOWER(TRIM(username)) = ?", (username,)).fetchone():
            username = f"{username[:14]}_{secrets.token_hex(2)}"

        campus_id = int(pending["campus_id"] or 1)
        new_campus_name = pending["new_campus_name"] or ""
        new_campus_city = pending["new_campus_city"] or "India"
        if new_campus_name:
            row_c = conn.execute("SELECT id, status FROM campuses WHERE LOWER(TRIM(name)) = LOWER(?)", (new_campus_name,)).fetchone()
            if row_c:
                campus_id = int(row_c["id"])
            else:
                slug = db.slugify(new_campus_name)
                while conn.execute("SELECT id FROM campuses WHERE slug = ?", (slug,)).fetchone():
                    slug = f"{slug[:50]}-{secrets.token_hex(2)}"
                cur_c = conn.execute(
                    """
                    INSERT INTO campuses (
                        name, slug, city, kind, status, verification_note,
                        admin_contact_email, created_at
                    ) VALUES (?, ?, ?, 'Student-Requested Campus', 'pending_verification',
                              'Requested during student signup; awaiting Platform Admin verification.', ?, ?)
                    """,
                    (new_campus_name, slug, new_campus_city, email, now_str),
                )
                campus_id = int(cur_c.lastrowid)
                db.ensure_campus_defaults(conn, campus_id, now_str=now_str)

        try:
            cur = conn.execute(
                """
                INSERT INTO users (
                    username, email, password_hash, display_name, role, campus_id,
                    verification_status, requested_role, email_verified, approval_welcome_seen, onboarding_done, consent_accepted, created_at
                ) VALUES (?, ?, ?, ?, 'student', ?, 'pending_approval', ?, 1, 0, 0, 1, ?)
                """,
                (username, email, pending["password_hash"], pending["display_name"], campus_id, pending["requested_role"], now_str),
            )
        except sqlite3.IntegrityError:
            conn.close()
            self._send_json({"error": "That email or username is already registered."}, status=HTTPStatus.CONFLICT)
            return

        user_id = int(cur.lastrowid)
        conn.execute("UPDATE pending_registrations SET used = 1 WHERE id = ? OR LOWER(TRIM(email)) = ?", (pending["id"], email))
        conn.commit()
        conn.close()
        _notify_realtime(campus_ids=[campus_id], reason="new_join_request")

        # Redirect user to Login page (do NOT issue an active session cookie before login)
        self._send_json(
            {
                "ok": True,
                "account_created": True,
                "authenticated": False,
                "user_id": user_id,
                "email": email,
                "username": username,
                "verification_status": "pending_approval",
                "redirect_to": "signin",
                "message": "Email verified! Your MindSpace account is created. Please sign in to continue.",
            }
        )

    def _handle_register_resend_otp(self, body: dict[str, Any]) -> None:
        token = (body.get("verification_token") or "").strip()
        if not token:
            self._send_json({"error": "Missing verification session token."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        pending = conn.execute(
            "SELECT * FROM pending_registrations WHERE token = ? AND used = 0",
            (token,),
        ).fetchone()
        if not pending:
            conn.close()
            self._send_json({"error": "Verification session expired or invalid. Please register again."}, status=HTTPStatus.BAD_REQUEST)
            return
        if int(pending["resend_count"]) >= 5:
            conn.close()
            self._send_json({"error": "Maximum OTP resend limit reached. Please start registration again."}, status=HTTPStatus.TOO_MANY_REQUESTS)
            return
        now = datetime.now()
        try:
            last_dt = datetime.strptime(pending["last_sent_at"], "%Y-%m-%d %H:%M:%S")
            elapsed = (now - last_dt).total_seconds()
            if elapsed < 45:
                wait_s = int(45 - elapsed) + 1
                conn.close()
                self._send_json(
                    {"error": f"Please wait {wait_s} seconds before requesting another code.", "retry_after": wait_s},
                    status=HTTPStatus.TOO_MANY_REQUESTS,
                )
                return
        except ValueError:
            pass

        otp = f"{secrets.randbelow(900000) + 100000}"
        now_sec_str = now.strftime("%Y-%m-%d %H:%M:%S")
        exp_str = (now + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute(
            """
            UPDATE pending_registrations
            SET otp_hash = ?, attempts = 0, resend_count = resend_count + 1, last_sent_at = ?, expires_at = ?
            WHERE id = ?
            """,
            (_claim_hash(otp), now_sec_str, exp_str, pending["id"]),
        )
        conn.commit()
        conn.close()

        delivery = self._send_otp_email_if_configured(pending["email"], pending["username"], otp, purpose="verify your MindSpace account")
        if delivery["delivery"] in ("not_configured", "failed"):
            self._send_json(
                {"error": delivery.get("error") or "Unable to resend verification email right now.", "code": "email_delivery_unavailable"},
                status=HTTPStatus.SERVICE_UNAVAILABLE,
            )
            return
        payload: dict[str, Any] = {
            "ok": True,
            "masked_email": self._mask_email(pending["email"]),
            "delivery": delivery["delivery"],
            "cooldown_seconds": 45,
        }
        self._send_json(payload)

    def _handle_login(self, body: dict[str, Any]) -> None:
        raw_ident = body.get("identifier") or body.get("email") or body.get("username") or ""
        ident_email = db.normalize_email(raw_ident)
        ident_user = str(raw_ident).strip().lower()
        password = (body.get("password") or "").strip()
        if not ident_email or not password:
            self._send_json({"error": "Enter your email or username and password."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        db.purge_expired_demo_accounts(conn)
        conn.commit()
        attempt_key = ident_email or ident_user
        now_dt = datetime.now()
        now_sec_str = now_dt.strftime("%Y-%m-%d %H:%M:%S")
        att_row = conn.execute("SELECT failures, locked_until FROM login_attempts WHERE identifier = ?", (attempt_key,)).fetchone()
        if att_row and att_row["locked_until"] and att_row["locked_until"] > now_sec_str:
            conn.close()
            self._send_json(
                {"error": "Too many failed login attempts. Please wait a few minutes or reset your password.", "code": "login_rate_limited"},
                status=HTTPStatus.TOO_MANY_REQUESTS,
            )
            return
        row = conn.execute(
            """
            SELECT id, username, email, password_hash, role, campus_id, verification_status, email_verified, is_demo
            FROM users
            WHERE LOWER(TRIM(username)) = ? OR (email != '' AND LOWER(TRIM(email)) = ?)
            """,
            (ident_user, ident_email),
        ).fetchone()
        if not row:
            conn.close()
            err_msg = (
                "No account found with this email."
                if "@" in ident_email
                else "No account found with that email or username."
            )
            self._send_json(
                {
                    "error": err_msg,
                    "code": "account_not_found",
                },
                status=HTTPStatus.NOT_FOUND,
            )
            return
        if not db.verify_password(password, row["password_hash"]):
            prev_fails = int(att_row["failures"]) if att_row else 0
            new_fails = prev_fails + 1
            lock_str = (now_dt + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S") if new_fails >= 5 else ""
            conn.execute(
                """
                INSERT INTO login_attempts (identifier, failures, locked_until, last_attempt_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(identifier) DO UPDATE SET failures=excluded.failures, locked_until=excluded.locked_until, last_attempt_at=excluded.last_attempt_at
                """,
                (attempt_key, new_fails, lock_str, now_sec_str),
            )
            conn.commit()
            conn.close()
            self._send_json(
                {"error": "Incorrect password. Use the eye icon to check what you typed."},
                status=HTTPStatus.UNAUTHORIZED,
            )
            return
        if not row["is_demo"] and not row["email_verified"]:
            conn.close()
            self._send_json(
                {
                    "error": "Email verification is required before signing in. Complete OTP verification first.",
                    "code": "email_unverified",
                },
                status=HTTPStatus.FORBIDDEN,
            )
            return
        conn.execute("DELETE FROM login_attempts WHERE identifier = ?", (attempt_key,))
        conn.execute(
            "INSERT INTO login_activity (user_id, event_type, device_label, created_at) VALUES (?, 'login', ?, ?)",
            (int(row["id"]), self._detect_device_label(), datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        remember_me = bool(body.get("remember_me", True))
        cookie = self._create_session_cookie(int(row["id"]), max_age=2592000 if remember_me else 0)
        landing = (
            "platform-admin"
            if row["role"] == "platform_admin"
            else "college-admin"
            if row["role"] == "college_admin"
            else "home"
        )
        self._send_json(
            {
                "ok": True,
                "authenticated": True,
                "user_id": int(row["id"]),
                "role": row["role"],
                "landing_view": landing,
            },
            cookies=[cookie],
        )

    def _handle_demo_login(self, body: dict[str, Any]) -> None:
        role = (body.get("role") or "student").strip()
        if role not in ("student", "wellness_team"):
            role = "student"
        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M")
        expires_at = (now + timedelta(hours=24)).strftime("%Y-%m-%d %H:%M:%S")
        tag = secrets.token_hex(4)
        username = f"demo_{'wel' if role == 'wellness_team' else 'stu'}_{tag}"
        display = f"{'WellnessDemo' if role == 'wellness_team' else 'GuestDemo'}_{tag[:4]}"

        conn = db.get_connection()
        db.purge_expired_demo_accounts(conn)
        cur = conn.execute(
            """
            INSERT INTO users (
                username, email, password_hash, display_name, role, campus_id, interests,
                use_nickname, private_reflections, mood_popup_enabled, gentle_notifications,
                low_bandwidth, is_demo, demo_expires_at, onboarding_done, consent_accepted, created_at
            ) VALUES (?, '', ?, ?, ?, 1, 'Coding and Technology,Reading,Fitness', 1, 1, ?, 1, 0, 1, ?, 1, 1, ?)
            """,
            (
                username,
                db.hash_password(secrets.token_urlsafe(16)),
                display,
                role,
                0 if role == "wellness_team" else 1,
                expires_at,
                now_str,
            ),
        )
        uid = int(cur.lastrowid)
        conn.commit()
        conn.close()
        cookie = self._create_session_cookie(uid, max_age=86400)
        self._send_json(
            {
                "ok": True,
                "authenticated": True,
                "user_id": uid,
                "display_name": display,
                "role": role,
                "is_demo": True,
                "demo_expires_at": expires_at,
                "landing_view": "home",
            },
            cookies=[cookie],
        )

    def _handle_preview_login(self, _body: dict[str, Any]) -> None:
        conn = db.get_connection()
        row = conn.execute(
            "SELECT id FROM users WHERE username = ? AND role = ?",
            ("wellness_demo", "wellness_team"),
        ).fetchone()
        if not row:
            conn.close()
            self._send_json(
                {"error": "MindSpace preview is unavailable right now."},
                status=HTTPStatus.SERVICE_UNAVAILABLE,
            )
            return

        old_token = self._get_session_token()
        if old_token:
            conn.execute("DELETE FROM sessions WHERE token = ?", (old_token,))
            conn.commit()
        conn.close()
        cookie = self._create_session_cookie(int(row["id"]), is_preview=True)
        self._send_json({"ok": True, "authenticated": True, "is_preview": True, "landing_view": "home"}, cookies=[cookie])

    def _handle_logout(self, _body: dict[str, Any]) -> None:
        token = self._get_session_token()
        if token:
            conn = db.get_connection()
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            conn.commit()
            conn.close()
        self._send_json({"ok": True}, cookies=["mindspace_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"])

    # ---------------- FORGOT PASSWORD (EMAIL OTP) ----------------
    def _mask_email(self, email: str) -> str:
        if "@" not in email:
            return email
        local, domain = email.split("@", 1)
        vis = local[:2] if len(local) >= 2 else local[:1]
        return f"{vis}{'*' * max(2, len(local) - len(vis))}@{domain}"

    def _send_otp_email_if_configured(self, to_email: str, username: str, otp: str, purpose: str = "reset your MindSpace password") -> dict[str, Any]:
        host = (os.environ.get("SMTP_HOST") or "").strip()
        user = (os.environ.get("SMTP_USER") or "").strip()
        pwd = (os.environ.get("SMTP_PASS") or "").strip().replace(" ", "")
        port = _safe_int(os.environ.get("SMTP_PORT"), 587) or 587
        sender = (os.environ.get("SMTP_FROM") or user or "noreply@mindspace.campus").strip()
        if not host or not user or not pwd:
            if os.environ.get("MINDSPACE_ALLOW_TEST_OTP_LOG") == "1":
                print(f"[MindSpace Test OTP] To={to_email} Purpose={purpose} Code={otp}", flush=True)
                return {"delivery": "test_log"}
            print(f"[MindSpace Email OTP] SMTP not configured (missing SMTP_HOST/SMTP_USER/SMTP_PASS). Target={to_email}", flush=True)
            return {
                "delivery": "not_configured",
                "error": "Email OTP delivery is not configured yet. Add SMTP_HOST, SMTP_USER, and SMTP_PASS (Gmail App Password) in mindspace/.env and restart the server.",
            }

        msg = EmailMessage()
        msg["Subject"] = f"{otp} is your MindSpace verification code"
        msg["From"] = f"MindSpace <{sender}>" if "<" not in sender else sender
        msg["To"] = to_email
        msg["Reply-To"] = sender
        msg.set_content(
            f"Hi @{username},\n\n"
            f"Use this 6-digit verification code to {purpose}: {otp}\n\n"
            "This code expires in 10 minutes. If you did not request this, you can safely ignore this email.\n\n"
            "— MindSpace Campus Sanctuary\n"
        )
        try:
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=12) as srv:
                    srv.login(user, pwd)
                    srv.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=12) as srv:
                    srv.ehlo()
                    srv.starttls()
                    srv.ehlo()
                    srv.login(user, pwd)
                    srv.send_message(msg)
            return {"delivery": "smtp"}
        except Exception as exc:
            print(f"[MindSpace Email OTP Error] Host={host}:{port} User={user} To={to_email} Error={exc}", flush=True)
            return {
                "delivery": "failed",
                "error": f"Failed to send verification email via {host}. Verify your Gmail App Password and SMTP settings.",
            }

    def _issue_email_verification_otp(
        self, conn: sqlite3.Connection, user_id: int, email: str, username: str
    ) -> dict[str, Any]:
        otp = f"{secrets.randbelow(900000) + 100000}"
        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        exp_str = (now + timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        conn.execute("UPDATE email_verification_otps SET used = 1 WHERE user_id = ? AND used = 0", (user_id,))
        conn.execute(
            """
            INSERT INTO email_verification_otps (user_id, email, otp_hash, attempts, used, expires_at, created_at)
            VALUES (?, ?, ?, 0, 0, ?, ?)
            """,
            (user_id, email, _claim_hash(otp), exp_str, now_str),
        )
        delivery = self._send_otp_email_if_configured(email, username, otp)
        out: dict[str, Any] = {
            "masked_email": self._mask_email(email),
            "delivery": delivery["delivery"],
        }
        return out

    def _handle_verify_registration_email(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        otp = (body.get("otp") or "").strip()
        if not re.match(r"^\d{6}$", otp):
            self._send_json({"error": "Enter the 6-digit email verification code."}, status=HTTPStatus.BAD_REQUEST)
            return
        uid = int(user["id"])
        conn = db.get_connection()
        row = conn.execute(
            "SELECT * FROM email_verification_otps WHERE user_id = ? AND used = 0 ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()
        if not row:
            conn.close()
            self._send_json({"error": "No active verification code found. Request a new code."}, status=HTTPStatus.BAD_REQUEST)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if row["expires_at"] < now_str:
            conn.close()
            self._send_json({"error": "Verification code has expired. Request a new code."}, status=HTTPStatus.BAD_REQUEST)
            return
        if int(row["attempts"]) >= 5:
            conn.close()
            self._send_json({"error": "Too many incorrect attempts. Request a new verification code."}, status=HTTPStatus.TOO_MANY_REQUESTS)
            return
        if not secrets.compare_digest(row["otp_hash"], _claim_hash(otp)):
            conn.execute("UPDATE email_verification_otps SET attempts = attempts + 1 WHERE id = ?", (row["id"],))
            conn.commit()
            conn.close()
            self._send_json({"error": "Incorrect verification code. Please check and try again."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn.execute("UPDATE email_verification_otps SET used = 1 WHERE id = ?", (row["id"],))
        conn.execute("UPDATE users SET email_verified = 1 WHERE id = ?", (uid,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "email_verified": True})

    def _handle_resend_verification_email(self, user: dict[str, Any], _body: dict[str, Any]) -> None:
        if user.get("is_demo") or user.get("email_verified", 1):
            self._send_json({"ok": True, "email_verified": True})
            return
        conn = db.get_connection()
        otp_info = self._issue_email_verification_otp(conn, int(user["id"]), user["email"], user["username"])
        conn.commit()
        conn.close()
        self._send_json({"ok": True, **otp_info})

    def _handle_forgot_request(self, body: dict[str, Any]) -> None:
        raw_ident = body.get("identifier") or ""
        ident_email = db.normalize_email(raw_ident)
        ident_user = str(raw_ident).strip().lower()
        if not ident_email:
            self._send_json({"error": "Enter the email address or username for your account."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute(
            "SELECT id, username, email, is_demo FROM users WHERE LOWER(TRIM(username)) = ? OR (email != '' AND LOWER(TRIM(email)) = ?)",
            (ident_user, ident_email),
        ).fetchone()
        if not row:
            conn.close()
            self._send_json(
                {
                    "ok": True,
                    "masked_email": self._mask_email(ident_email) if "@" in ident_email else "your registered email",
                    "message": "If an account matches that email or username, a 6-digit verification code has been sent.",
                }
            )
            return
        if row["is_demo"]:
            conn.close()
            self._send_json(
                {"error": "Temporary 24-hour demo accounts do not support password resets. Create a full account instead."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        if not row["email"]:
            conn.close()
            self._send_json({"error": "No email address is linked to this account."}, status=HTTPStatus.BAD_REQUEST)
            return

        uid = int(row["id"])
        otp = f"{secrets.randbelow(900000) + 100000}"
        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        exp_str = (now + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")

        conn.execute("UPDATE password_reset_otps SET used = 1 WHERE user_id = ? AND used = 0", (uid,))
        conn.execute(
            """
            INSERT INTO password_reset_otps (user_id, email, otp_hash, attempts, verified, used, expires_at, created_at)
            VALUES (?, ?, ?, 0, 0, 0, ?, ?)
            """,
            (uid, row["email"], _claim_hash(otp), exp_str, now_str),
        )
        conn.commit()
        conn.close()

        delivery = self._send_otp_email_if_configured(row["email"], row["username"], otp, purpose="reset your MindSpace password")
        if delivery["delivery"] in ("not_configured", "failed"):
            self._send_json(
                {"error": delivery.get("error") or "Unable to send password reset code right now.", "code": "email_delivery_unavailable"},
                status=HTTPStatus.SERVICE_UNAVAILABLE,
            )
            return
        payload: dict[str, Any] = {
            "ok": True,
            "masked_email": self._mask_email(row["email"]),
            "delivery": delivery["delivery"],
        }
        self._send_json(payload)

    def _handle_forgot_verify(self, body: dict[str, Any]) -> None:
        raw_ident = body.get("identifier") or ""
        ident_email = db.normalize_email(raw_ident)
        ident_user = str(raw_ident).strip().lower()
        otp = (body.get("otp") or "").strip()
        if not ident_email or not re.match(r"^\d{6}$", otp):
            self._send_json({"error": "Enter the 6-digit verification code."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn = db.get_connection()
        user_row = conn.execute(
            "SELECT id FROM users WHERE LOWER(TRIM(username)) = ? OR (email != '' AND LOWER(TRIM(email)) = ?)",
            (ident_user, ident_email),
        ).fetchone()
        if not user_row:
            conn.close()
            self._send_json({"error": "Account not found."}, status=HTTPStatus.NOT_FOUND)
            return
        uid = int(user_row["id"])
        otp_row = conn.execute(
            "SELECT * FROM password_reset_otps WHERE user_id = ? AND used = 0 ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()
        if not otp_row:
            conn.close()
            self._send_json({"error": "No active code found. Please request a new verification code."}, status=HTTPStatus.BAD_REQUEST)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if otp_row["expires_at"] <= now_str:
            conn.close()
            self._send_json({"error": "That verification code expired. Please send a new code."}, status=HTTPStatus.BAD_REQUEST)
            return
        if int(otp_row["attempts"]) >= 5:
            conn.close()
            self._send_json({"error": "Too many incorrect guesses. Request a fresh code."}, status=HTTPStatus.TOO_MANY_REQUESTS)
            return
        if not hmac.compare_digest(otp_row["otp_hash"], _claim_hash(otp)):
            conn.execute("UPDATE password_reset_otps SET attempts = attempts + 1 WHERE id = ?", (otp_row["id"],))
            conn.commit()
            conn.close()
            self._send_json({"error": "Incorrect 6-digit code. Please check and try again."}, status=HTTPStatus.BAD_REQUEST)
            return

        reset_token = secrets.token_urlsafe(24)
        conn.execute(
            "UPDATE password_reset_otps SET verified = 1, reset_token_hash = ? WHERE id = ?",
            (_claim_hash(reset_token), otp_row["id"]),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "reset_token": reset_token})

    def _handle_forgot_reset(self, body: dict[str, Any]) -> None:
        raw_ident = body.get("identifier") or ""
        ident_email = db.normalize_email(raw_ident)
        ident_user = str(raw_ident).strip().lower()
        reset_token = (body.get("reset_token") or "").strip()
        new_password = (body.get("new_password") or "").strip()
        confirm_password = (body.get("confirm_password") or "").strip()

        if len(new_password) < 4:
            self._send_json({"error": "New password must be at least 4 characters."}, status=HTTPStatus.BAD_REQUEST)
            return
        if new_password != confirm_password:
            self._send_json({"error": "Passwords do not match. Check both fields and try again."}, status=HTTPStatus.BAD_REQUEST)
            return
        if not ident_email or not reset_token:
            self._send_json({"error": "Reset session expired. Request a new code."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn = db.get_connection()
        user_row = conn.execute(
            "SELECT id FROM users WHERE LOWER(TRIM(username)) = ? OR (email != '' AND LOWER(TRIM(email)) = ?)",
            (ident_user, ident_email),
        ).fetchone()
        if not user_row:
            conn.close()
            self._send_json({"error": "Account not found."}, status=HTTPStatus.NOT_FOUND)
            return
        uid = int(user_row["id"])
        otp_row = conn.execute(
            "SELECT * FROM password_reset_otps WHERE user_id = ? AND verified = 1 AND used = 0 ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if (
            not otp_row
            or otp_row["expires_at"] <= now_str
            or not otp_row["reset_token_hash"]
            or not hmac.compare_digest(otp_row["reset_token_hash"], _claim_hash(reset_token))
        ):
            conn.close()
            self._send_json({"error": "Verification expired or invalid. Please request a new code."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (db.hash_password(new_password), uid))
        conn.execute("UPDATE password_reset_otps SET used = 1 WHERE id = ?", (otp_row["id"],))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()

        cookie = self._create_session_cookie(uid, max_age=2592000)
        self._send_json({"ok": True}, cookies=[cookie])

    # ---------------- INSTITUTIONAL ONBOARDING ----------------
    def _handle_institutions_search(self, query_str: str) -> None:
        from urllib.parse import parse_qs

        params = parse_qs(query_str)
        q = (params.get("q", [""])[0] or "").strip().lower()
        conn = db.get_connection()
        rows = db.rows_to_dicts(
            conn.execute(
                """
                SELECT id, name, slug, city, kind, domain, website, logo_url, description,
                       support_email, support_hours, support_location, status
                FROM campuses
                WHERE status IN ('approved', 'pending_verification')
                ORDER BY CASE WHEN status = 'approved' THEN 0 ELSE 1 END, id ASC
                """
            ).fetchall()
        )
        conn.close()
        if q:
            rows = [
                r
                for r in rows
                if q in r["name"].lower() or q in r["city"].lower() or q in r["domain"].lower()
            ]
        self._send_json({"institutions": rows})

    def _handle_institution_register_request(self, body: dict[str, Any]) -> None:
        college_name = (body.get("college_name") or "").strip()[:100]
        city = (body.get("city") or "India").strip()[:50]
        kind = (body.get("kind") or "College / University").strip()[:60]
        domain = (body.get("domain") or "").strip().lower().lstrip("@")[:80]
        website = (body.get("website") or "").strip()[:180]
        logo_url = _sanitize_logo_url(body.get("logo_url") or "")
        description = (body.get("description") or "").strip()[:400]
        support_email = db.normalize_email(body.get("support_email") or "")
        admin_name = (body.get("admin_name") or "").strip()[:60]
        admin_email = db.normalize_email(body.get("admin_email") or "")
        admin_designation = (body.get("admin_designation") or "Dean / Wellness Coordinator").strip()[:60]
        admin_password = (body.get("admin_password") or "").strip()

        if len(college_name) < 3:
            self._send_json({"error": "Enter your official college or university name."}, status=HTTPStatus.BAD_REQUEST)
            return
        if not domain or "." not in domain or " " in domain:
            self._send_json({"error": "Enter an official college email domain (e.g., college.edu.in)."}, status=HTTPStatus.BAD_REQUEST)
            return
        if not admin_name or not admin_email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", admin_email):
            self._send_json({"error": "Enter the authorised administrator name and valid institutional email."}, status=HTTPStatus.BAD_REQUEST)
            return
        if len(admin_password) < 4:
            self._send_json({"error": "Create a password (4+ characters) for your institutional admin portal."}, status=HTTPStatus.BAD_REQUEST)
            return
        inst_safety = moderation.check_text_safety(f"{college_name} {description} {admin_name}")
        if not inst_safety["allowed"]:
            self._send_safety_block(inst_safety)
            return
        if website and not re.match(r"^https?://", website, re.IGNORECASE):
            website = f"https://{website}"

        conn = db.get_connection()
        existing_c = conn.execute(
            "SELECT id, status FROM campuses WHERE LOWER(TRIM(name)) = LOWER(?) OR (domain != '' AND LOWER(domain) = ?)",
            (college_name, domain),
        ).fetchone()
        if existing_c:
            conn.close()
            self._send_json(
                {"error": "This institution already has a space or pending verification application."},
                status=HTTPStatus.CONFLICT,
            )
            return
        existing_u = conn.execute(
            "SELECT id FROM users WHERE LOWER(TRIM(email)) = ?", (admin_email,)
        ).fetchone()
        if existing_u:
            conn.close()
            self._send_json(
                {"error": "That administrator email is already registered on MindSpace. Sign in instead or use a dedicated office email."},
                status=HTTPStatus.CONFLICT,
            )
            return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        slug = db.slugify(college_name)
        while conn.execute("SELECT id FROM campuses WHERE slug = ?", (slug,)).fetchone():
            slug = f"{slug[:48]}-{secrets.token_hex(2)}"

        cur_c = conn.execute(
            """
            INSERT INTO campuses (
                name, slug, city, kind, domain, website, logo_url, description,
                support_email, status, verification_note,
                admin_contact_name, admin_contact_email, admin_contact_designation, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending_verification',
                      'Submitted via Institutional Onboarding; awaiting Platform Admin domain & officer check.',
                      ?, ?, ?, ?)
            """,
            (
                college_name,
                slug,
                city or "India",
                kind,
                domain,
                website,
                logo_url,
                description or f"Dedicated student wellbeing community for {college_name}.",
                support_email or admin_email,
                admin_name,
                admin_email,
                admin_designation,
                now_str,
            ),
        )
        new_cid = int(cur_c.lastrowid)

        local_part = re.sub(r"[^a-z0-9_.-]+", "", admin_email.split("@", 1)[0])[:16] or "admin"
        uname = f"{local_part}_admin"
        while conn.execute("SELECT id FROM users WHERE LOWER(TRIM(username)) = ?", (uname,)).fetchone():
            uname = f"{local_part[:12]}_{secrets.token_hex(2)}"

        cur_u = conn.execute(
            """
            INSERT INTO users (
                username, email, password_hash, display_name, role, campus_id,
                verification_status, requested_role, approval_welcome_seen, onboarding_done, consent_accepted, created_at
            ) VALUES (?, ?, ?, ?, 'college_admin', ?, 'pending_approval', 'college_admin', 0, 1, 1, ?)
            """,
            (uname, admin_email, db.hash_password(admin_password), admin_name[:32], new_cid, now_str),
        )
        admin_uid = int(cur_u.lastrowid)
        conn.execute("UPDATE campuses SET created_by_user_id = ? WHERE id = ?", (admin_uid, new_cid))
        db.ensure_campus_defaults(conn, new_cid)
        conn.commit()
        conn.close()
        _notify_realtime(broadcast_all=True, reason="new_college_request")

        cookie = self._create_session_cookie(admin_uid, max_age=2592000)
        self._send_json(
            {
                "ok": True,
                "authenticated": True,
                "campus_id": new_cid,
                "status": "pending_verification",
                "message": "Institution onboarding request submitted. Status is Pending Verification until a Platform Admin approves your campus.",
                "landing_view": "college-admin",
            },
            cookies=[cookie],
        )

    # ---------------- REAL-TIME SYNC, DEMO EXPLORER & APPROVAL WELCOME ----------------
    def _compute_sync_sig(self, conn: sqlite3.Connection, user: dict[str, Any]) -> str:
        uid = int(user["id"])
        real_cid = _safe_int(user.get("real_campus_id") or user.get("campus_id"), 1) or 1
        active_cid = 1 if user.get("demo_mode_active") else real_cid
        u_row = conn.execute(
            "SELECT verification_status, role, approval_welcome_seen FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
        c_row = conn.execute("SELECT status FROM campuses WHERE id = ?", (real_cid,)).fetchone()
        ann_max = conn.execute(
            "SELECT COALESCE(MAX(id), 0) FROM campus_announcements WHERE campus_id = ? OR is_platform_wide = 1",
            (active_cid,),
        ).fetchone()[0]
        ann_reads = conn.execute("SELECT COUNT(*) FROM announcement_reads WHERE user_id = ?", (uid,)).fetchone()[0]
        fb_cnt = conn.execute("SELECT COUNT(*), COALESCE(MAX(updated_at), '') FROM feedback_items WHERE user_id = ?", (uid,)).fetchone()
        pending_members = 0
        if _is_college_admin(user):
            pending_members = conn.execute(
                "SELECT COUNT(*) FROM users WHERE campus_id = ? AND is_demo = 0 AND verification_status = 'pending_approval'",
                (real_cid,),
            ).fetchone()[0]
        pending_colleges = 0
        if _is_platform_admin(user):
            pending_colleges = conn.execute(
                "SELECT COUNT(*) FROM campuses WHERE status = 'pending_verification'"
            ).fetchone()[0]
        parts = [
            u_row["verification_status"] if u_row else "",
            u_row["role"] if u_row else "",
            str(u_row["approval_welcome_seen"] if u_row else 1),
            c_row["status"] if c_row else "",
            str(int(bool(user.get("demo_mode_active")))),
            str(ann_max),
            str(ann_reads),
            str(fb_cnt[0]),
            str(fb_cnt[1]),
            str(pending_members),
            str(pending_colleges),
        ]
        return "|".join(parts)

    def _handle_sync_state(self) -> None:
        user = self._require_user()
        if not user:
            return
        conn = db.get_connection()
        sig = self._compute_sync_sig(conn, user)
        conn.close()
        self._send_json(
            {
                "ok": True,
                "sync_sig": sig,
                "verification_status": user.get("verification_status"),
                "campus_status": user.get("campus_status"),
                "approval_welcome_seen": bool(user.get("approval_welcome_seen")),
                "demo_mode_active": bool(user.get("demo_mode_active")),
            }
        )

    def _handle_sse_events(self) -> None:
        user = self._require_user()
        if not user:
            return
        uid = int(user["id"])
        real_cid = _safe_int(user.get("campus_id"), 1) or 1
        q = _subscribe_realtime(uid, real_cid, is_global=_is_platform_admin(user))
        try:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            conn = db.get_connection()
            sig = self._compute_sync_sig(conn, user)
            conn.close()
            self.wfile.write(f"event: connected\ndata: {json.dumps({'sync_sig': sig})}\n\n".encode("utf-8"))
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=20)
                    self.wfile.write(f"event: sync\ndata: {msg}\n\n".encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(b": keepalive\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            _unsubscribe_realtime(q, uid, real_cid)

    def _handle_demo_explore_enter(self, user: dict[str, Any], _body: dict[str, Any]) -> None:
        tok = self._get_session_token()
        if not tok:
            self._send_json({"error": "Session required."}, status=HTTPStatus.UNAUTHORIZED)
            return
        conn = db.get_connection()
        conn.execute("UPDATE sessions SET demo_mode_active = 1 WHERE token = ? AND user_id = ?", (tok, int(user["id"])))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "demo_mode_active": True})

    def _handle_demo_explore_exit(self, user: dict[str, Any], _body: dict[str, Any]) -> None:
        tok = self._get_session_token()
        if not tok:
            self._send_json({"error": "Session required."}, status=HTTPStatus.UNAUTHORIZED)
            return
        conn = db.get_connection()
        conn.execute("UPDATE sessions SET demo_mode_active = 0 WHERE token = ? AND user_id = ?", (tok, int(user["id"])))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "demo_mode_active": False})

    def _handle_approval_welcome_ack(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        tok = self._get_session_token()
        conn = db.get_connection()
        conn.execute("UPDATE users SET approval_welcome_seen = 1 WHERE id = ?", (uid,))
        if body.get("exit_demo") and tok:
            conn.execute("UPDATE sessions SET demo_mode_active = 0 WHERE token = ? AND user_id = ?", (tok, uid))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "approval_welcome_seen": True})

    # ---------------- BOOTSTRAP ----------------
    def _compute_personal_patterns(self, checkins: list[dict[str, Any]], reflections: list[dict[str, Any]]) -> dict[str, Any]:
        """Compute strictly private, non-diagnostic self-understanding patterns for the student."""
        mood_counts: dict[str, int] = {}
        for c in checkins:
            m = c.get("mood", "")
            if m and m != "skip":
                mood_counts[m] = mood_counts.get(m, 0) + 1

        helpful_cues = {
            "walk": "evening walks",
            "music": "listening to music",
            "library": "quiet library time",
            "friend": "talking with a friend",
            "call": "calling someone from home",
            "sleep": "getting extra rest",
            "break": "stepping away for a break",
            "sketch": "creative sketching",
            "tea": "a calm tea break",
        }
        found_cues: list[str] = []
        combined = " ".join([r.get("user_text", "") for r in reflections] + [c.get("note", "") for c in checkins]).lower()
        for kw, label in helpful_cues.items():
            if kw in combined and label not in found_cues:
                found_cues.append(label)

        top_mood = max(mood_counts.items(), key=lambda x: x[1])[0] if mood_counts else None
        cnt = len(checkins)
        summary = (
            f"You paused to check in {cnt} {'time' if cnt == 1 else 'times'} recently. "
            + (f"Your most frequent reflection state was '{top_mood}'. " if top_mood else "")
            + (
                f"Activities appearing in your own notes: {', '.join(found_cues[:3])}."
                if found_cues
                else "Notice what small routines make hard days feel lighter."
            )
        )
        return {
            "checkin_count": len(checkins),
            "reflection_count": len(reflections),
            "mood_ribbon": [c.get("mood") for c in checkins[:7]],
            "helpful_cues": found_cues[:4],
            "summary": summary,
        }

    def _compute_campus_insights(self, conn: Any, campus_id: int) -> dict[str, Any]:
        """Strictly aggregate, k-anonymized (threshold >= 3) institutional insights."""
        mood_rows = conn.execute(
            "SELECT mood, COUNT(*) AS cnt FROM mood_checkins WHERE campus_id = ? AND mood != 'skip' GROUP BY mood ORDER BY cnt DESC",
            (campus_id,),
        ).fetchall()
        safe_moods = [{"mood": r["mood"], "count": r["cnt"]} for r in mood_rows if r["cnt"] >= 3]
        suppressed_moods = any(r["cnt"] < 3 for r in mood_rows)

        anon_rows = conn.execute(
            "SELECT topic, COUNT(*) AS cnt FROM anonymous_messages WHERE campus_id = ? AND reports_count < 3 GROUP BY topic ORDER BY cnt DESC",
            (campus_id,),
        ).fetchall()
        anon_topics = [{"topic": r["topic"], "count": r["cnt"]} for r in anon_rows]

        circle_rows = conn.execute(
            "SELECT circle_name, COUNT(*) AS cnt FROM circle_memberships WHERE campus_id = ? GROUP BY circle_name ORDER BY cnt DESC LIMIT 4",
            (campus_id,),
        ).fetchall()

        total_connections = (
            conn.execute("SELECT COUNT(*) FROM buddy_requests br JOIN buddies b ON b.id = br.buddy_id WHERE b.campus_id = ?", (campus_id,)).fetchone()[0]
            + conn.execute("SELECT COALESCE(SUM(me_too_count + rooting_count), 0) FROM campus_posts WHERE campus_id = ?", (campus_id,)).fetchone()[0]
        )
        help_views = conn.execute("SELECT COUNT(*) FROM counsellor_requests WHERE campus_id = ?", (campus_id,)).fetchone()[0]

        top_theme = safe_moods[0]["mood"] if safe_moods else (anon_topics[0]["topic"] if anon_topics else None)
        suggested_action = (
            "Host a low-pressure 1st-year coding doubt-clearing & tea break before mid-sems."
            if top_theme in ("stressed", "Academic Pressure", "Ask Without Judgement")
            else "Encourage casual evening walks and small Interest Circle mixers for new students."
        )

        return {
            "k_threshold": 3,
            "suppressed_small_groups": suppressed_moods,
            "mood_themes": safe_moods,
            "anon_topics": anon_topics,
            "popular_circles": [{"name": r["circle_name"], "members": r["cnt"] + 12} for r in circle_rows],
            "supportive_interactions": int(total_connections),
            "support_pathways_accessed": int(help_views),
            "suggested_action": suggested_action,
        }

    def _handle_bootstrap(self) -> None:
        conn = db.get_connection()
        approved_campuses = db.rows_to_dicts(
            conn.execute(
                """
                SELECT id, name, slug, city, kind, domain, website, logo_url, description,
                       support_email, support_hours, support_location, status
                FROM campuses
                WHERE status IN ('approved', 'pending_verification')
                ORDER BY CASE WHEN status = 'approved' THEN 0 ELSE 1 END, id ASC
                """
            ).fetchall()
        )
        all_counts_rows = conn.execute(
            "SELECT campus_id, COUNT(*) AS cnt FROM users WHERE is_demo = 0 GROUP BY campus_id"
        ).fetchall()
        member_cnt_map = {int(r["campus_id"]): int(r["cnt"]) for r in all_counts_rows}
        for ac in approved_campuses:
            ac["students_count"] = member_cnt_map.get(int(ac["id"]), 0)
        conn.close()

        user = self._get_current_user()
        if not user:
            guest_conn = db.get_connection()
            guest_helplines = _load_campus_helplines(guest_conn, 1)
            guest_circles = _load_campus_circles(guest_conn, 1)
            guest_conn.close()
            self._send_json(
                {
                    "authenticated": False,
                    "campuses": approved_campuses,
                    "roles": db.PUBLIC_SIGNUP_ROLES,
                    "all_roles": db.ROLES,
                    "categories": db.COMMUNITY_CATEGORIES,
                    "circles_catalog": guest_circles,
                    "helplines": guest_helplines,
                    "ai_mode": "gemini" if moderation.is_gemini_configured() else "local_demo",
                }
            )
            return

        uid = int(user["id"])
        real_cid = int(user.get("campus_id") or 1)
        is_demo_explorer = bool(user.get("demo_mode_active"))
        user["real_campus_id"] = real_cid
        user["real_campus_name"] = user.get("campus_name", "Your Campus")
        user["real_campus_status"] = user.get("campus_status", "approved")
        user["real_verification_status"] = user.get("verification_status", "verified")
        cid = 1 if is_demo_explorer else real_cid
        conn = db.get_connection()
        cur = conn.cursor()
        if is_demo_explorer:
            demo_c = cur.execute("SELECT name, status FROM campuses WHERE id = 1").fetchone()
            if demo_c:
                user["campus_name"] = demo_c["name"]
                user["campus_status"] = demo_c["status"]

        blocked_rows = cur.execute("SELECT blocked_display FROM blocked_authors WHERE user_id = ?", (uid,)).fetchall()
        blocked_set = [r["blocked_display"] for r in blocked_rows]

        checkins = db.rows_to_dicts(
            cur.execute("SELECT * FROM mood_checkins WHERE user_id = ? ORDER BY id DESC LIMIT 15", (uid,)).fetchall()
        )
        latest_mood = checkins[0]["mood"] if checkins else "skip"
        latest_note = checkins[0].get("note", "") if checkins else ""

        posts = db.rows_to_dicts(
            cur.execute(
                "SELECT * FROM campus_posts WHERE campus_id = ? AND (reports_count < 3 OR deleted_by_admin = 1) ORDER BY id DESC",
                (cid,),
            ).fetchall()
        )
        posts = [
            _redact_deleted_item(p, ("title", "body"))
            for p in posts
            if p["author_display"] not in blocked_set
        ]
        campus_react_rows = cur.execute(
            "SELECT post_id, kind FROM campus_post_reactions WHERE user_id = ?", (uid,)
        ).fetchall()
        campus_react_map: dict[int, set[str]] = {}
        for cr in campus_react_rows:
            campus_react_map.setdefault(cr["post_id"], set()).add(cr["kind"])

        replies = db.rows_to_dicts(cur.execute("SELECT * FROM campus_replies ORDER BY id ASC").fetchall())
        replies_by_post: dict[int, list[dict[str, Any]]] = {}
        for r in replies:
            if r["author_display"] not in blocked_set:
                _redact_deleted_item(r, ("body",))
                r["is_mine"] = r["user_id"] == uid
                replies_by_post.setdefault(r["post_id"], []).append(r)
        for p in posts:
            p["is_mine"] = p["user_id"] == uid
            p["my_reactions"] = sorted(campus_react_map.get(p["id"], set()))
            p["replies"] = replies_by_post.get(p["id"], [])

        # Anonymous Space: zero user_id stored; separated cleanly and scoped to campus
        anon_msgs = db.rows_to_dicts(
            cur.execute(
                """
                SELECT id, alias, topic, message, support_count, reports_count, created_at,
                       deleted_by_admin, deletion_reason, deleted_at, deleted_by_role, edited_by_admin
                FROM anonymous_messages
                WHERE campus_id = ? AND (reports_count < 3 OR deleted_by_admin = 1)
                ORDER BY id DESC
                """,
                (cid,),
            ).fetchall()
        )
        anon_msgs = [
            _redact_deleted_item(am, ("message",))
            for am in anon_msgs
            if am["alias"] not in blocked_set
        ]
        anon_replies = db.rows_to_dicts(
            cur.execute(
                """
                SELECT id, thread_id, alias, body, reports_count, created_at,
                       deleted_by_admin, deletion_reason, deleted_at, deleted_by_role, edited_by_admin
                FROM anonymous_replies
                WHERE (reports_count < 3 OR deleted_by_admin = 1)
                ORDER BY id ASC
                """
            ).fetchall()
        )
        anon_by_thread: dict[int, list[dict[str, Any]]] = {}
        for ar in anon_replies:
            if ar["alias"] not in blocked_set:
                _redact_deleted_item(ar, ("body",))
                anon_by_thread.setdefault(ar["thread_id"], []).append(ar)
        existing_locks = {
            r["lock_hash"] for r in cur.execute("SELECT lock_hash FROM anonymous_reaction_locks").fetchall()
        }
        for am in anon_msgs:
            am["replies"] = anon_by_thread.get(am["id"], [])
            am["my_supported"] = _anon_reaction_lock(uid, am["id"]) in existing_locks

        reflections = db.rows_to_dicts(
            cur.execute("SELECT * FROM reflections WHERE user_id = ? ORDER BY id DESC LIMIT 25", (uid,)).fetchall()
        )
        ref_turns = db.rows_to_dicts(
            cur.execute("SELECT id, reflection_id, role, content, created_at FROM reflection_turns WHERE user_id = ? ORDER BY id ASC", (uid,)).fetchall()
        )
        turns_map: dict[int, list[dict[str, Any]]] = {}
        for rt in ref_turns:
            turns_map.setdefault(rt["reflection_id"], []).append(rt)
        for rf in reflections:
            rf["turns"] = turns_map.get(rf["id"], [])
        personal_patterns = self._compute_personal_patterns(checkins, reflections)

        # Interest circles (campus-isolated posts & counts)
        joined_circles = {
            r["circle_name"]
            for r in cur.execute("SELECT circle_name FROM circle_memberships WHERE user_id = ?", (uid,)).fetchall()
        }
        member_counts = {
            r["circle_name"]: r["cnt"]
            for r in cur.execute("SELECT circle_name, COUNT(*) AS cnt FROM circle_memberships WHERE campus_id = ? GROUP BY circle_name", (cid,)).fetchall()
        }
        circles_data = []
        for c in _load_campus_circles(conn, cid):
            circles_data.append(
                {
                    **c,
                    "joined": c["name"] in joined_circles,
                    "members_count": member_counts.get(c["name"], 0) + (12 if cid == 1 else 1),
                }
            )
        c_posts = db.rows_to_dicts(
            cur.execute(
                "SELECT * FROM circle_posts WHERE campus_id = ? AND (reports_count < 3 OR deleted_by_admin = 1) ORDER BY id DESC",
                (cid,),
            ).fetchall()
        )
        c_posts = [
            _redact_deleted_item(cp, ("title", "body"))
            for cp in c_posts
            if cp["author_display"] not in blocked_set
        ]
        my_circle_reacts = {
            r["post_id"]
            for r in cur.execute("SELECT post_id FROM circle_post_reactions WHERE user_id = ?", (uid,)).fetchall()
        }
        c_replies = db.rows_to_dicts(cur.execute("SELECT * FROM circle_replies ORDER BY id ASC").fetchall())
        c_rep_map: dict[int, list[dict[str, Any]]] = {}
        for cr in c_replies:
            if cr["author_display"] not in blocked_set:
                _redact_deleted_item(cr, ("body",))
                cr["is_mine"] = cr["user_id"] == uid
                c_rep_map.setdefault(cr["post_id"], []).append(cr)
        for cp in c_posts:
            cp["is_mine"] = cp["user_id"] == uid
            cp["my_supported"] = cp["id"] in my_circle_reacts
            cp["replies"] = c_rep_map.get(cp["id"], [])

        # Buddies & Quiet Study Room (campus-isolated)
        buddies = db.rows_to_dicts(
            cur.execute(
                """
                SELECT b.id, b.owner_user_id, b.alias, b.activity, b.availability, b.bio,
                       b.deleted_by_admin, b.deletion_reason, b.deleted_at, b.deleted_by_role, b.edited_by_admin,
                       COALESCE(up.account_visibility, 'campus') AS owner_visibility,
                       COALESCE(up.allow_interactions_from, 'campus') AS owner_interactions
                FROM buddies b
                LEFT JOIN user_preferences up ON up.user_id = b.owner_user_id
                WHERE b.campus_id = ?
                  AND (b.owner_user_id = ? OR COALESCE(up.account_visibility, 'campus') != 'private')
                ORDER BY b.id DESC
                """,
                (cid, uid),
            ).fetchall()
        )
        buddies = [_redact_deleted_item(b, ("availability", "bio")) for b in buddies]
        my_sent_reqs = {
            r["buddy_id"]: r["status"]
            for r in cur.execute("SELECT buddy_id, status FROM buddy_requests WHERE from_user_id = ?", (uid,)).fetchall()
        }
        incoming_reqs = db.rows_to_dicts(
            cur.execute(
                """
                SELECT br.id, br.buddy_id, br.from_display, br.note, br.status, br.created_at, b.activity
                FROM buddy_requests br
                JOIN buddies b ON b.id = br.buddy_id
                WHERE b.owner_user_id = ?
                ORDER BY br.id DESC
                """,
                (uid,),
            ).fetchall()
        )
        for b in buddies:
            b["is_mine"] = b["owner_user_id"] == uid
            b["my_request_status"] = my_sent_reqs.get(b["id"])

        study_room = db.rows_to_dicts(
            cur.execute(
                "SELECT id, user_id, display_name, focus_topic, duration_mins, created_at FROM study_room_presence WHERE campus_id = ? ORDER BY id DESC",
                (cid,),
            ).fetchall()
        )
        for sr in study_room:
            sr["is_mine"] = sr["user_id"] == uid

        joined_ch = {
            r["challenge_id"]
            for r in cur.execute("SELECT challenge_id FROM challenge_joins WHERE user_id = ?", (uid,)).fetchall()
        }
        challenges = db.rows_to_dicts(
            cur.execute("SELECT * FROM challenges WHERE campus_id = ? ORDER BY id ASC", (cid,)).fetchall()
        )
        for ch in challenges:
            _redact_deleted_item(ch, ("title", "description", "when_text"))
            ch["joined"] = ch["id"] in joined_ch

        bookings = db.rows_to_dicts(
            cur.execute("SELECT * FROM counsellor_requests WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()
        )
        peer_matches = db.rows_to_dicts(
            cur.execute(
                "SELECT display_name, interests FROM users WHERE id != ? AND campus_id = ? LIMIT 6", (uid, cid)
            ).fetchall()
        )
        campus_insights = self._compute_campus_insights(conn, cid)
        campus_info_row = cur.execute(
            """
            SELECT id, name, slug, city, kind, domain, website, logo_url, description,
                   support_email, support_hours, support_location, status, verification_note,
                   admin_contact_name, admin_contact_email, admin_contact_designation
            FROM campuses WHERE id = ?
            """,
            (cid,),
        ).fetchone()
        campus_info = dict(campus_info_row) if campus_info_row else None

        campus_announcements = db.rows_to_dicts(
            cur.execute(
                """
                SELECT ca.*, COALESCE(c.name, 'MindSpace Platform') AS campus_name,
                       CASE WHEN ar.announcement_id IS NOT NULL THEN 1 ELSE 0 END AS is_read
                FROM campus_announcements ca
                LEFT JOIN campuses c ON c.id = ca.campus_id
                LEFT JOIN announcement_reads ar ON ar.announcement_id = ca.id AND ar.user_id = ?
                WHERE ca.campus_id = ? OR ca.is_platform_wide = 1
                ORDER BY ca.is_pinned DESC,
                         CASE ca.priority WHEN 'Urgent' THEN 3 WHEN 'Important' THEN 2 ELSE 1 END DESC,
                         ca.id DESC
                LIMIT 30
                """,
                (uid, cid),
            ).fetchall()
        )
        campus_events = db.rows_to_dicts(
            cur.execute("SELECT * FROM campus_events WHERE campus_id = ? ORDER BY id DESC LIMIT 20", (cid,)).fetchall()
        )
        rsvp_counts = {
            int(r["event_id"]): int(r["cnt"])
            for r in cur.execute("SELECT event_id, COUNT(*) AS cnt FROM campus_event_rsvps GROUP BY event_id").fetchall()
        }
        my_rsvps = {
            int(r["event_id"])
            for r in cur.execute("SELECT event_id FROM campus_event_rsvps WHERE user_id = ?", (uid,)).fetchall()
        }
        for ev in campus_events:
            ev["rsvp_count"] = rsvp_counts.get(int(ev["id"]), 0)
            ev["my_rsvp"] = int(ev["id"]) in my_rsvps

        # Strictly scoped College Admin payload (ZERO private reflections, ZERO mood history)
        college_admin_data = None
        if user.get("role") == "college_admin":
            campus_reports = db.rows_to_dicts(
                cur.execute(
                    """
                    SELECT mr.id, mr.content_type, mr.content_id, mr.reason, mr.status, mr.resolution_note, mr.created_at,
                           COALESCE(cp.title, am.topic, clp.title, '') AS snippet_title,
                           COALESCE(SUBSTR(cp.body, 1, 140), SUBSTR(am.message, 1, 140), SUBSTR(clp.body, 1, 140), '') AS snippet_body,
                           COALESCE(cp.author_display, am.alias, clp.author_display, 'Unknown') AS content_author
                    FROM moderation_reports mr
                    LEFT JOIN campus_posts cp ON mr.content_type = 'campus_post' AND mr.content_id = cp.id
                    LEFT JOIN anonymous_messages am ON mr.content_type = 'anonymous_message' AND mr.content_id = am.id
                    LEFT JOIN circle_posts clp ON mr.content_type = 'circle_post' AND mr.content_id = clp.id
                    WHERE mr.campus_id = ?
                    ORDER BY CASE WHEN mr.status = 'pending' THEN 0 ELSE 1 END, mr.id DESC
                    LIMIT 40
                    """,
                    (cid,),
                ).fetchall()
            )
            campus_members = db.rows_to_dicts(
                cur.execute(
                    """
                    SELECT id, username, email, display_name, role, requested_role, verification_status, created_at
                    FROM users
                    WHERE campus_id = ? AND is_demo = 0
                    ORDER BY CASE WHEN verification_status IN ('pending_approval', 'role_pending_approval') THEN 0 ELSE 1 END, id DESC
                    LIMIT 80
                    """,
                    (cid,),
                ).fetchall()
            )
            pending_requests = [
                m for m in campus_members
                if m.get("role") == "student" and m.get("verification_status") in ("pending_approval", "role_pending_approval")
            ]
            college_admin_data = {
                "campus": campus_info,
                "reports": campus_reports,
                "members": campus_members,
                "pending_requests": pending_requests,
                "stats": {
                    "members_count": len(campus_members),
                    "pending_join_requests": len(pending_requests),
                    "posts_count": len(posts),
                    "events_count": len(campus_events),
                    "announcements_count": len(campus_announcements),
                    "pending_reports": sum(1 for r in campus_reports if r.get("status") == "pending"),
                },
            }

        # Strictly scoped Platform Admin payload (ZERO student journals or mood check-ins)
        platform_admin_data = None
        if user.get("role") == "platform_admin":
            all_campuses = db.rows_to_dicts(
                cur.execute("SELECT * FROM campuses ORDER BY CASE WHEN status = 'pending_verification' THEN 0 ELSE 1 END, id ASC").fetchall()
            )
            for cm in all_campuses:
                cm["members_count"] = member_cnt_map.get(int(cm["id"]), 0)
            plat_reports = db.rows_to_dicts(
                cur.execute(
                    """
                    SELECT mr.id, mr.campus_id, COALESCE(c.name, 'Campus') AS campus_name,
                           mr.content_type, mr.content_id, mr.reason, mr.status, mr.resolution_note, mr.created_at,
                           COALESCE(cp.title, am.topic, clp.title, '') AS snippet_title
                    FROM moderation_reports mr
                    LEFT JOIN campuses c ON c.id = mr.campus_id
                    LEFT JOIN campus_posts cp ON mr.content_type = 'campus_post' AND mr.content_id = cp.id
                    LEFT JOIN anonymous_messages am ON mr.content_type = 'anonymous_message' AND mr.content_id = am.id
                    LEFT JOIN circle_posts clp ON mr.content_type = 'circle_post' AND mr.content_id = clp.id
                    ORDER BY CASE WHEN mr.status = 'pending' THEN 0 ELSE 1 END, mr.id DESC
                    LIMIT 50
                    """
                ).fetchall()
            )
            plat_settings = {
                r["key"]: r["value"]
                for r in cur.execute("SELECT key, value FROM platform_settings").fetchall()
            }
            platform_admin_data = {
                "campuses": all_campuses,
                "reports": plat_reports,
                "settings": plat_settings,
                "stats": {
                    "total_colleges": len(all_campuses),
                    "approved_colleges": sum(1 for c in all_campuses if c.get("status") == "approved"),
                    "pending_colleges": sum(1 for c in all_campuses if c.get("status") == "pending_verification"),
                    "total_accounts": sum(member_cnt_map.values()),
                    "pending_reports": sum(1 for r in plat_reports if r.get("status") == "pending"),
                },
            }
        notifications: list[dict[str, Any]] = []
        if college_admin_data and college_admin_data["stats"].get("pending_join_requests"):
            cnt_req = college_admin_data["stats"]["pending_join_requests"]
            notifications.append(
                {
                    "id": "ca-join-requests",
                    "kind": "admin",
                    "title": f"{cnt_req} student campus join request{'s' if cnt_req != 1 else ''} awaiting review",
                    "body": "Open College Admin Console to approve or decline student access.",
                    "time": "Action needed",
                    "target_view": "college-admin",
                }
            )
        for req_item in incoming_reqs:
            if req_item.get("status") == "Pending":
                notifications.append(
                    {
                        "id": f"buddy-{req_item['id']}",
                        "kind": "buddy",
                        "title": f"{req_item['from_display']} sent a buddy request",
                        "body": f"{req_item.get('activity', 'Campus activity')} • {req_item.get('note') or 'Quiet check-in'}",
                        "time": req_item.get("created_at", ""),
                        "target_view": "buddies",
                    }
                )
        for p in posts:
            if p.get("is_mine") and p.get("replies"):
                last_rep = p["replies"][-1]
                if not last_rep.get("is_mine"):
                    notifications.append(
                        {
                            "id": f"creply-{last_rep['id']}",
                            "kind": "community",
                            "title": f"{last_rep['author_display']} replied to your post",
                            "body": p.get("title", "Campus Community"),
                            "time": last_rep.get("created_at", ""),
                            "target_view": "campus",
                        }
                    )
        if user.get("is_demo") and not user.get("is_preview"):
            notifications.append(
                {
                    "id": "demo-expiry",
                    "kind": "info",
                    "title": "Temporary 24-hour Demo session",
                    "body": "Data created in demo mode automatically deletes after 24 hours.",
                    "time": "Active now",
                    "target_view": "settings",
                }
            )
        if user.get("gentle_notifications") and not user.get("is_preview"):
            notifications.append(
                {
                    "id": "gentle-checkin",
                    "kind": "calm",
                    "title": "Optional quiet check-in",
                    "body": "No streaks or pressure—explore Anonymous Space, Study Room, or rest anytime.",
                    "time": "Today",
                    "target_view": "home",
                }
            )
        user_prefs = db.get_user_preferences(conn, uid)
        current_tok = self._get_session_token() or ""
        active_sessions = db.rows_to_dicts(
            cur.execute(
                "SELECT device_label, created_at, last_active_at, is_preview, CASE WHEN token = ? THEN 1 ELSE 0 END AS is_current FROM sessions WHERE user_id = ? ORDER BY rowid DESC LIMIT 12",
                (current_tok, uid),
            ).fetchall()
        )
        login_activity = db.rows_to_dicts(
            cur.execute(
                "SELECT id, event_type, device_label, created_at FROM login_activity WHERE user_id = ? ORDER BY id DESC LIMIT 15",
                (uid,),
            ).fetchall()
        )
        my_feedback = db.rows_to_dicts(
            cur.execute(
                "SELECT id, feedback_uid, sender_role, campus_id, recipient_type, categories_json, priority, subject, description, attachment_name, status, admin_response, responded_by_name, created_at, updated_at FROM feedback_items WHERE user_id = ? ORDER BY id DESC LIMIT 40",
                (uid,),
            ).fetchall()
        )
        for fb in my_feedback:
            try:
                fb["categories"] = json.loads(fb.get("categories_json") or "[]")
            except json.JSONDecodeError:
                fb["categories"] = []

        admin_feedback_inbox: list[dict[str, Any]] = []
        if _is_platform_admin(user):
            admin_feedback_inbox = db.rows_to_dicts(
                cur.execute(
                    """
                    SELECT f.id, f.feedback_uid, f.user_id, f.sender_role, f.campus_id, f.recipient_type,
                           f.categories_json, f.priority, f.subject, f.description, f.attachment_name,
                           f.attachment_data, f.status, f.admin_response, f.responded_by_name, f.created_at, f.updated_at,
                           u.display_name AS sender_name, u.username AS sender_username,
                           COALESCE(c.name, 'Campus') AS campus_name
                    FROM feedback_items f
                    JOIN users u ON u.id = f.user_id
                    LEFT JOIN campuses c ON c.id = f.campus_id
                    WHERE f.recipient_type = 'platform_admin'
                    ORDER BY f.id DESC LIMIT 60
                    """
                ).fetchall()
            )
        elif _is_college_admin(user):
            admin_feedback_inbox = db.rows_to_dicts(
                cur.execute(
                    """
                    SELECT f.id, f.feedback_uid, f.user_id, f.sender_role, f.campus_id, f.recipient_type,
                           f.categories_json, f.priority, f.subject, f.description, f.attachment_name,
                           f.attachment_data, f.status, f.admin_response, f.responded_by_name, f.created_at, f.updated_at,
                           u.display_name AS sender_name, u.username AS sender_username,
                           COALESCE(c.name, 'Campus') AS campus_name
                    FROM feedback_items f
                    JOIN users u ON u.id = f.user_id
                    LEFT JOIN campuses c ON c.id = f.campus_id
                    WHERE f.recipient_type = 'college_admin' AND f.campus_id = ?
                    ORDER BY f.id DESC LIMIT 60
                    """,
                    (cid,),
                ).fetchall()
            )
        for fb in admin_feedback_inbox:
            try:
                fb["categories"] = json.loads(fb.get("categories_json") or "[]")
            except json.JSONDecodeError:
                fb["categories"] = []

        # Respect user notification preferences for unread announcements & feedback responses
        for ann in campus_announcements:
            if not ann.get("is_read"):
                is_plat_ann = bool(ann.get("is_platform_wide"))
                if (is_plat_ann and user_prefs.get("notif_platform_announcements", 1)) or (not is_plat_ann and user_prefs.get("notif_college_announcements", 1)):
                    notifications.append(
                        {
                            "id": f"ann-{ann['id']}",
                            "kind": "announcement",
                            "title": f"[{ann.get('priority', 'Normal')}] {ann['title']}",
                            "body": (ann.get("campus_name") or "Campus") + " • " + ann["body"][:80],
                            "time": ann.get("created_at", ""),
                            "target_view": "announcements",
                        }
                    )
        if user_prefs.get("notif_feedback_responses", 1):
            for fb in my_feedback:
                if fb.get("admin_response"):
                    notifications.append(
                        {
                            "id": f"fb-resp-{fb['id']}-{fb['status']}",
                            "kind": "feedback",
                            "title": f"Feedback {fb['feedback_uid']} updated: {fb['status']}",
                            "body": fb["admin_response"][:90],
                            "time": fb.get("updated_at", ""),
                            "target_view": "feedback",
                        }
                    )

        counsellors_data = _load_campus_counsellors(conn, cid)
        helplines_data = _load_campus_helplines(conn, cid)
        sync_sig = self._compute_sync_sig(conn, user)
        if is_demo_explorer:
            college_admin_data = None
            platform_admin_data = None
        approval_welcome_pending = bool(
            not user.get("is_demo")
            and not user.get("approval_welcome_seen")
            and (
                (user.get("role") == "student" and user.get("real_verification_status") == "verified")
                or (user.get("role") == "college_admin" and user.get("real_campus_status") == "approved")
            )
        )
        conn.close()

        self._send_json(
            {
                "authenticated": True,
                "user": user,
                "demo_explorer": is_demo_explorer,
                "approval_welcome_pending": approval_welcome_pending,
                "sync_sig": sync_sig,
                "user_preferences": user_prefs,
                "active_sessions": active_sessions,
                "login_activity": login_activity,
                "feedback_items": my_feedback,
                "admin_feedback_inbox": admin_feedback_inbox,
                "campuses": approved_campuses,
                "campus_info": campus_info,
                "campus_announcements": campus_announcements,
                "unread_announcements_count": sum(1 for a in campus_announcements if not a.get("is_read")),
                "campus_events": campus_events,
                "roles": db.ROLES,
                "blocked_authors": blocked_set,
                "latest_mood": latest_mood,
                "latest_note": latest_note,
                "recommendations": moderation.get_recommendations_for_mood(latest_mood, latest_note),
                "checkins": checkins,
                "personal_patterns": personal_patterns,
                "categories": db.COMMUNITY_CATEGORIES,
                "campus_posts": posts,
                "anonymous_messages": anon_msgs,
                "reflections": reflections,
                "circles": circles_data,
                "circle_posts": c_posts,
                "buddies": buddies,
                "incoming_buddy_requests": incoming_reqs,
                "study_room": study_room,
                "challenges": challenges,
                "counsellors": counsellors_data,
                "helplines": helplines_data,
                "bookings": bookings,
                "peer_matches": peer_matches,
                "campus_insights": campus_insights,
                "notifications": notifications,
                "college_admin_data": college_admin_data,
                "platform_admin_data": platform_admin_data,
                "ai_status": {k: v for k, v in moderation.get_ai_status().items() if k != "masked_key" or user.get("role") == "platform_admin"},
                "ai_mode": moderation.get_ai_status()["provider"],
            }
        )

    # ---------------- ONBOARDING & SETTINGS ----------------
    def _send_safety_block(self, safety: dict[str, Any]) -> None:
        self._send_json(
            {
                "error": safety.get("reason")
                or "MindSpace Safety Shield paused this submission because it contains explicit or harmful language.",
                "code": safety.get("code") or "moderation_blocked",
                "flagged_category": safety.get("flagged_category") or "Community Safety",
            },
            status=HTTPStatus.BAD_REQUEST,
        )

    def _require_approved_member(self, user: dict[str, Any]) -> bool:
        if user.get("is_demo"):
            return True
        if user.get("role") in ("college_admin", "platform_admin", "club_lead", "wellness_team"):
            return True
        status = (user.get("verification_status") or "").strip().lower()
        if status in ("pending_approval", "rejected"):
            msg = (
                "Your campus join request was declined by your College Administrator. Contact your institution office or switch campus in Privacy & Settings."
                if status == "rejected"
                else "Your request to join this college space is waiting for approval from your College Administrator. Private Reflection and Mood Check-in stay available meanwhile!"
            )
            self._send_json(
                {"error": msg, "code": "membership_rejected" if status == "rejected" else "membership_pending"},
                status=HTTPStatus.FORBIDDEN,
            )
            return False
        if not user.get("email_verified", 1):
            self._send_json(
                {
                    "error": "Please verify your email address with the 6-digit code before posting in shared campus spaces.",
                    "code": "email_unverified",
                },
                status=HTTPStatus.FORBIDDEN,
            )
            return False
        return True

    def _handle_onboarding(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        display_name = (body.get("display_name") or user["display_name"]).strip()[:32]
        interests = (body.get("interests") or user["interests"]).strip()[:240]
        use_nickname = 1 if body.get("use_nickname", True) else 0
        private_reflections = 1 if body.get("private_reflections", True) else 0
        mood_popup_enabled = 1 if body.get("mood_popup_enabled", True) else 0
        consent_accepted = 1 if body.get("consent_accepted", True) else 0
        if not consent_accepted:
            self._send_json({"error": "Please review and accept the privacy guidelines to proceed."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{display_name} {interests}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return

        conn = db.get_connection()
        conn.execute(
            """
            UPDATE users
            SET display_name = ?, interests = ?, use_nickname = ?, private_reflections = ?,
                mood_popup_enabled = ?, onboarding_done = 1, consent_accepted = 1
            WHERE id = ?
            """,
            (display_name, interests, use_nickname, private_reflections, mood_popup_enabled, user["id"]),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_update_settings(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        display_name = (body.get("display_name") or user["display_name"]).strip()[:32]
        full_name = (body.get("full_name") if body.get("full_name") is not None else user.get("full_name", "")).strip()[:60]
        phone = (body.get("phone") if body.get("phone") is not None else user.get("phone", "")).strip()[:24]
        bio = (body.get("bio") if body.get("bio") is not None else user.get("bio", "")).strip()[:240]
        avatar_url = _sanitize_logo_url(body.get("avatar_url")) if body.get("avatar_url") is not None else (user.get("avatar_url") or "")
        interests = (body.get("interests") or user["interests"]).strip()[:240]
        safety = moderation.check_text_safety(f"{display_name} {full_name} {bio} {interests}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        use_nickname = 1 if body.get("use_nickname", True) else 0
        private_reflections = 1 if body.get("private_reflections", True) else 0
        mood_popup_enabled = 1 if body.get("mood_popup_enabled", True) else 0
        gentle_notifications = 1 if body.get("gentle_notifications", True) else 0
        low_bandwidth = 1 if body.get("low_bandwidth", False) else 0
        campus_id = _safe_int(body.get("campus_id"), _safe_int(user.get("campus_id"), 1)) or 1

        conn = db.get_connection()
        if user.get("role") == "college_admin":
            campus_id = _safe_int(user.get("campus_id"), 1) or 1
        valid_c = conn.execute("SELECT id, domain, status FROM campuses WHERE id = ?", (campus_id,)).fetchone()
        if not valid_c or (
            valid_c["status"] not in ("approved", "pending_verification")
            and campus_id != _safe_int(user.get("campus_id"), 1)
        ):
            campus_id = _safe_int(user.get("campus_id"), 1) or 1
            valid_c = conn.execute("SELECT id, domain, status FROM campuses WHERE id = ?", (campus_id,)).fetchone()

        verification_status = user.get("verification_status", "verified")
        if user.get("role") == "student" and campus_id != _safe_int(user.get("campus_id"), 1) and valid_c:
            verification_status = "pending_approval"
        conn.execute(
            """
            UPDATE users
            SET display_name = ?, full_name = ?, phone = ?, bio = ?, avatar_url = ?,
                interests = ?, use_nickname = ?, private_reflections = ?,
                mood_popup_enabled = ?, gentle_notifications = ?, low_bandwidth = ?, campus_id = ?,
                verification_status = ?
            WHERE id = ?
            """,
            (
                display_name,
                full_name,
                phone,
                bio,
                avatar_url,
                interests,
                use_nickname,
                private_reflections,
                mood_popup_enabled,
                gentle_notifications,
                low_bandwidth,
                campus_id,
                verification_status,
                user["id"],
            ),
        )
        conn.execute("UPDATE circle_memberships SET campus_id = ? WHERE user_id = ?", (campus_id, user["id"]))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    # ---------------- MOOD CHECK-IN ----------------
    def _handle_checkin(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        mood = (body.get("mood") or "skip").strip().lower()
        note = (body.get("note") or "").strip()[:300]
        if mood == "skip":
            self._send_json({"mood": "skip", "recommendations": moderation.get_recommendations_for_mood("skip")})
            return

        safety = moderation.check_text_safety(note) if note else {"allowed": True, "show_helpline_nudge": False}
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        conn.execute(
            "INSERT INTO mood_checkins (user_id, campus_id, mood, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (user["id"], user.get("campus_id", 1), mood, note, now_str),
        )
        conn.commit()
        checkins = db.rows_to_dicts(
            conn.execute("SELECT * FROM mood_checkins WHERE user_id = ? ORDER BY id DESC LIMIT 15", (user["id"],)).fetchall()
        )
        conn.close()

        self._send_json(
            {
                "mood": mood,
                "note": note,
                "recommendations": moderation.get_recommendations_for_mood(mood, note),
                "checkins": checkins,
                "show_helpline_nudge": safety["show_helpline_nudge"],
            }
        )

    def _handle_delete_checkin(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        cid = int(body.get("id", 0))
        conn = db.get_connection()
        conn.execute("DELETE FROM mood_checkins WHERE id = ? AND user_id = ?", (cid, user["id"]))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    # ---------------- CAMPUS COMMUNITY ----------------
    def _public_author_name(self, user: dict[str, Any]) -> str:
        return user["display_name"] if user["use_nickname"] else f"{user['display_name']} (Campus)"

    def _handle_create_campus_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        circle = (body.get("circle") or "College Life").strip()
        if circle not in db.COMMUNITY_CATEGORIES:
            circle = "General Discussions"
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:800]
        if not title:
            self._send_json({"error": "Please add a title for your post."}, status=HTTPStatus.BAD_REQUEST)
            return

        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return

        author = self._public_author_name(user)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        cur = conn.execute(
            "INSERT INTO campus_posts (campus_id, user_id, circle, author_display, title, body, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user.get("campus_id", 1), user["id"], circle, author, title, content, now_str),
        )
        pid = int(cur.lastrowid)
        conn.commit()
        post = dict(conn.execute("SELECT * FROM campus_posts WHERE id = ?", (pid,)).fetchone())
        post["replies"] = []
        conn.close()
        self._send_json({"post": post, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_react_campus_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = _safe_int(body.get("post_id"))
        kind = "me_too" if body.get("kind") == "me_too" else "rooting"
        col = "me_too_count" if kind == "me_too" else "rooting_count"
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        post = conn.execute("SELECT id, user_id, campus_id, deleted_by_admin FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not post or _safe_int(post["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Post not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if post["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This post was removed by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        if post["user_id"] == user["id"]:
            conn.close()
            self._send_json({"error": "You cannot react to your own post."}, status=HTTPStatus.BAD_REQUEST)
            return

        exists = conn.execute(
            "SELECT 1 FROM campus_post_reactions WHERE user_id = ? AND post_id = ? AND kind = ?",
            (user["id"], post_id, kind),
        ).fetchone()
        if exists:
            conn.execute(
                "DELETE FROM campus_post_reactions WHERE user_id = ? AND post_id = ? AND kind = ?",
                (user["id"], post_id, kind),
            )
            conn.execute(f"UPDATE campus_posts SET {col} = MAX(0, {col} - 1) WHERE id = ?", (post_id,))
            active = False
        else:
            conn.execute(
                "INSERT INTO campus_post_reactions (user_id, post_id, kind) VALUES (?, ?, ?)",
                (user["id"], post_id, kind),
            )
            conn.execute(f"UPDATE campus_posts SET {col} = {col} + 1 WHERE id = ?", (post_id,))
            active = True
        conn.commit()
        row = conn.execute("SELECT id, me_too_count, rooting_count FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        conn.close()
        result = dict(row)
        result["active"] = active
        self._send_json(result)

    def _handle_edit_campus_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = int(body.get("post_id", 0))
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:800]
        if not title:
            self._send_json({"error": "Title cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id, deleted_by_admin FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own posts."}, status=HTTPStatus.FORBIDDEN)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This post was deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn.execute("UPDATE campus_posts SET title = ?, body = ? WHERE id = ?", (title, content, post_id))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_delete_campus_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        post_id = _safe_int(body.get("post_id"))
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only delete your own posts."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM campus_replies WHERE post_id = ?", (post_id,))
        conn.execute("DELETE FROM campus_post_reactions WHERE post_id = ?", (post_id,))
        conn.execute("DELETE FROM campus_posts WHERE id = ?", (post_id,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_reply_campus_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = _safe_int(body.get("post_id"))
        content = (body.get("body") or "").strip()[:500]
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return

        author = self._public_author_name(user)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        parent = conn.execute("SELECT id, campus_id, deleted_by_admin FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not parent or _safe_int(parent["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Post not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if parent["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "Cannot comment on a post deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        cur = conn.execute(
            "INSERT INTO campus_replies (post_id, user_id, author_display, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (post_id, user["id"], author, content, now_str),
        )
        rid = int(cur.lastrowid)
        conn.commit()
        reply = dict(conn.execute("SELECT * FROM campus_replies WHERE id = ?", (rid,)).fetchone())
        conn.close()
        self._send_json({"reply": reply, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_edit_campus_reply(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        rid = _safe_int(body.get("id"))
        content = (body.get("body") or "").strip()[:500]
        if not content:
            self._send_json({"error": "Comment cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id, deleted_by_admin FROM campus_replies WHERE id = ?", (rid,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own comments."}, status=HTTPStatus.FORBIDDEN)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This comment was deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn.execute("UPDATE campus_replies SET body = ? WHERE id = ?", (content, rid))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_delete_campus_reply(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        rid = _safe_int(body.get("id"))
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM campus_replies WHERE id = ?", (rid,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only delete your own comments."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM campus_replies WHERE id = ?", (rid,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_report_campus_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = _safe_int(body.get("post_id"))
        reason = (body.get("reason") or "Inappropriate or hurtful content").strip()[:200]
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        row = conn.execute("SELECT id, campus_id FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or _safe_int(row["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Post not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        conn.execute("UPDATE campus_posts SET reports_count = reports_count + 1 WHERE id = ?", (post_id,))
        conn.execute(
            """
            INSERT INTO moderation_reports (campus_id, reporter_user_id, content_type, content_id, reason, status, created_at)
            VALUES (?, ?, 'campus_post', ?, ?, 'pending', ?)
            """,
            (cid, user["id"], post_id, reason, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Reported for campus moderation review. Thank you for keeping MindSpace safe."})

    def _handle_block_author(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        target = (body.get("author_display") or "").strip()[:60]
        if not target or target == user["display_name"]:
            self._send_json({"error": "Cannot block this display name."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        conn.execute("INSERT OR IGNORE INTO blocked_authors (user_id, blocked_display) VALUES (?, ?)", (user["id"], target))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_unblock_author(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        target = (body.get("author_display") or "").strip()[:60]
        conn = db.get_connection()
        conn.execute("DELETE FROM blocked_authors WHERE user_id = ? AND blocked_display = ?", (user["id"], target))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    # ---------------- ANONYMOUS SPACE ----------------
    def _handle_create_anonymous(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(_user):
            return
        topic = (body.get("topic") or "Everyday Struggles").strip()[:60]
        message = (body.get("message") or "").strip()[:900]
        safety = moderation.check_text_safety(message)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return

        # Fresh rotating alias; zero user_id written. claim_token allows only the creator to edit/delete.
        alias = moderation.generate_anonymous_alias()
        claim_token = secrets.token_urlsafe(18)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        cid = int(_user.get("campus_id") or 1)
        cur = conn.execute(
            "INSERT INTO anonymous_messages (campus_id, alias, topic, message, claim_hash, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (cid, alias, topic, message, _claim_hash(claim_token), now_str),
        )
        mid = int(cur.lastrowid)
        conn.commit()
        created = dict(
            conn.execute(
                """
                SELECT id, alias, topic, message, support_count, reports_count, created_at,
                       deleted_by_admin, deletion_reason, deleted_at, deleted_by_role, edited_by_admin
                FROM anonymous_messages WHERE id = ?
                """,
                (mid,),
            ).fetchone()
        )
        created["replies"] = []
        conn.close()
        self._send_json(
            {"message_item": created, "claim_token": claim_token, "show_helpline_nudge": safety["show_helpline_nudge"]}
        )

    def _handle_edit_anonymous(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(_user):
            return
        msg_id = int(body.get("id", 0))
        claim_token = (body.get("claim_token") or "").strip()
        message = (body.get("message") or "").strip()[:900]
        safety = moderation.check_text_safety(message)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT claim_hash, deleted_by_admin FROM anonymous_messages WHERE id = ?", (msg_id,)).fetchone()
        if not row or not claim_token or not hmac.compare_digest(row["claim_hash"], _claim_hash(claim_token)):
            conn.close()
            self._send_json({"error": "Only the author of this anonymous post can edit it."}, status=HTTPStatus.FORBIDDEN)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This entry was deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn.execute("UPDATE anonymous_messages SET message = ? WHERE id = ?", (message, msg_id))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_delete_anonymous(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        msg_id = _safe_int(body.get("id"))
        claim_token = (body.get("claim_token") or "").strip()
        conn = db.get_connection()
        row = conn.execute("SELECT claim_hash FROM anonymous_messages WHERE id = ?", (msg_id,)).fetchone()
        if not row or not claim_token or not hmac.compare_digest(row["claim_hash"], _claim_hash(claim_token)):
            conn.close()
            self._send_json({"error": "Only the author of this anonymous post can delete it."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM anonymous_replies WHERE thread_id = ?", (msg_id,))
        conn.execute("DELETE FROM anonymous_reaction_locks WHERE thread_id = ?", (msg_id,))
        conn.execute("DELETE FROM anonymous_messages WHERE id = ?", (msg_id,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_reply_anonymous(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(_user):
            return
        thread_id = _safe_int(body.get("thread_id"))
        content = (body.get("body") or "").strip()[:500]
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return

        alias = moderation.generate_anonymous_alias()
        claim_token = secrets.token_urlsafe(18)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cid = _safe_int(_user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        thread = conn.execute("SELECT id, campus_id, deleted_by_admin FROM anonymous_messages WHERE id = ?", (thread_id,)).fetchone()
        if not thread or _safe_int(thread["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Conversation not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if thread["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "Cannot reply to an entry deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        cur = conn.execute(
            "INSERT INTO anonymous_replies (thread_id, alias, body, claim_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (thread_id, alias, content, _claim_hash(claim_token), now_str),
        )
        rid = int(cur.lastrowid)
        conn.commit()
        reply = dict(
            conn.execute(
                """
                SELECT id, thread_id, alias, body, reports_count, created_at,
                       deleted_by_admin, deletion_reason, deleted_at, deleted_by_role, edited_by_admin
                FROM anonymous_replies WHERE id = ?
                """,
                (rid,),
            ).fetchone()
        )
        conn.close()
        self._send_json({"reply": reply, "claim_token": claim_token, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_edit_anon_reply(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(_user):
            return
        rid = _safe_int(body.get("id"))
        claim_token = (body.get("claim_token") or "").strip()
        content = (body.get("body") or "").strip()[:500]
        if not content:
            self._send_json({"error": "Reply cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT claim_hash, deleted_by_admin FROM anonymous_replies WHERE id = ?", (rid,)).fetchone()
        if not row or not claim_token or not row["claim_hash"] or not hmac.compare_digest(row["claim_hash"], _claim_hash(claim_token)):
            conn.close()
            self._send_json({"error": "Only the author of this anonymous reply can edit it."}, status=HTTPStatus.FORBIDDEN)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This reply was deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn.execute("UPDATE anonymous_replies SET body = ? WHERE id = ?", (content, rid))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_delete_anon_reply(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        rid = _safe_int(body.get("id"))
        claim_token = (body.get("claim_token") or "").strip()
        conn = db.get_connection()
        row = conn.execute("SELECT claim_hash FROM anonymous_replies WHERE id = ?", (rid,)).fetchone()
        if not row or not claim_token or not row["claim_hash"] or not hmac.compare_digest(row["claim_hash"], _claim_hash(claim_token)):
            conn.close()
            self._send_json({"error": "Only the author of this anonymous reply can delete it."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM anonymous_replies WHERE id = ?", (rid,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_support_anonymous(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        msg_id = _safe_int(body.get("id"))
        claim_token = (body.get("claim_token") or "").strip()
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        row = conn.execute("SELECT id, campus_id, claim_hash, deleted_by_admin FROM anonymous_messages WHERE id = ?", (msg_id,)).fetchone()
        if not row or _safe_int(row["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Conversation not found."}, status=HTTPStatus.NOT_FOUND)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This entry was removed by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        if claim_token and row["claim_hash"] and hmac.compare_digest(row["claim_hash"], _claim_hash(claim_token)):
            conn.close()
            self._send_json({"error": "You cannot react to your own anonymous post."}, status=HTTPStatus.BAD_REQUEST)
            return

        lock = _anon_reaction_lock(int(user["id"]), msg_id)
        exists = conn.execute("SELECT 1 FROM anonymous_reaction_locks WHERE lock_hash = ?", (lock,)).fetchone()
        if exists:
            conn.execute("DELETE FROM anonymous_reaction_locks WHERE lock_hash = ?", (lock,))
            conn.execute("UPDATE anonymous_messages SET support_count = MAX(0, support_count - 1) WHERE id = ?", (msg_id,))
            active = False
        else:
            conn.execute(
                "INSERT INTO anonymous_reaction_locks (lock_hash, thread_id, created_at) VALUES (?, ?, ?)",
                (lock, msg_id, datetime.now().strftime("%Y-%m-%d %H:%M")),
            )
            conn.execute("UPDATE anonymous_messages SET support_count = support_count + 1 WHERE id = ?", (msg_id,))
            active = True
        conn.commit()
        updated = conn.execute("SELECT id, support_count FROM anonymous_messages WHERE id = ?", (msg_id,)).fetchone()
        conn.close()
        res = dict(updated)
        res["active"] = active
        self._send_json(res)

    def _handle_report_anonymous(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        msg_id = _safe_int(body.get("id"))
        reason = (body.get("reason") or "Safety or harassment review").strip()[:200]
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        row = conn.execute("SELECT id, campus_id FROM anonymous_messages WHERE id = ?", (msg_id,)).fetchone()
        if not row or _safe_int(row["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Message not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        conn.execute("UPDATE anonymous_messages SET reports_count = reports_count + 1 WHERE id = ?", (msg_id,))
        conn.execute(
            """
            INSERT INTO moderation_reports (campus_id, reporter_user_id, content_type, content_id, reason, status, created_at)
            VALUES (?, ?, 'anonymous_message', ?, ?, 'pending', ?)
            """,
            (cid, user["id"], msg_id, reason, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Reported for campus safety review."})

    # ---------------- PRIVATE REFLECTION ----------------
    def _handle_create_reflection(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        user_text = (body.get("text") or "").strip()[:1200]
        if not user_text:
            self._send_json({"error": "Write a thought first so we can reflect together."}, status=HTTPStatus.BAD_REQUEST)
            return

        result = moderation.generate_reflection_reply(user_text)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        cur = conn.execute(
            "INSERT INTO reflections (user_id, user_text, ai_reply, mood_tag, created_at) VALUES (?, ?, ?, ?, ?)",
            (user["id"], user_text, result["reply"], "reflection", now_str),
        )
        rid = int(cur.lastrowid)
        conn.commit()
        created = dict(conn.execute("SELECT * FROM reflections WHERE id = ?", (rid,)).fetchone())
        created["turns"] = []
        conn.close()
        self._send_json({"reflection": created, "show_helpline_nudge": result["show_helpline_nudge"], "source": result["source"]})

    def _handle_reply_reflection(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        rid = _safe_int(body.get("reflection_id"))
        user_text = (body.get("text") or "").strip()[:1200]
        if not user_text:
            self._send_json({"error": "Write a follow-up thought to continue reflecting."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn = db.get_connection()
        parent = conn.execute("SELECT * FROM reflections WHERE id = ? AND user_id = ?", (rid, user["id"])).fetchone()
        if not parent:
            conn.close()
            self._send_json({"error": "Reflection thread not found."}, status=HTTPStatus.NOT_FOUND)
            return

        prior_turns = db.rows_to_dicts(
            conn.execute(
                "SELECT role, content FROM reflection_turns WHERE reflection_id = ? AND user_id = ? ORDER BY id ASC",
                (rid, user["id"]),
            ).fetchall()
        )
        history = [
            {"role": "user", "content": parent["user_text"]},
            {"role": "assistant", "content": parent["ai_reply"]},
            *prior_turns,
        ]
        result = moderation.generate_reflection_reply(user_text, history=history)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        cur_u = conn.execute(
            "INSERT INTO reflection_turns (reflection_id, user_id, role, content, created_at) VALUES (?, ?, 'user', ?, ?)",
            (rid, user["id"], user_text, now_str),
        )
        u_id = int(cur_u.lastrowid)
        cur_a = conn.execute(
            "INSERT INTO reflection_turns (reflection_id, user_id, role, content, created_at) VALUES (?, ?, 'assistant', ?, ?)",
            (rid, user["id"], result["reply"], now_str),
        )
        a_id = int(cur_a.lastrowid)
        conn.commit()
        user_turn = dict(conn.execute("SELECT id, reflection_id, role, content, created_at FROM reflection_turns WHERE id = ?", (u_id,)).fetchone())
        assistant_turn = dict(conn.execute("SELECT id, reflection_id, role, content, created_at FROM reflection_turns WHERE id = ?", (a_id,)).fetchone())
        conn.close()
        self._send_json({
            "user_turn": user_turn,
            "assistant_turn": assistant_turn,
            "show_helpline_nudge": result["show_helpline_nudge"],
            "source": result["source"],
        })

    def _handle_delete_reflection(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        rid = _safe_int(body.get("id"))
        conn = db.get_connection()
        conn.execute("DELETE FROM reflection_turns WHERE reflection_id = ? AND user_id = ?", (rid, user["id"]))
        conn.execute("DELETE FROM reflections WHERE id = ? AND user_id = ?", (rid, user["id"]))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    # ---------------- INTEREST CIRCLES ----------------
    def _handle_circle_toggle(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        circle_name = (body.get("circle_name") or "").strip()
        reason = (body.get("reason") or "").strip()[:240]
        conn = db.get_connection()
        cid = int(user.get("campus_id") or 1)
        valid = {c["name"] for c in _load_campus_circles(conn, cid)}
        if circle_name not in valid:
            conn.close()
            self._send_json({"error": "Invalid interest circle."}, status=HTTPStatus.BAD_REQUEST)
            return
        exists = conn.execute(
            "SELECT 1 FROM circle_memberships WHERE user_id = ? AND circle_name = ?", (user["id"], circle_name)
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM circle_memberships WHERE user_id = ? AND circle_name = ?", (user["id"], circle_name))
            if reason:
                conn.execute(
                    "INSERT INTO exit_feedback (context_type, item_name, reason, created_at) VALUES ('circle_leave', ?, ?, ?)",
                    (circle_name, reason, datetime.now().strftime("%Y-%m-%d %H:%M")),
                )
            joined = False
        else:
            cid = int(user.get("campus_id") or 1)
            conn.execute("INSERT INTO circle_memberships (user_id, campus_id, circle_name) VALUES (?, ?, ?)", (user["id"], cid, circle_name))
            joined = True
        conn.commit()
        conn.close()
        self._send_json({"circle_name": circle_name, "joined": joined})

    def _handle_create_circle_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        circle_name = (body.get("circle_name") or "Coding and Technology").strip()
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:800]
        if not title:
            self._send_json({"error": "Please enter a discussion title."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        cid = int(user.get("campus_id") or 1)
        cur = conn.execute(
            "INSERT INTO circle_posts (campus_id, circle_name, user_id, author_display, title, body, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cid, circle_name, user["id"], user["display_name"], title, content, now_str),
        )
        pid = int(cur.lastrowid)
        conn.commit()
        post = dict(conn.execute("SELECT * FROM circle_posts WHERE id = ?", (pid,)).fetchone())
        post["replies"] = []
        conn.close()
        self._send_json({"post": post, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_edit_circle_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = int(body.get("post_id", 0))
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:800]
        if not title:
            self._send_json({"error": "Title cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id, deleted_by_admin FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own circle posts."}, status=HTTPStatus.FORBIDDEN)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This discussion was deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn.execute("UPDATE circle_posts SET title = ?, body = ? WHERE id = ?", (title, content, post_id))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_delete_circle_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        post_id = _safe_int(body.get("post_id"))
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only delete your own circle posts."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM circle_replies WHERE post_id = ?", (post_id,))
        conn.execute("DELETE FROM circle_post_reactions WHERE post_id = ?", (post_id,))
        conn.execute("DELETE FROM circle_posts WHERE id = ?", (post_id,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_react_circle_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = _safe_int(body.get("post_id"))
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        post = conn.execute("SELECT id, user_id, campus_id, deleted_by_admin FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not post or _safe_int(post["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Post not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if post["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This post was removed by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        if post["user_id"] == user["id"]:
            conn.close()
            self._send_json({"error": "You cannot react to your own post."}, status=HTTPStatus.BAD_REQUEST)
            return
        exists = conn.execute(
            "SELECT 1 FROM circle_post_reactions WHERE user_id = ? AND post_id = ?", (user["id"], post_id)
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM circle_post_reactions WHERE user_id = ? AND post_id = ?", (user["id"], post_id))
            conn.execute("UPDATE circle_posts SET support_count = MAX(0, support_count - 1) WHERE id = ?", (post_id,))
            active = False
        else:
            conn.execute("INSERT INTO circle_post_reactions (user_id, post_id) VALUES (?, ?)", (user["id"], post_id))
            conn.execute("UPDATE circle_posts SET support_count = support_count + 1 WHERE id = ?", (post_id,))
            active = True
        conn.commit()
        row = conn.execute("SELECT id, support_count FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        conn.close()
        res = dict(row)
        res["active"] = active
        self._send_json(res)

    def _handle_reply_circle_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = _safe_int(body.get("post_id"))
        content = (body.get("body") or "").strip()[:500]
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        parent = conn.execute("SELECT id, campus_id, deleted_by_admin FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not parent or _safe_int(parent["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Circle discussion not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if parent["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "Cannot comment on a circle discussion deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        cur = conn.execute(
            "INSERT INTO circle_replies (post_id, user_id, author_display, body, created_at) VALUES (?, ?, ?, ?, ?)",
            (post_id, user["id"], user["display_name"], content, now_str),
        )
        rid = int(cur.lastrowid)
        conn.commit()
        reply = dict(conn.execute("SELECT * FROM circle_replies WHERE id = ?", (rid,)).fetchone())
        conn.close()
        self._send_json({"reply": reply})

    def _handle_edit_circle_reply(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        rid = _safe_int(body.get("id"))
        content = (body.get("body") or "").strip()[:500]
        if not content:
            self._send_json({"error": "Reply cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id, deleted_by_admin FROM circle_replies WHERE id = ?", (rid,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own comments."}, status=HTTPStatus.FORBIDDEN)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This comment was deleted by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn.execute("UPDATE circle_replies SET body = ? WHERE id = ?", (content, rid))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_delete_circle_reply(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        rid = _safe_int(body.get("id"))
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM circle_replies WHERE id = ?", (rid,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only delete your own comments."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM circle_replies WHERE id = ?", (rid,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_report_circle_post(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        post_id = _safe_int(body.get("post_id"))
        reason = (body.get("reason") or "Disruptive circle content").strip()[:200]
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        row = conn.execute("SELECT id, campus_id FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or _safe_int(row["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Discussion not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        conn.execute("UPDATE circle_posts SET reports_count = reports_count + 1 WHERE id = ?", (post_id,))
        conn.execute(
            """
            INSERT INTO moderation_reports (campus_id, reporter_user_id, content_type, content_id, reason, status, created_at)
            VALUES (?, ?, 'circle_post', ?, ?, 'pending', ?)
            """,
            (cid, user["id"], post_id, reason, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Reported for campus moderation review."})

    # ---------------- BUDDIES & ACTIVITIES ----------------
    def _handle_create_buddy(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        activity = (body.get("activity") or "Library study partner").strip()[:60]
        availability = (body.get("availability") or "").strip()[:60]
        bio = (body.get("bio") or "").strip()[:240]
        if not availability or not bio:
            self._send_json({"error": "Please enter availability and a short note (no phone numbers needed)."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{activity} {availability} {bio}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        cid = int(user.get("campus_id") or 1)
        cur = conn.execute(
            "INSERT INTO buddies (campus_id, owner_user_id, alias, activity, availability, bio, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (cid, user["id"], user["display_name"], activity, availability, bio, now_str),
        )
        bid = int(cur.lastrowid)
        conn.commit()
        created = dict(conn.execute("SELECT * FROM buddies WHERE id = ?", (bid,)).fetchone())
        conn.close()
        self._send_json({"buddy": created})

    def _handle_send_buddy_request(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        buddy_id = _safe_int(body.get("buddy_id"))
        note = (body.get("note") or "Would love to connect on campus!").strip()[:200]
        safety = moderation.check_text_safety(note)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        target_buddy = conn.execute("SELECT id, campus_id, owner_user_id, deleted_by_admin FROM buddies WHERE id = ?", (buddy_id,)).fetchone()
        if not target_buddy or _safe_int(target_buddy["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Buddy listing not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if target_buddy["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This buddy listing was removed by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        if target_buddy["owner_user_id"] == user["id"]:
            conn.close()
            self._send_json({"error": "You cannot send a buddy request to yourself."}, status=HTTPStatus.BAD_REQUEST)
            return
        if target_buddy["owner_user_id"]:
            owner_prefs = db.get_user_preferences(conn, int(target_buddy["owner_user_id"]))
            if owner_prefs.get("account_visibility") == "private" or owner_prefs.get("allow_interactions_from") == "nobody":
                conn.close()
                self._send_json(
                    {"error": "This user has restricted incoming requests in their privacy settings."},
                    status=HTTPStatus.FORBIDDEN,
                )
                return
        existing = conn.execute(
            "SELECT id FROM buddy_requests WHERE buddy_id = ? AND from_user_id = ?", (buddy_id, user["id"])
        ).fetchone()
        if existing:
            conn.close()
            self._send_json({"ok": True, "status": "Pending"})
            return
        conn.execute(
            "INSERT INTO buddy_requests (buddy_id, from_user_id, from_display, note, status, created_at) VALUES (?, ?, ?, ?, 'Pending', ?)",
            (buddy_id, user["id"], user["display_name"], note, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "status": "Pending"})

    def _handle_withdraw_buddy_request(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        buddy_id = int(body.get("buddy_id", 0))
        reason = (body.get("reason") or "").strip()[:240]
        conn = db.get_connection()
        row = conn.execute(
            "SELECT br.id, b.activity FROM buddy_requests br JOIN buddies b ON b.id = br.buddy_id WHERE br.buddy_id = ? AND br.from_user_id = ?",
            (buddy_id, user["id"]),
        ).fetchone()
        if not row:
            conn.close()
            self._send_json({"error": "No active buddy request found to withdraw."}, status=HTTPStatus.NOT_FOUND)
            return
        conn.execute("DELETE FROM buddy_requests WHERE id = ?", (row["id"],))
        if reason:
            conn.execute(
                "INSERT INTO exit_feedback (context_type, item_name, reason, created_at) VALUES ('buddy_withdraw', ?, ?, ?)",
                (row["activity"], reason, datetime.now().strftime("%Y-%m-%d %H:%M")),
            )
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_respond_buddy_request(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        req_id = int(body.get("request_id", 0))
        decision = "Accepted" if body.get("decision") == "accept" else "Declined"
        conn = db.get_connection()
        row = conn.execute(
            """
            SELECT br.id FROM buddy_requests br
            JOIN buddies b ON b.id = br.buddy_id
            WHERE br.id = ? AND b.owner_user_id = ?
            """,
            (req_id, user["id"]),
        ).fetchone()
        if not row:
            conn.close()
            self._send_json({"error": "Buddy request not found or unauthorized."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("UPDATE buddy_requests SET status = ? WHERE id = ?", (decision, req_id))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "status": decision})

    def _handle_challenge_toggle(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        cid = _safe_int(body.get("id"))
        user_campus = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        row = conn.execute("SELECT * FROM challenges WHERE id = ?", (cid,)).fetchone()
        if not row or _safe_int(row["campus_id"], 1) != user_campus:
            conn.close()
            self._send_json({"error": "Activity not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if row["deleted_by_admin"]:
            conn.close()
            self._send_json({"error": "This activity was removed by an administrator."}, status=HTTPStatus.BAD_REQUEST)
            return
        joined_row = conn.execute(
            "SELECT 1 FROM challenge_joins WHERE user_id = ? AND challenge_id = ?", (user["id"], cid)
        ).fetchone()
        if joined_row:
            conn.execute("DELETE FROM challenge_joins WHERE user_id = ? AND challenge_id = ?", (user["id"], cid))
            conn.execute("UPDATE challenges SET participants_count = MAX(0, participants_count - 1) WHERE id = ?", (cid,))
            joined = False
        else:
            conn.execute("INSERT INTO challenge_joins (user_id, challenge_id) VALUES (?, ?)", (user["id"], cid))
            conn.execute("UPDATE challenges SET participants_count = participants_count + 1 WHERE id = ?", (cid,))
            joined = True
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM challenges WHERE id = ?", (cid,)).fetchone())
        updated["joined"] = joined
        conn.close()
        self._send_json({"challenge": updated})

    def _handle_create_challenge(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        title = (body.get("title") or "").strip()[:100]
        description = (body.get("description") or "").strip()[:240]
        when_text = (body.get("when_text") or "This week • Flexible").strip()[:60]
        if not title or not description:
            self._send_json({"error": "Add a title and short description for the campus activity."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {description} {when_text}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        conn = db.get_connection()
        campus_id = int(user.get("campus_id") or 1)
        cur = conn.execute(
            "INSERT INTO challenges (campus_id, title, description, when_text, participants_count) VALUES (?, ?, ?, ?, 1)",
            (campus_id, title, description, when_text),
        )
        ch_id = int(cur.lastrowid)
        conn.execute("INSERT INTO challenge_joins (user_id, challenge_id) VALUES (?, ?)", (user["id"], ch_id))
        conn.commit()
        created = dict(conn.execute("SELECT * FROM challenges WHERE id = ?", (ch_id,)).fetchone())
        created["joined"] = True
        conn.close()
        self._send_json({"challenge": created})

    def _handle_study_room_join(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        focus_topic = (body.get("focus_topic") or "Quiet study / assignment").strip()[:100]
        try:
            duration_mins = int(body.get("duration_mins") or 25)
        except (TypeError, ValueError):
            duration_mins = 25
        duration_mins = max(10, min(90, duration_mins))
        safety = moderation.check_text_safety(focus_topic)
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        campus_id = int(user.get("campus_id") or 1)
        conn = db.get_connection()
        conn.execute("DELETE FROM study_room_presence WHERE user_id = ?", (user["id"],))
        cur = conn.execute(
            """
            INSERT INTO study_room_presence (campus_id, user_id, display_name, focus_topic, duration_mins, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (campus_id, user["id"], user["display_name"], focus_topic, duration_mins, now_str),
        )
        rid = int(cur.lastrowid)
        conn.commit()
        entry = dict(
            conn.execute(
                "SELECT id, user_id, display_name, focus_topic, duration_mins, created_at FROM study_room_presence WHERE id = ?",
                (rid,),
            ).fetchone()
        )
        entry["is_mine"] = True
        conn.close()
        self._send_json({"entry": entry})

    def _handle_study_room_leave(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        conn = db.get_connection()
        conn.execute("DELETE FROM study_room_presence WHERE user_id = ?", (user["id"],))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    # ---------------- COUNSELLORS & PRIVACY ----------------
    def _handle_counsellor_book(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        counsellor_name = (body.get("counsellor_name") or "").strip()[:120]
        preferred_slot = (body.get("preferred_slot") or "").strip()[:60]
        note = (body.get("note") or "").strip()[:300]
        if not counsellor_name or not preferred_slot:
            self._send_json({"error": "Please select a counsellor slot."}, status=HTTPStatus.BAD_REQUEST)
            return
        if note:
            safety = moderation.check_text_safety(note)
            if not safety["allowed"]:
                self._send_safety_block(safety)
                return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        cid = int(user.get("campus_id") or 1)
        cur = conn.execute(
            "INSERT INTO counsellor_requests (user_id, campus_id, counsellor_name, preferred_slot, note, status, created_at) VALUES (?, ?, ?, ?, ?, 'Demo Request Saved', ?)",
            (user["id"], cid, counsellor_name, preferred_slot, note, now_str),
        )
        rid = int(cur.lastrowid)
        conn.commit()
        booking = dict(conn.execute("SELECT * FROM counsellor_requests WHERE id = ?", (rid,)).fetchone())
        conn.close()
        self._send_json({"booking": booking})

    def _handle_privacy_export(self, user: dict[str, Any]) -> None:
        uid = int(user["id"])
        conn = db.get_connection()
        data = {
            "exported_at": datetime.now().isoformat(),
            "note": "Anonymous Space threads are never linked to your account and are excluded from personal exports.",
            "account": user,
            "mood_checkins": db.rows_to_dicts(conn.execute("SELECT * FROM mood_checkins WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "reflections": db.rows_to_dicts(conn.execute("SELECT * FROM reflections WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "reflection_followups": db.rows_to_dicts(conn.execute("SELECT * FROM reflection_turns WHERE user_id = ? ORDER BY id ASC", (uid,)).fetchall()),
            "counsellor_demo_requests": db.rows_to_dicts(conn.execute("SELECT * FROM counsellor_requests WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
        }
        conn.close()
        self._send_json(data)

    def _handle_privacy_clear(self, user: dict[str, Any], _body: dict[str, Any]) -> None:
        uid = int(user["id"])
        conn = db.get_connection()
        conn.execute("DELETE FROM mood_checkins WHERE user_id = ?", (uid,))
        conn.execute("DELETE FROM reflection_turns WHERE user_id = ?", (uid,))
        conn.execute("DELETE FROM reflections WHERE user_id = ?", (uid,))
        conn.execute("DELETE FROM counsellor_requests WHERE user_id = ?", (uid,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Your private mood history, reflections, and demo requests were deleted."})

    def _handle_delete_account(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        password = (body.get("password") or "").strip()
        confirmed = bool(body.get("confirm_delete"))
        if not confirmed:
            self._send_json(
                {"error": "Please complete final confirmation before deleting your account."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        conn = db.get_connection()
        user_row = conn.execute("SELECT id, password_hash, is_demo FROM users WHERE id = ?", (uid,)).fetchone()
        if not user_row:
            conn.close()
            self._send_json({"error": "Account not found."}, status=HTTPStatus.NOT_FOUND)
            return
        if not user_row["is_demo"]:
            if not password or not db.verify_password(password, user_row["password_hash"]):
                conn.close()
                self._send_json(
                    {"error": "Incorrect password. Account deletion cancelled.", "code": "invalid_password"},
                    status=HTTPStatus.UNAUTHORIZED,
                )
                return

        anon_post_claims = body.get("anon_post_claims") or {}
        anon_reply_claims = body.get("anon_reply_claims") or {}

        # Verify cryptographic claim tokens first for anonymous posts & replies
        if isinstance(anon_post_claims, dict):
            for mid_str, token in anon_post_claims.items():
                if not isinstance(token, str) or not token:
                    continue
                try:
                    mid = int(mid_str)
                except ValueError:
                    continue
                row = conn.execute("SELECT claim_hash FROM anonymous_messages WHERE id = ?", (mid,)).fetchone()
                if row and row["claim_hash"] and hmac.compare_digest(row["claim_hash"], _claim_hash(token)):
                    conn.execute("DELETE FROM anonymous_replies WHERE thread_id = ?", (mid,))
                    conn.execute("DELETE FROM anonymous_reaction_locks WHERE thread_id = ?", (mid,))
                    conn.execute("DELETE FROM anonymous_messages WHERE id = ?", (mid,))

        if isinstance(anon_reply_claims, dict):
            for rid_str, token in anon_reply_claims.items():
                if not isinstance(token, str) or not token:
                    continue
                try:
                    rid = int(rid_str)
                except ValueError:
                    continue
                row = conn.execute("SELECT claim_hash FROM anonymous_replies WHERE id = ?", (rid,)).fetchone()
                if row and row["claim_hash"] and hmac.compare_digest(row["claim_hash"], _claim_hash(token)):
                    conn.execute("DELETE FROM anonymous_replies WHERE id = ?", (rid,))

        db.delete_user_records(conn, uid, keep_primary_demo=True)
        conn.commit()
        conn.close()
        self._send_json(
            {"ok": True, "message": "Your account and all associated personal data were permanently deleted."},
            cookies=["mindspace_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"],
        )

    def _handle_export_personal_data(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        password = (body.get("password") or "").strip()
        conn = db.get_connection()
        user_row = conn.execute(
            "SELECT id, username, email, display_name, role, campus_id, interests, verification_status, created_at, password_hash, is_demo FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
        if not user_row:
            conn.close()
            self._send_json({"error": "Account not found."}, status=HTTPStatus.NOT_FOUND)
            return
        if not user_row["is_demo"]:
            if not password or not db.verify_password(password, user_row["password_hash"]):
                conn.close()
                self._send_json(
                    {"error": "Incorrect password. Personal data export denied.", "code": "invalid_password"},
                    status=HTTPStatus.UNAUTHORIZED,
                )
                return

        profile = dict(user_row)
        profile.pop("password_hash", None)
        export_payload = {
            "exported_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "account": profile,
            "preferences": db.get_user_preferences(conn, uid),
            "mood_checkins": db.rows_to_dicts(conn.execute("SELECT mood, note, created_at FROM mood_checkins WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "private_reflections": db.rows_to_dicts(conn.execute("SELECT * FROM reflections WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "campus_posts": db.rows_to_dicts(conn.execute("SELECT id, circle, title, body, created_at FROM campus_posts WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "campus_replies": db.rows_to_dicts(conn.execute("SELECT id, post_id, body, created_at FROM campus_replies WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "circle_posts": db.rows_to_dicts(conn.execute("SELECT id, circle_name, title, body, created_at FROM circle_posts WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "circle_replies": db.rows_to_dicts(conn.execute("SELECT id, post_id, body, created_at FROM circle_replies WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "feedback_submissions": db.rows_to_dicts(conn.execute("SELECT feedback_uid, recipient_type, priority, subject, description, status, admin_response, created_at, updated_at FROM feedback_items WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "counsellor_requests": db.rows_to_dicts(conn.execute("SELECT counsellor_name, preferred_slot, note, status, created_at FROM counsellor_requests WHERE user_id = ? ORDER BY id DESC", (uid,)).fetchall()),
            "login_activity": db.rows_to_dicts(conn.execute("SELECT event_type, device_label, created_at FROM login_activity WHERE user_id = ? ORDER BY id DESC LIMIT 30", (uid,)).fetchall()),
        }
        conn.execute(
            "INSERT INTO login_activity (user_id, event_type, device_label, created_at) VALUES (?, 'data_export', ?, ?)",
            (uid, self._detect_device_label(), datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "export": export_payload})

    def _handle_update_preferences(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        conn = db.get_connection()
        cur_prefs = db.get_user_preferences(conn, uid)
        theme = body.get("theme", cur_prefs["theme"])
        if theme not in ("light", "dark", "system"):
            theme = "light"
        accent = body.get("accent_color", cur_prefs["accent_color"])
        if accent not in ("terracotta", "sage", "lavender", "ocean", "amber"):
            accent = "terracotta"
        font_size = body.get("font_size", cur_prefs["font_size"])
        if font_size not in ("small", "medium", "large"):
            font_size = "medium"
        layout_density = body.get("layout_density", cur_prefs["layout_density"])
        if layout_density not in ("comfortable", "compact"):
            layout_density = "comfortable"
        acc_vis = body.get("account_visibility", cur_prefs["account_visibility"])
        if acc_vis not in ("campus", "connections", "private"):
            acc_vis = "campus"
        prof_vis = body.get("profile_visibility", cur_prefs["profile_visibility"])
        if prof_vis not in ("campus", "connections", "private"):
            prof_vis = "campus"
        inter_from = body.get("allow_interactions_from", cur_prefs["allow_interactions_from"])
        if inter_from not in ("campus", "buddies", "nobody"):
            inter_from = "campus"
        lang = str(body.get("language", cur_prefs["language"]) or "English")[:32]
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")

        vals = (
            uid,
            theme,
            accent,
            font_size,
            layout_density,
            acc_vis,
            prof_vis,
            1 if body.get("online_status_visible", cur_prefs["online_status_visible"]) else 0,
            1 if body.get("activity_visibility", cur_prefs["activity_visibility"]) else 0,
            inter_from,
            1 if body.get("notification_privacy", cur_prefs["notification_privacy"]) else 0,
            1 if body.get("profile_sharing_enabled", cur_prefs["profile_sharing_enabled"]) else 0,
            1 if body.get("notif_email", cur_prefs["notif_email"]) else 0,
            1 if body.get("notif_in_app", cur_prefs["notif_in_app"]) else 0,
            1 if body.get("notif_college_announcements", cur_prefs["notif_college_announcements"]) else 0,
            1 if body.get("notif_platform_announcements", cur_prefs["notif_platform_announcements"]) else 0,
            1 if body.get("notif_feedback_responses", cur_prefs["notif_feedback_responses"]) else 0,
            1 if body.get("notif_community_activity", cur_prefs["notif_community_activity"]) else 0,
            1,  # Security alerts cannot be silently disabled
            lang,
            1 if body.get("reduced_motion", cur_prefs["reduced_motion"]) else 0,
            1 if body.get("high_contrast", cur_prefs["high_contrast"]) else 0,
            1 if body.get("data_saver", cur_prefs["data_saver"]) else 0,
            now_str,
        )
        conn.execute(
            """
            INSERT INTO user_preferences (
                user_id, theme, accent_color, font_size, layout_density,
                account_visibility, profile_visibility, online_status_visible, activity_visibility,
                allow_interactions_from, notification_privacy, profile_sharing_enabled,
                notif_email, notif_in_app, notif_college_announcements, notif_platform_announcements,
                notif_feedback_responses, notif_community_activity, notif_security_alerts,
                language, reduced_motion, high_contrast, data_saver, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                theme=excluded.theme, accent_color=excluded.accent_color, font_size=excluded.font_size,
                layout_density=excluded.layout_density, account_visibility=excluded.account_visibility,
                profile_visibility=excluded.profile_visibility, online_status_visible=excluded.online_status_visible,
                activity_visibility=excluded.activity_visibility, allow_interactions_from=excluded.allow_interactions_from,
                notification_privacy=excluded.notification_privacy, profile_sharing_enabled=excluded.profile_sharing_enabled,
                notif_email=excluded.notif_email, notif_in_app=excluded.notif_in_app,
                notif_college_announcements=excluded.notif_college_announcements,
                notif_platform_announcements=excluded.notif_platform_announcements,
                notif_feedback_responses=excluded.notif_feedback_responses,
                notif_community_activity=excluded.notif_community_activity,
                notif_security_alerts=1,
                language=excluded.language, reduced_motion=excluded.reduced_motion,
                high_contrast=excluded.high_contrast, data_saver=excluded.data_saver,
                updated_at=excluded.updated_at
            """,
            vals,
        )
        conn.execute("UPDATE users SET low_bandwidth = ? WHERE id = ?", (1 if body.get("data_saver", cur_prefs["data_saver"]) else 0, uid))
        conn.commit()
        updated = db.get_user_preferences(conn, uid)
        conn.close()
        self._send_json({"ok": True, "preferences": updated})

    def _handle_change_password(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        if user.get("is_demo"):
            self._send_json({"error": "Temporary demo accounts cannot change passwords."}, status=HTTPStatus.BAD_REQUEST)
            return
        cur_pwd = (body.get("current_password") or "").strip()
        new_pwd = (body.get("new_password") or "").strip()
        conf_pwd = body.get("confirm_password")
        if len(new_pwd) < 4:
            self._send_json({"error": "New password must be at least 4 characters."}, status=HTTPStatus.BAD_REQUEST)
            return
        if conf_pwd is not None and str(conf_pwd).strip() != new_pwd:
            self._send_json({"error": "New password and confirm password do not match."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT password_hash FROM users WHERE id = ?", (uid,)).fetchone()
        if not row or not db.verify_password(cur_pwd, row["password_hash"]):
            conn.close()
            self._send_json({"error": "Current password is incorrect."}, status=HTTPStatus.UNAUTHORIZED)
            return
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (db.hash_password(new_pwd), uid))
        conn.execute(
            "INSERT INTO login_activity (user_id, event_type, device_label, created_at) VALUES (?, 'password_change', ?, ?)",
            (uid, self._detect_device_label(), datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        if body.get("logout_other_devices", True):
            cur_tok = self._get_session_token() or ""
            conn.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", (uid, cur_tok))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Password updated securely and other devices signed out."})

    def _handle_email_change_request(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        if user.get("is_demo"):
            self._send_json({"error": "Temporary demo accounts cannot change email."}, status=HTTPStatus.BAD_REQUEST)
            return
        cur_pwd = (body.get("current_password") or "").strip()
        new_email = db.normalize_email(body.get("new_email") or "")
        if not new_email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", new_email):
            self._send_json({"error": "Enter a valid new email address."}, status=HTTPStatus.BAD_REQUEST)
            return
        if new_email == db.normalize_email(user.get("email") or ""):
            self._send_json({"error": "New email must be different from your current email."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        u_row = conn.execute("SELECT password_hash, username FROM users WHERE id = ?", (uid,)).fetchone()
        if not u_row or not db.verify_password(cur_pwd, u_row["password_hash"]):
            conn.close()
            self._send_json({"error": "Current password is incorrect.", "code": "invalid_password"}, status=HTTPStatus.UNAUTHORIZED)
            return
        if conn.execute("SELECT id FROM users WHERE LOWER(TRIM(email)) = ? AND id != ?", (new_email, uid)).fetchone():
            conn.close()
            self._send_json({"error": "This email address is already linked to another MindSpace account."}, status=HTTPStatus.CONFLICT)
            return

        now = datetime.now()
        now_str = now.strftime("%Y-%m-%d %H:%M:%S")
        exp_str = (now + timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M:%S")
        otp = f"{secrets.randbelow(900000) + 100000}"
        conn.execute("UPDATE email_change_requests SET used = 1 WHERE user_id = ? AND used = 0", (uid,))
        conn.execute(
            """
            INSERT INTO email_change_requests (user_id, new_email, otp_hash, attempts, expires_at, used, created_at)
            VALUES (?, ?, ?, 0, ?, 0, ?)
            """,
            (uid, new_email, _claim_hash(otp), exp_str, now_str),
        )
        conn.commit()
        conn.close()

        delivery = self._send_otp_email_if_configured(new_email, u_row["username"], otp, purpose="confirm your new MindSpace email address")
        if delivery["delivery"] in ("not_configured", "failed"):
            self._send_json(
                {"error": delivery.get("error") or "Unable to send verification code to the new email.", "code": "email_delivery_unavailable"},
                status=HTTPStatus.SERVICE_UNAVAILABLE,
            )
            return
        self._send_json({"ok": True, "masked_email": self._mask_email(new_email), "message": f"6-digit code sent to {self._mask_email(new_email)}."})

    def _handle_email_change_verify(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        otp = (body.get("otp") or "").strip()
        if not re.match(r"^\d{6}$", otp):
            self._send_json({"error": "Enter the 6-digit verification code sent to your new email."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        req_row = conn.execute(
            "SELECT * FROM email_change_requests WHERE user_id = ? AND used = 0 ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()
        if not req_row:
            conn.close()
            self._send_json({"error": "No active email change request found."}, status=HTTPStatus.BAD_REQUEST)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        if req_row["expires_at"] < now_str:
            conn.execute("UPDATE email_change_requests SET used = 1 WHERE id = ?", (req_row["id"],))
            conn.commit()
            conn.close()
            self._send_json({"error": "Verification code expired. Please start email change again."}, status=HTTPStatus.BAD_REQUEST)
            return
        if int(req_row["attempts"]) >= 5:
            conn.close()
            self._send_json({"error": "Too many incorrect attempts. Request a new code."}, status=HTTPStatus.TOO_MANY_REQUESTS)
            return
        if not secrets.compare_digest(req_row["otp_hash"], _claim_hash(otp)):
            conn.execute("UPDATE email_change_requests SET attempts = attempts + 1 WHERE id = ?", (req_row["id"],))
            conn.commit()
            conn.close()
            self._send_json({"error": "Incorrect verification code."}, status=HTTPStatus.BAD_REQUEST)
            return
        new_email = req_row["new_email"]
        if conn.execute("SELECT id FROM users WHERE LOWER(TRIM(email)) = ? AND id != ?", (new_email, uid)).fetchone():
            conn.close()
            self._send_json({"error": "This email is already in use."}, status=HTTPStatus.CONFLICT)
            return
        conn.execute("UPDATE users SET email = ?, email_verified = 1 WHERE id = ?", (new_email, uid))
        conn.execute("UPDATE email_change_requests SET used = 1 WHERE id = ?", (req_row["id"],))
        conn.execute(
            "INSERT INTO login_activity (user_id, event_type, device_label, created_at) VALUES (?, 'email_change', ?, ?)",
            (uid, self._detect_device_label(), datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "email": new_email, "message": "Email address updated and verified!"})

    def _handle_logout_other_devices(self, user: dict[str, Any], _body: dict[str, Any]) -> None:
        uid = int(user["id"])
        cur_tok = self._get_session_token() or ""
        conn = db.get_connection()
        cur = conn.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", (uid, cur_tok))
        removed = cur.rowcount
        conn.execute(
            "INSERT INTO login_activity (user_id, event_type, device_label, created_at) VALUES (?, 'logout_others', ?, ?)",
            (uid, self._detect_device_label(), datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "removed_sessions": removed, "message": f"Signed out of {removed} other session(s)."})

    # ---------------- FEEDBACK & SUGGESTIONS ----------------
    def _handle_submit_feedback(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        role = (user.get("role") or "student").strip().lower()
        cid = _safe_int(user.get("campus_id"), 1) or 1
        recipient = (body.get("recipient_type") or "").strip().lower()
        if role == "college_admin":
            allowed_recipients = ("platform_admin",)
        elif role == "platform_admin":
            self._send_json({"error": "Platform Administrators manage feedback from the Platform Inbox."}, status=HTTPStatus.BAD_REQUEST)
            return
        else:
            allowed_recipients = ("college_admin", "platform_admin")

        if recipient not in allowed_recipients:
            self._send_json({"error": "You are not permitted to send feedback to that recipient."}, status=HTTPStatus.FORBIDDEN)
            return

        valid_cats = {
            "Bug Report",
            "Feature Request",
            "General Feedback",
            "UI/UX Improvement",
            "Privacy & Security Concern",
            "Complaint",
            "Suggestion",
            "Other",
        }
        raw_cats = body.get("categories") or []
        if isinstance(raw_cats, str):
            raw_cats = [raw_cats]
        cats = [c for c in raw_cats if c in valid_cats][:8]
        if not cats:
            cats = ["General Feedback"]

        priority = (body.get("priority") or "Normal").strip().title()
        if priority not in ("Low", "Normal", "High", "Urgent"):
            priority = "Normal"
        subject = (body.get("subject") or "").strip()[:140]
        description = (body.get("description") or "").strip()[:2000]
        if len(subject) < 3 or len(description) < 5:
            self._send_json({"error": "Enter a short subject and detailed description."}, status=HTTPStatus.BAD_REQUEST)
            return

        safety = moderation.check_text_safety(f"{subject} {description}")
        if not safety["allowed"]:
            self._send_safety_block(safety)
            return

        att_name = (body.get("attachment_name") or "").strip()[:120]
        att_data = (body.get("attachment_data") or "").strip()
        if att_data and (len(att_data) > 150_000 or not re.match(r"^data:(image/(png|jpeg|webp|gif)|text/plain);base64,", att_data, re.IGNORECASE)):
            self._send_json({"error": "Attachment must be a small PNG/JPG/WEBP/TXT file (under 100 KB)."}, status=HTTPStatus.BAD_REQUEST)
            return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        fb_uid = f"FB-{datetime.now().strftime('%y%m')}-{secrets.token_hex(3).upper()}"
        conn = db.get_connection()
        cur = conn.execute(
            """
            INSERT INTO feedback_items (
                feedback_uid, user_id, sender_role, campus_id, recipient_type,
                categories_json, priority, subject, description, attachment_name, attachment_data,
                status, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Submitted', ?, ?)
            """,
            (fb_uid, uid, role, cid, recipient, json.dumps(cats), priority, subject, description, att_name, att_data, now_str, now_str),
        )
        fid = int(cur.lastrowid)
        conn.commit()
        created = dict(conn.execute("SELECT * FROM feedback_items WHERE id = ?", (fid,)).fetchone())
        created["categories"] = cats
        conn.close()
        _notify_realtime(campus_ids=[cid], broadcast_all=(recipient == "platform_admin"), reason="feedback")
        self._send_json({"ok": True, "feedback": created})

    def _handle_admin_feedback_update(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_any_admin(user):
            self._send_json({"error": "Administrator privileges required."}, status=HTTPStatus.FORBIDDEN)
            return
        fid = _safe_int(body.get("feedback_id"))
        status_val = (body.get("status") or "").strip()
        if status_val not in ("Submitted", "Under Review", "In Progress", "Resolved", "Rejected"):
            self._send_json({"error": "Invalid feedback status."}, status=HTTPStatus.BAD_REQUEST)
            return
        response_text = (body.get("admin_response") or "").strip()[:1200]
        if response_text:
            safety = moderation.check_text_safety(response_text)
            if not safety["allowed"]:
                self._send_safety_block(safety)
                return

        conn = db.get_connection()
        row = conn.execute("SELECT * FROM feedback_items WHERE id = ?", (fid,)).fetchone()
        if not row:
            conn.close()
            self._send_json({"error": "Feedback record not found."}, status=HTTPStatus.NOT_FOUND)
            return
        if _is_college_admin(user):
            if row["recipient_type"] != "college_admin" or _safe_int(row["campus_id"], 0) != _safe_int(user.get("campus_id"), 0):
                conn.close()
                self._send_json({"error": "You may only manage student feedback addressed to your college."}, status=HTTPStatus.FORBIDDEN)
                return
        elif _is_platform_admin(user):
            if row["recipient_type"] != "platform_admin":
                conn.close()
                self._send_json({"error": "Platform Administrators only manage feedback addressed to the Platform Admin."}, status=HTTPStatus.FORBIDDEN)
                return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            """
            UPDATE feedback_items
            SET status = ?, admin_response = ?, responded_by = ?, responded_by_name = ?, updated_at = ?
            WHERE id = ?
            """,
            (status_val, response_text or row["admin_response"], user["id"], user["display_name"], now_str, fid),
        )
        conn.commit()
        conn.close()
        _notify_realtime(user_ids=[int(row["user_id"])], campus_ids=[int(row["campus_id"])], reason="feedback_reply")
        self._send_json({"ok": True, "status": status_val, "updated_at": now_str})

    # ---------------- EVENTS & CAMPUS ROLES ----------------
    def _handle_event_rsvp(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not self._require_approved_member(user):
            return
        event_id = _safe_int(body.get("event_id"))
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        ev = conn.execute("SELECT id, campus_id FROM campus_events WHERE id = ?", (event_id,)).fetchone()
        if not ev or _safe_int(ev["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Event not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        exists = conn.execute(
            "SELECT 1 FROM campus_event_rsvps WHERE event_id = ? AND user_id = ?", (event_id, user["id"])
        ).fetchone()
        if exists:
            conn.execute("DELETE FROM campus_event_rsvps WHERE event_id = ? AND user_id = ?", (event_id, user["id"]))
            my_rsvp = False
        else:
            conn.execute(
                "INSERT INTO campus_event_rsvps (event_id, user_id, created_at) VALUES (?, ?, ?)",
                (event_id, user["id"], datetime.now().strftime("%Y-%m-%d %H:%M")),
            )
            my_rsvp = True
        conn.commit()
        cnt = conn.execute("SELECT COUNT(*) FROM campus_event_rsvps WHERE event_id = ?", (event_id,)).fetchone()[0]
        conn.close()
        self._send_json({"ok": True, "event_id": event_id, "my_rsvp": my_rsvp, "rsvp_count": int(cnt)})

    # ---------------- COLLEGE ADMIN CONSOLE ----------------
    def _require_college_admin_campus(self, user: dict[str, Any], require_approved: bool = True) -> tuple[sqlite3.Connection, int] | None:
        if not _is_college_admin(user):
            self._send_json({"error": "College Administrator role required for this action."}, status=HTTPStatus.FORBIDDEN)
            return None
        cid = _safe_int(user.get("campus_id"), 0)
        if not cid:
            self._send_json({"error": "No campus attached to administrator account."}, status=HTTPStatus.BAD_REQUEST)
            return None
        conn = db.get_connection()
        c_row = conn.execute("SELECT id, status FROM campuses WHERE id = ?", (cid,)).fetchone()
        if not c_row:
            conn.close()
            self._send_json({"error": "Institution record not found."}, status=HTTPStatus.NOT_FOUND)
            return None
        if require_approved and c_row["status"] != "approved":
            conn.close()
            self._send_json(
                {"error": f"Your institution status is '{c_row['status']}'. Publishing unlocks once a Platform Admin approves verification."},
                status=HTTPStatus.FORBIDDEN,
            )
            return None
        return conn, cid

    def _handle_ca_create_announcement(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if _is_platform_admin(user) and body.get("is_platform_wide"):
            conn = db.get_connection()
            cid = 1
        else:
            ctx = self._require_college_admin_campus(user, require_approved=True)
            if not ctx:
                return
            conn, cid = ctx
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:1000]
        category = (body.get("category") or "Announcement").strip()[:40]
        if category not in ("Announcement", "Wellbeing Update", "Workshop", "Support Notice"):
            category = "Announcement"
        priority = (body.get("priority") or "Normal").strip().title()
        if priority not in ("Normal", "Important", "Urgent"):
            priority = "Normal"
        is_pinned = 1 if body.get("is_pinned", False) else 0
        is_platform_wide = 1 if (_is_platform_admin(user) and body.get("is_platform_wide")) else 0
        if not title or not content:
            conn.close()
            self._send_json({"error": "Enter both announcement title and details."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            conn.close()
            self._send_safety_block(safety)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = conn.execute(
            """
            INSERT INTO campus_announcements (campus_id, author_user_id, author_name, category, title, body, is_pinned, priority, is_platform_wide, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, user["id"], user["display_name"], category, title, content, is_pinned, priority, is_platform_wide, now_str, now_str),
        )
        aid = int(cur.lastrowid)
        conn.commit()
        created = dict(conn.execute("SELECT * FROM campus_announcements WHERE id = ?", (aid,)).fetchone())
        conn.close()
        _notify_realtime(campus_ids=[cid], broadcast_all=bool(is_platform_wide), reason="announcement")
        self._send_json({"ok": True, "announcement": created})

    def _handle_ca_update_announcement(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_any_admin(user):
            self._send_json({"error": "Administrator privileges required."}, status=HTTPStatus.FORBIDDEN)
            return
        aid = _safe_int(body.get("id"))
        conn = db.get_connection()
        row = conn.execute("SELECT * FROM campus_announcements WHERE id = ?", (aid,)).fetchone()
        if not row:
            conn.close()
            self._send_json({"error": "Announcement not found."}, status=HTTPStatus.NOT_FOUND)
            return
        if _is_college_admin(user) and (_safe_int(row["campus_id"], 0) != _safe_int(user.get("campus_id"), 0) or row["is_platform_wide"]):
            conn.close()
            self._send_json({"error": "Cross-campus announcement edit denied."}, status=HTTPStatus.FORBIDDEN)
            return
        title = (body.get("title") or row["title"]).strip()[:120]
        content = (body.get("body") or row["body"]).strip()[:1000]
        priority = (body.get("priority") or row["priority"] or "Normal").strip().title()
        if priority not in ("Normal", "Important", "Urgent"):
            priority = "Normal"
        is_pinned = 1 if body.get("is_pinned", row["is_pinned"]) else 0
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            conn.close()
            self._send_safety_block(safety)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            "UPDATE campus_announcements SET title = ?, body = ?, priority = ?, is_pinned = ?, updated_at = ? WHERE id = ?",
            (title, content, priority, is_pinned, now_str, aid),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True})

    def _handle_mark_announcement_read(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        uid = int(user["id"])
        cid = _safe_int(user.get("campus_id"), 1) or 1
        aid = _safe_int(body.get("announcement_id"), 0)
        mark_all = bool(body.get("mark_all"))
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        if mark_all:
            rows = conn.execute(
                "SELECT id FROM campus_announcements WHERE campus_id = ? OR is_platform_wide = 1",
                (cid,),
            ).fetchall()
            for r in rows:
                conn.execute(
                    "INSERT OR IGNORE INTO announcement_reads (announcement_id, user_id, read_at) VALUES (?, ?, ?)",
                    (int(r["id"]), uid, now_str),
                )
        elif aid > 0:
            row = conn.execute(
                "SELECT id FROM campus_announcements WHERE id = ? AND (campus_id = ? OR is_platform_wide = 1)",
                (aid, cid),
            ).fetchone()
            if not row:
                conn.close()
                self._send_json({"error": "Announcement not accessible."}, status=HTTPStatus.FORBIDDEN)
                return
            conn.execute(
                "INSERT OR IGNORE INTO announcement_reads (announcement_id, user_id, read_at) VALUES (?, ?, ?)",
                (aid, uid, now_str),
            )
        conn.commit()
        conn.close()
        self._send_json({"ok": True})

    def _handle_ca_delete_announcement(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        ctx = self._require_college_admin_campus(user, require_approved=False)
        if not ctx:
            return
        conn, cid = ctx
        aid = _safe_int(body.get("id"))
        row = conn.execute("SELECT id, campus_id FROM campus_announcements WHERE id = ?", (aid,)).fetchone()
        if not row or _safe_int(row["campus_id"]) != cid:
            conn.close()
            self._send_json({"error": "Announcement not found inside your college space."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM campus_announcements WHERE id = ? AND campus_id = ?", (aid, cid))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_ca_create_event(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        ctx = self._require_college_admin_campus(user, require_approved=True)
        if not ctx:
            return
        conn, cid = ctx
        title = (body.get("title") or "").strip()[:120]
        category = (body.get("category") or "Student Event").strip()[:40]
        event_date = (body.get("event_date") or "This week • 5:00 PM").strip()[:60]
        location = (body.get("location") or "Campus Commons").strip()[:80]
        description = (body.get("description") or "").strip()[:400]
        if not title or not description:
            conn.close()
            self._send_json({"error": "Provide a title and description for the campus event."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {description}")
        if not safety["allowed"]:
            conn.close()
            self._send_safety_block(safety)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cur = conn.execute(
            """
            INSERT INTO campus_events (campus_id, creator_user_id, creator_name, title, category, event_date, location, description, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (cid, user["id"], user["display_name"], title, category, event_date, location, description, now_str),
        )
        eid = int(cur.lastrowid)
        conn.commit()
        created = dict(conn.execute("SELECT * FROM campus_events WHERE id = ?", (eid,)).fetchone())
        created["rsvp_count"] = 0
        created["my_rsvp"] = False
        conn.close()
        self._send_json({"ok": True, "event": created})

    def _handle_ca_delete_event(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        ctx = self._require_college_admin_campus(user, require_approved=False)
        if not ctx:
            return
        conn, cid = ctx
        eid = _safe_int(body.get("id"))
        row = conn.execute("SELECT id, campus_id FROM campus_events WHERE id = ?", (eid,)).fetchone()
        if not row or _safe_int(row["campus_id"]) != cid:
            conn.close()
            self._send_json({"error": "Event not found inside your college space."}, status=HTTPStatus.FORBIDDEN)
            return
        conn.execute("DELETE FROM campus_event_rsvps WHERE event_id = ?", (eid,))
        conn.execute("DELETE FROM campus_events WHERE id = ? AND campus_id = ?", (eid, cid))
        conn.commit()
        conn.close()
        self._send_json({"ok": True})


    def _handle_ca_update_profile(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        ctx = self._require_college_admin_campus(user, require_approved=False)
        if not ctx:
            return
        conn, cid = ctx
        website = (body.get("website") or "").strip()[:180]
        if website and not re.match(r"^https?://", website, re.IGNORECASE):
            website = f"https://{website}"
        description = (body.get("description") or "").strip()[:400]
        support_email = db.normalize_email(body.get("support_email") or "")
        support_hours = (body.get("support_hours") or "Mon-Fri 10:00 AM - 5:00 PM").strip()[:80]
        support_location = (body.get("support_location") or "Student Wellness Office").strip()[:100]
        city = (body.get("city") or "").strip()[:50]
        logo_url = _sanitize_logo_url(body.get("logo_url") or "")
        if "logo_url" in body and body.get("logo_url") == "":
            pass
        elif "logo_url" in body and not logo_url and body.get("logo_url"):
            conn.close()
            self._send_json({"error": "Logo must be an https:// image URL or a small uploaded PNG/JPG/SVG image."}, status=HTTPStatus.BAD_REQUEST)
            return

        current = conn.execute("SELECT * FROM campuses WHERE id = ?", (cid,)).fetchone()
        next_logo = logo_url if "logo_url" in body else current["logo_url"]
        conn.execute(
            """
            UPDATE campuses
            SET website = ?, description = ?, support_email = ?, support_hours = ?,
                support_location = ?, city = ?, logo_url = ?
            WHERE id = ?
            """,
            (
                website or current["website"],
                description or current["description"],
                support_email or current["support_email"],
                support_hours or current["support_hours"],
                support_location or current["support_location"],
                city or current["city"],
                next_logo,
                cid,
            ),
        )
        conn.commit()
        updated = dict(conn.execute("SELECT * FROM campuses WHERE id = ?", (cid,)).fetchone())
        conn.close()
        self._send_json({"ok": True, "campus": updated})

    def _handle_ca_moderate_report(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        ctx = self._require_college_admin_campus(user, require_approved=False)
        if not ctx:
            return
        conn, cid = ctx
        report_id = _safe_int(body.get("report_id"))
        action = (body.get("action") or "dismiss").strip().lower()
        note = (body.get("note") or "").strip()[:180]
        rep = conn.execute("SELECT * FROM moderation_reports WHERE id = ?", (report_id,)).fetchone()
        if not rep:
            conn.close()
            self._send_json({"error": "Report not found."}, status=HTTPStatus.NOT_FOUND)
            return
        if _safe_int(rep["campus_id"]) != cid:
            conn.close()
            self._send_json({"error": "Cross-campus moderation blocked: you may only moderate reports from your own institution."}, status=HTTPStatus.FORBIDDEN)
            return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        ctype = rep["content_type"]
        content_id = _safe_int(rep["content_id"])
        table_map = {
            "campus_post": "campus_posts",
            "anonymous_message": "anonymous_messages",
            "circle_post": "circle_posts",
        }
        target_table = table_map.get(ctype)
        if action == "hide":
            if target_table:
                conn.execute(f"UPDATE {target_table} SET reports_count = 99 WHERE id = ? AND campus_id = ?", (content_id, cid))
            new_status = "resolved_hidden"
        else:
            if target_table:
                conn.execute(f"UPDATE {target_table} SET reports_count = 0 WHERE id = ? AND campus_id = ?", (content_id, cid))
            new_status = "dismissed"

        conn.execute(
            "UPDATE moderation_reports SET status = ?, resolved_by = ?, resolution_note = ?, resolved_at = ? WHERE id = ?",
            (new_status, user["id"], note, now_str, report_id),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "status": new_status})

    def _handle_ca_update_member(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        ctx = self._require_college_admin_campus(user, require_approved=False)
        if not ctx:
            return
        conn, cid = ctx
        target_uid = _safe_int(body.get("user_id"))
        action = (body.get("action") or "verify").strip().lower()
        target = conn.execute(
            "SELECT id, email, campus_id, role, requested_role, verification_status, is_demo FROM users WHERE id = ?",
            (target_uid,),
        ).fetchone()
        if not target or target["is_demo"]:
            conn.close()
            self._send_json({"error": "Member not found."}, status=HTTPStatus.NOT_FOUND)
            return
        if _safe_int(target["campus_id"]) != cid:
            conn.close()
            self._send_json({"error": "Cross-campus access denied: this user belongs to another institution."}, status=HTTPStatus.FORBIDDEN)
            return
        if target["role"] == "platform_admin":
            conn.close()
            self._send_json({"error": "Cannot modify platform administrator role."}, status=HTTPStatus.FORBIDDEN)
            return
        campus_row = conn.execute("SELECT admin_contact_email FROM campuses WHERE id = ?", (cid,)).fetchone()
        if campus_row and db.normalize_email(target["email"]) == db.normalize_email(campus_row["admin_contact_email"]) and action in ("decline", "set_student", "approve_coordinator", "set_wellness"):
            conn.close()
            self._send_json(
                {"error": "Cannot demote or decline the institution's registered administrator contact."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        if action == "verify":
            conn.execute("UPDATE users SET verification_status = 'verified' WHERE id = ? AND campus_id = ?", (target_uid, cid))
        elif action == "decline":
            if target_uid == int(user["id"]):
                conn.close()
                self._send_json({"error": "Cannot decline your own active admin account."}, status=HTTPStatus.BAD_REQUEST)
                return
            conn.execute("UPDATE users SET verification_status = 'rejected' WHERE id = ? AND campus_id = ?", (target_uid, cid))
        elif action == "approve_coordinator":
            new_role = target["requested_role"] if target["requested_role"] in ("club_lead", "wellness_team") else "club_lead"
            conn.execute(
                "UPDATE users SET role = ?, requested_role = '', verification_status = 'verified' WHERE id = ? AND campus_id = ?",
                (new_role, target_uid, cid),
            )
        elif action == "set_wellness":
            conn.execute(
                "UPDATE users SET role = 'wellness_team', requested_role = '', verification_status = 'verified' WHERE id = ? AND campus_id = ?",
                (target_uid, cid),
            )
        elif action == "set_student":
            if target_uid == int(user["id"]):
                conn.close()
                self._send_json({"error": "Cannot demote your own active admin session."}, status=HTTPStatus.BAD_REQUEST)
                return
            conn.execute("UPDATE users SET role = 'student', requested_role = '' WHERE id = ? AND campus_id = ?", (target_uid, cid))
        conn.commit()
        conn.close()
        _notify_realtime(user_ids=[target_uid], campus_ids=[cid], reason="member_status")
        self._send_json({"ok": True, "action": action})

    # ---------------- ADMIN FULL EDIT & SOFT-DELETE WITH REASON ----------------
    def _resolve_admin_content_row(
        self, conn: sqlite3.Connection, content_type: str, content_id: int
    ) -> tuple[str, int, dict[str, Any]] | None:
        ctype = content_type.strip().lower()
        if ctype == "campus_post":
            row = conn.execute("SELECT * FROM campus_posts WHERE id = ?", (content_id,)).fetchone()
            return ("campus_posts", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "campus_reply":
            row = conn.execute(
                """
                SELECT cr.*, cp.campus_id AS parent_campus_id
                FROM campus_replies cr JOIN campus_posts cp ON cp.id = cr.post_id
                WHERE cr.id = ?
                """,
                (content_id,),
            ).fetchone()
            return ("campus_replies", _safe_int(row["parent_campus_id"], 0), dict(row)) if row else None
        if ctype == "anonymous_message":
            row = conn.execute("SELECT * FROM anonymous_messages WHERE id = ?", (content_id,)).fetchone()
            return ("anonymous_messages", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "anonymous_reply":
            row = conn.execute(
                """
                SELECT ar.*, am.campus_id AS parent_campus_id
                FROM anonymous_replies ar JOIN anonymous_messages am ON am.id = ar.thread_id
                WHERE ar.id = ?
                """,
                (content_id,),
            ).fetchone()
            return ("anonymous_replies", _safe_int(row["parent_campus_id"], 0), dict(row)) if row else None
        if ctype == "circle_post":
            row = conn.execute("SELECT * FROM circle_posts WHERE id = ?", (content_id,)).fetchone()
            return ("circle_posts", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "circle_reply":
            row = conn.execute(
                """
                SELECT cr.*, cp.campus_id AS parent_campus_id
                FROM circle_replies cr JOIN circle_posts cp ON cp.id = cr.post_id
                WHERE cr.id = ?
                """,
                (content_id,),
            ).fetchone()
            return ("circle_replies", _safe_int(row["parent_campus_id"], 0), dict(row)) if row else None
        if ctype in ("challenge", "activity"):
            row = conn.execute("SELECT * FROM challenges WHERE id = ?", (content_id,)).fetchone()
            return ("challenges", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "buddy":
            row = conn.execute("SELECT * FROM buddies WHERE id = ?", (content_id,)).fetchone()
            return ("buddies", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "campus_announcement":
            row = conn.execute("SELECT * FROM campus_announcements WHERE id = ?", (content_id,)).fetchone()
            return ("campus_announcements", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "campus_event":
            row = conn.execute("SELECT * FROM campus_events WHERE id = ?", (content_id,)).fetchone()
            return ("campus_events", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype in ("circle_meta", "circle"):
            row = conn.execute("SELECT * FROM circles WHERE id = ?", (content_id,)).fetchone()
            return ("circles", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "counsellor":
            row = conn.execute("SELECT * FROM campus_counsellors WHERE id = ?", (content_id,)).fetchone()
            return ("campus_counsellors", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        if ctype == "helpline":
            row = conn.execute("SELECT * FROM campus_helplines WHERE id = ?", (content_id,)).fetchone()
            return ("campus_helplines", _safe_int(row["campus_id"], 0), dict(row)) if row else None
        return None

    def _handle_admin_content_edit(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_any_admin(user):
            self._send_json({"error": "Administrator privileges required for this action."}, status=HTTPStatus.FORBIDDEN)
            return
        ctype = (body.get("content_type") or "").strip().lower()
        cid_item = _safe_int(body.get("content_id"))
        conn = db.get_connection()
        resolved = self._resolve_admin_content_row(conn, ctype, cid_item)
        if not resolved:
            conn.close()
            self._send_json({"error": "Target item not found."}, status=HTTPStatus.NOT_FOUND)
            return
        table, item_campus_id, row_dict = resolved
        if _is_college_admin(user) and item_campus_id != _safe_int(user.get("campus_id"), 0):
            conn.close()
            self._send_json(
                {"error": "Cross-campus moderation blocked: you may only edit items in your own institution."},
                status=HTTPStatus.FORBIDDEN,
            )
            return
        if row_dict.get("deleted_by_admin"):
            conn.close()
            self._send_json({"error": "Deleted items cannot be edited."}, status=HTTPStatus.BAD_REQUEST)
            return

        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or body.get("message") or body.get("description") or "").strip()[:900]
        extra = (body.get("extra") or body.get("when_text") or body.get("availability") or "").strip()[:120]
        combined_text = f"{title} {content} {extra}".strip()
        if not combined_text:
            conn.close()
            self._send_json({"error": "Edited content cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(combined_text)
        if not safety["allowed"]:
            conn.close()
            self._send_safety_block(safety)
            return

        if table in ("campus_posts", "circle_posts", "campus_announcements"):
            new_title = title or row_dict.get("title", "")
            conn.execute(
                f"UPDATE {table} SET title = ?, body = ?"
                + (", edited_by_admin = 1" if table in ("campus_posts", "circle_posts") else "")
                + " WHERE id = ?",
                (new_title, content, cid_item),
            )
        elif table in ("campus_replies", "anonymous_replies", "circle_replies"):
            if not content:
                conn.close()
                self._send_json({"error": "Reply body cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
                return
            conn.execute(f"UPDATE {table} SET body = ?, edited_by_admin = 1 WHERE id = ?", (content, cid_item))
        elif table == "anonymous_messages":
            if not content:
                conn.close()
                self._send_json({"error": "Message cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
                return
            new_topic = title[:60] if title else row_dict.get("topic", "Everyday Struggles")
            conn.execute(
                "UPDATE anonymous_messages SET topic = ?, message = ?, edited_by_admin = 1 WHERE id = ?",
                (new_topic, content, cid_item),
            )
        elif table == "challenges":
            new_title = title or row_dict.get("title", "")
            new_desc = content or row_dict.get("description", "")
            new_when = extra[:60] if extra else row_dict.get("when_text", "This week • Flexible")
            conn.execute(
                "UPDATE challenges SET title = ?, description = ?, when_text = ?, edited_by_admin = 1 WHERE id = ?",
                (new_title, new_desc, new_when, cid_item),
            )
        elif table == "buddies":
            new_act = title[:60] if title else row_dict.get("activity", "Campus Buddy")
            new_avail = extra[:60] if extra else row_dict.get("availability", "")
            new_bio = content[:240] or row_dict.get("bio", "")
            conn.execute(
                "UPDATE buddies SET activity = ?, availability = ?, bio = ?, edited_by_admin = 1 WHERE id = ?",
                (new_act, new_avail, new_bio, cid_item),
            )
        elif table == "campus_events":
            new_title = title or row_dict.get("title", "")
            new_desc = content or row_dict.get("description", "")
            new_date = extra[:60] if extra else row_dict.get("event_date", "")
            conn.execute(
                "UPDATE campus_events SET title = ?, description = ?, event_date = ? WHERE id = ?",
                (new_title, new_desc, new_date, cid_item),
            )
        elif table == "circles":
            old_name = row_dict.get("name", "")
            new_name = (title or old_name)[:80]
            new_desc = (content or row_dict.get("description", ""))[:260]
            conn.execute(
                "UPDATE circles SET name = ?, description = ?, edited_by_admin = 1 WHERE id = ?",
                (new_name, new_desc, cid_item),
            )
            if new_name != old_name:
                conn.execute(
                    "UPDATE circle_memberships SET circle_name = ? WHERE campus_id = ? AND circle_name = ?",
                    (new_name, item_campus_id, old_name),
                )
                conn.execute(
                    "UPDATE circle_posts SET circle_name = ? WHERE campus_id = ? AND circle_name = ?",
                    (new_name, item_campus_id, old_name),
                )
        elif table == "campus_counsellors":
            new_name = (title or row_dict.get("name", ""))[:100]
            new_focus = (content or row_dict.get("focus", ""))[:300]
            if extra:
                slots_list = [s.strip()[:60] for s in extra.split(",") if s.strip()]
                new_slots_json = json.dumps(slots_list or ["Mon 11:00 AM"])
            else:
                new_slots_json = row_dict.get("slots_json", '["Mon 11:00 AM"]')
            conn.execute(
                "UPDATE campus_counsellors SET name = ?, focus = ?, slots_json = ?, is_placeholder = 0, edited_by_admin = 1 WHERE id = ?",
                (new_name, new_focus, new_slots_json, cid_item),
            )
        elif table == "campus_helplines":
            new_name = (title or row_dict.get("name", ""))[:120]
            new_contact = (extra or row_dict.get("contact", ""))[:120]
            new_note = (content or row_dict.get("note", ""))[:300]
            conn.execute(
                "UPDATE campus_helplines SET name = ?, contact = ?, note = ?, is_verified = 1, edited_by_admin = 1 WHERE id = ?",
                (new_name, new_contact, new_note, cid_item),
            )

        conn.commit()
        conn.close()
        self._send_json({"ok": True})

    def _handle_admin_content_delete(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_any_admin(user):
            self._send_json({"error": "Administrator privileges required for this action."}, status=HTTPStatus.FORBIDDEN)
            return
        ctype = (body.get("content_type") or "").strip().lower()
        cid_item = _safe_int(body.get("content_id"))
        reason = (body.get("reason") or "").strip()[:240]
        if len(reason) < 3:
            self._send_json(
                {"error": "Please select a violation option or type a clear reason before deleting."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return

        conn = db.get_connection()
        resolved = self._resolve_admin_content_row(conn, ctype, cid_item)
        if not resolved:
            conn.close()
            self._send_json({"error": "Target item not found."}, status=HTTPStatus.NOT_FOUND)
            return
        table, item_campus_id, _row_dict = resolved
        if _is_college_admin(user) and item_campus_id != _safe_int(user.get("campus_id"), 0):
            conn.close()
            self._send_json(
                {"error": "Cross-campus moderation blocked: you may only delete items in your own institution."},
                status=HTTPStatus.FORBIDDEN,
            )
            return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        role_label = "Platform Admin" if _is_platform_admin(user) else "Admin"
        if table in ("campus_announcements", "campus_events"):
            conn.execute(f"DELETE FROM {table} WHERE id = ?", (cid_item,))
        elif table in ("campus_posts", "circle_posts"):
            conn.execute(
                f"""
                UPDATE {table}
                SET title = '', body = '', deleted_by_admin = 1, deletion_reason = ?, deleted_at = ?, deleted_by_role = ?
                WHERE id = ?
                """,
                (reason, now_str, role_label, cid_item),
            )
        elif table in ("campus_replies", "anonymous_replies", "circle_replies"):
            conn.execute(
                f"""
                UPDATE {table}
                SET body = '', deleted_by_admin = 1, deletion_reason = ?, deleted_at = ?, deleted_by_role = ?
                WHERE id = ?
                """,
                (reason, now_str, role_label, cid_item),
            )
        elif table == "anonymous_messages":
            conn.execute(
                """
                UPDATE anonymous_messages
                SET message = '', deleted_by_admin = 1, deletion_reason = ?, deleted_at = ?, deleted_by_role = ?
                WHERE id = ?
                """,
                (reason, now_str, role_label, cid_item),
            )
        elif table == "challenges":
            conn.execute(
                """
                UPDATE challenges
                SET title = '', description = '', when_text = '', deleted_by_admin = 1, deletion_reason = ?, deleted_at = ?, deleted_by_role = ?
                WHERE id = ?
                """,
                (reason, now_str, role_label, cid_item),
            )
        elif table == "buddies":
            conn.execute(
                """
                UPDATE buddies
                SET activity = 'Buddy listing', availability = '', bio = '', deleted_by_admin = 1, deletion_reason = ?, deleted_at = ?, deleted_by_role = ?
                WHERE id = ?
                """,
                (reason, now_str, role_label, cid_item),
            )
        elif table in ("circles", "campus_counsellors", "campus_helplines"):
            conn.execute(
                f"""
                UPDATE {table}
                SET deleted_by_admin = 1, deletion_reason = ?, deleted_at = ?, deleted_by_role = ?
                WHERE id = ?
                """,
                (reason, now_str, role_label, cid_item),
            )

        norm_report_type = {"activity": "challenge"}.get(ctype, ctype)
        conn.execute(
            """
            UPDATE moderation_reports
            SET status = 'resolved_hidden', resolved_by = ?, resolution_note = ?, resolved_at = ?
            WHERE content_type = ? AND content_id = ? AND status = 'pending'
            """,
            (user["id"], f"Deleted by {role_label}: {reason}"[:180], now_str, norm_report_type, cid_item),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "deleted_by_role": role_label, "deletion_reason": reason, "deleted_at": now_str})


    # ---------------- PLATFORM ADMIN CONSOLE ----------------
    def _handle_pa_college_decision(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_platform_admin(user):
            self._send_json({"error": "Platform Administrator privileges required."}, status=HTTPStatus.FORBIDDEN)
            return
        target_cid = _safe_int(body.get("campus_id"))
        decision = (body.get("decision") or "").strip().lower()
        note = (body.get("note") or "").strip()[:240]
        if decision not in ("approved", "rejected", "suspended", "pending_verification"):
            self._send_json({"error": "Invalid institutional status decision."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT id, name FROM campuses WHERE id = ?", (target_cid,)).fetchone()
        if not row:
            conn.close()
            self._send_json({"error": "Institution not found."}, status=HTTPStatus.NOT_FOUND)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            """
            UPDATE campuses
            SET status = ?, verification_note = ?, verified_at = CASE WHEN ? = 'approved' THEN ? ELSE verified_at END
            WHERE id = ?
            """,
            (decision, note or f"Updated by Platform Admin ({decision})", decision, now_str, target_cid),
        )
        if decision == "approved":
            conn.execute(
                "UPDATE users SET verification_status = 'verified' WHERE campus_id = ? AND role = 'college_admin'",
                (target_cid,),
            )
            db.ensure_campus_defaults(conn, target_cid)
        conn.commit()
        conn.close()
        _notify_realtime(campus_ids=[target_cid], broadcast_all=True, reason="college_decision")
        self._send_json({"ok": True, "campus_id": target_cid, "status": decision})

    def _handle_pa_moderate_report(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_platform_admin(user):
            self._send_json({"error": "Platform Administrator privileges required."}, status=HTTPStatus.FORBIDDEN)
            return
        report_id = _safe_int(body.get("report_id"))
        action = (body.get("action") or "dismiss").strip().lower()
        note = (body.get("note") or "Reviewed by Platform Admin").strip()[:180]
        conn = db.get_connection()
        rep = conn.execute("SELECT * FROM moderation_reports WHERE id = ?", (report_id,)).fetchone()
        if not rep:
            conn.close()
            self._send_json({"error": "Report not found."}, status=HTTPStatus.NOT_FOUND)
            return
        table_map = {
            "campus_post": "campus_posts",
            "anonymous_message": "anonymous_messages",
            "circle_post": "circle_posts",
        }
        target_table = table_map.get(rep["content_type"])
        if action == "hide":
            if target_table:
                conn.execute(f"UPDATE {target_table} SET reports_count = 99 WHERE id = ?", (rep["content_id"],))
            new_status = "resolved_hidden"
        else:
            if target_table:
                conn.execute(f"UPDATE {target_table} SET reports_count = 0 WHERE id = ?", (rep["content_id"],))
            new_status = "dismissed"
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn.execute(
            "UPDATE moderation_reports SET status = ?, resolved_by = ?, resolution_note = ?, resolved_at = ? WHERE id = ?",
            (new_status, user["id"], note, now_str, report_id),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "status": new_status})

    def _handle_pa_update_settings(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_platform_admin(user):
            self._send_json({"error": "Platform Administrator privileges required."}, status=HTTPStatus.FORBIDDEN)
            return
        allowed_keys = ("require_college_approval", "allow_open_student_signup", "crisis_helpline_banner", "max_demo_hours")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        conn = db.get_connection()
        for k in allowed_keys:
            if k in body:
                val = str(body[k]).strip()[:200]
                conn.execute(
                    """
                    INSERT INTO platform_settings (key, value, updated_at) VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                    """,
                    (k, val, now_str),
                )
        conn.commit()
        conn.close()
        self._send_json({"ok": True})



    def _handle_pa_ai_config(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        if not _is_platform_admin(user):
            self._send_json({"error": "Platform Administrator privileges required."}, status=HTTPStatus.FORBIDDEN)
            return
        provider = (body.get("provider") or "gemini").strip().lower()
        api_key = (body.get("api_key") or "").strip()
        model = (body.get("model") or "").strip()[:80]
        ok, msg = moderation.save_ai_config_local(provider, api_key, model)
        if not ok:
            self._send_json({"error": msg}, status=HTTPStatus.BAD_REQUEST)
            return
        self._send_json({"ok": True, "message": msg, "ai_status": moderation.get_ai_status()})

    def _handle_pa_ai_test(self, user: dict[str, Any], _body: dict[str, Any]) -> None:
        if not _is_platform_admin(user):
            self._send_json({"error": "Platform Administrator privileges required."}, status=HTTPStatus.FORBIDDEN)
            return
        res = moderation.test_live_ai_connection()
        if not res["ok"]:
            self._send_json(res, status=HTTPStatus.BAD_REQUEST)
            return
        self._send_json(res)


def main() -> None:
    db.init_db()
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("127.0.0.1", port), MindSpaceHandler)
    print(f"MindSpace running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
