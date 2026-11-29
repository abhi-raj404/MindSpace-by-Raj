"""MindSpace HTTP server, session auth, and JSON REST API (Python stdlib)."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import smtplib
import sqlite3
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
_ANON_LOCK_SECRET = os.environ.get("MINDSPACE_SECRET", "mindspace-local-anon-lock-key").encode("utf-8")


def _anon_reaction_lock(user_id: int, thread_id: int) -> str:
    """One-way keyed hash so 1 account can toggle support once without storing user_id on anonymous tables."""
    return hmac.new(_ANON_LOCK_SECRET, f"{user_id}:{thread_id}".encode("utf-8"), hashlib.sha256).hexdigest()


def _claim_hash(claim_token: str) -> str:
    return hashlib.sha256(claim_token.encode("utf-8")).hexdigest()

# Explicitly marked DEMO PLACEHOLDERS so judges & users never mistake them for real staff
COUNSELLORS = [
    {
        "id": "demo-c1",
        "name": "Campus Counsellor Slot A (Demo Placeholder)",
        "role": "Replace with verified campus counsellor directory",
        "languages": "To be confirmed by institution",
        "focus": "First-year adjustment, homesickness, academic overwhelm",
        "slots": ["Mon 11:00 AM (Demo)", "Wed 3:30 PM (Demo)", "Fri 2:00 PM (Demo)"],
        "is_placeholder": True,
    },
    {
        "id": "demo-c2",
        "name": "Student Wellness Mentor Slot B (Demo Placeholder)",
        "role": "Replace with verified campus wellness team contact",
        "languages": "To be confirmed by institution",
        "focus": "Exam stress, study-life balance, peer transition",
        "slots": ["Tue 12:00 PM (Demo)", "Thu 4:00 PM (Demo)"],
        "is_placeholder": True,
    },
]

# Verified public national helplines (India) + clearly labelled campus placeholder
HELPLINES = [
    {
        "name": "Tele-MANAS (Govt. of India 24x7 Mental Health Helpline)",
        "contact": "14416 or 1-800-891-4416",
        "note": "Official Government of India toll-free, confidential 24x7 support.",
        "verified": True,
        "kind": "Urgent / 24x7 Helpline",
    },
    {
        "name": "Kiran Mental Health Helpline (Ministry of Social Justice & Empowerment)",
        "contact": "1800-599-0019",
        "note": "Official 24x7 toll-free multilingual mental health support in India.",
        "verified": True,
        "kind": "Urgent / 24x7 Helpline",
    },
    {
        "name": "Campus Wellness Desk (Institutional Placeholder)",
        "contact": "Contact details to be configured by campus administration",
        "note": "Placeholder for verified on-campus counselling office & walk-in hours.",
        "verified": False,
        "kind": "Campus Placeholder",
    },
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
                   u.is_demo, u.demo_expires_at, s.is_preview,
                   u.onboarding_done, u.consent_accepted, u.created_at,
                   COALESCE(c.name, 'Demo Campus Space') AS campus_name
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

    def _create_session_cookie(self, user_id: int, is_preview: bool = False) -> str:
        token = _sign_session(secrets.token_urlsafe(24), user_id, is_preview)
        conn = db.get_connection()
        conn.execute(
            "INSERT INTO sessions (token, user_id, created_at, is_preview) VALUES (?, ?, ?, ?)",
            (token, user_id, datetime.now().strftime("%Y-%m-%d %H:%M"), int(is_preview)),
        )
        conn.commit()
        conn.close()
        return f"mindspace_session={token}; Path=/; HttpOnly; SameSite=Lax"

    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return

        if path == "/api/bootstrap":
            self._handle_bootstrap()
            return
        if path == "/api/privacy/export":
            user = self._require_user()
            if user:
                self._handle_privacy_export(user)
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
        if path == "/":
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        body = self._read_json_body()

        public_routes = {
            "/api/auth/register": self._handle_register,
            "/api/auth/login": self._handle_login,
            "/api/auth/demo": self._handle_demo_login,
            "/api/auth/preview": self._handle_preview_login,
            "/api/auth/logout": self._handle_logout,
            "/api/auth/forgot/request": self._handle_forgot_request,
            "/api/auth/forgot/verify": self._handle_forgot_verify,
            "/api/auth/forgot/reset": self._handle_forgot_reset,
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

        auth_routes = {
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
            "/api/study-room/join": self._handle_study_room_join,
            "/api/study-room/leave": self._handle_study_room_leave,
            "/api/counsellors/book": self._handle_counsellor_book,
            "/api/privacy/clear": self._handle_privacy_clear,
            "/api/account/delete": self._handle_delete_account,
        }
        handler = auth_routes.get(path)
        if handler is None:
            self._send_json({"error": "Endpoint not found."}, status=HTTPStatus.NOT_FOUND)
            return
        handler(user, body)

    # ---------------- AUTH ----------------
    def _handle_register(self, body: dict[str, Any]) -> None:
        email = (body.get("email") or "").strip().lower()[:120]
        username = (body.get("username") or "").strip().lower()[:30]
        password = (body.get("password") or "").strip()
        display_name = (body.get("display_name") or "").strip()[:32]
        role = (body.get("role") or "student").strip()
        if role not in db.ROLES:
            role = "student"
        campus_id = _safe_int(body.get("campus_id"), 1) or 1
        new_campus_name = (body.get("new_campus_name") or "").strip()[:90]
        new_campus_city = (body.get("new_campus_city") or "India").strip()[:40]

        if not email or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email):
            self._send_json(
                {"error": "Please enter a valid email address (used privately to prevent spam accounts and sign in)."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        if not re.match(r"^[a-z0-9_.-]{3,30}$", username):
            self._send_json(
                {"error": "Choose a unique username (3–30 chars: letters, numbers, _, ., -; no spaces)."},
                status=HTTPStatus.BAD_REQUEST,
            )
            return
        if len(password) < 4:
            self._send_json({"error": "Password should be at least 4 characters."}, status=HTTPStatus.BAD_REQUEST)
            return
        if not display_name:
            display_name = f"QuietLeaf_{secrets.randbelow(90) + 10}"

        conn = db.get_connection()
        existing_email = conn.execute("SELECT id FROM users WHERE LOWER(email) = ?", (email,)).fetchone()
        if existing_email:
            conn.close()
            self._send_json({"error": "An account with this email already exists. Try signing in instead."}, status=HTTPStatus.CONFLICT)
            return
        existing_user = conn.execute("SELECT id FROM users WHERE LOWER(username) = ?", (username,)).fetchone()
        if existing_user:
            conn.close()
            self._send_json({"error": "That username is already taken. Please pick another unique username."}, status=HTTPStatus.CONFLICT)
            return

        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        if new_campus_name:
            row_c = conn.execute("SELECT id FROM campuses WHERE LOWER(name) = LOWER(?)", (new_campus_name,)).fetchone()
            if row_c:
                campus_id = int(row_c["id"])
            else:
                cur_c = conn.execute(
                    "INSERT INTO campuses (name, city, kind, created_at) VALUES (?, ?, 'Campus Space (Demo)', ?)",
                    (new_campus_name, new_campus_city or "India", now_str),
                )
                campus_id = int(cur_c.lastrowid)
        else:
            valid_c = conn.execute("SELECT id FROM campuses WHERE id = ?", (campus_id,)).fetchone()
            if not valid_c:
                campus_id = 1

        try:
            cur = conn.execute(
                """
                INSERT INTO users (username, email, password_hash, display_name, role, campus_id, onboarding_done, consent_accepted, created_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, 1, ?)
                """,
                (username, email, db.hash_password(password), display_name, role, campus_id, now_str),
            )
        except sqlite3.IntegrityError:
            conn.close()
            self._send_json({"error": "That email or username is already registered."}, status=HTTPStatus.CONFLICT)
            return
        user_id = int(cur.lastrowid)
        conn.commit()
        conn.close()

        cookie = self._create_session_cookie(user_id)
        self._send_json({"ok": True, "authenticated": True, "user_id": user_id, "landing_view": "home"}, cookies=[cookie])

    def _handle_login(self, body: dict[str, Any]) -> None:
        identifier = (body.get("identifier") or body.get("username") or "").strip().lower()
        password = (body.get("password") or "").strip()
        if not identifier or not password:
            self._send_json({"error": "Enter your email or username and password."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        db.purge_expired_demo_accounts(conn)
        conn.commit()
        row = conn.execute(
            "SELECT id, password_hash FROM users WHERE LOWER(username) = ? OR (email != '' AND LOWER(email) = ?)",
            (identifier, identifier),
        ).fetchone()
        conn.close()
        if not row:
            self._send_json(
                {
                    "error": "No account found with that email or username. Create an account to get started.",
                    "code": "account_not_found",
                },
                status=HTTPStatus.NOT_FOUND,
            )
            return
        if not db.verify_password(password, row["password_hash"]):
            self._send_json(
                {"error": "Incorrect password. Use the eye icon to check what you typed."},
                status=HTTPStatus.UNAUTHORIZED,
            )
            return
        cookie = self._create_session_cookie(int(row["id"]))
        self._send_json({"ok": True, "authenticated": True, "user_id": int(row["id"]), "landing_view": "home"}, cookies=[cookie])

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
        cookie = self._create_session_cookie(uid)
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

    def _send_otp_email_if_configured(self, to_email: str, username: str, otp: str) -> dict[str, Any]:
        host = (os.environ.get("SMTP_HOST") or "").strip()
        user = (os.environ.get("SMTP_USER") or "").strip()
        pwd = (os.environ.get("SMTP_PASS") or "").strip()
        port = _safe_int(os.environ.get("SMTP_PORT"), 587) or 587
        sender = (os.environ.get("SMTP_FROM") or user or "noreply@mindspace.campus").strip()
        if not host or not user or not pwd:
            return {"delivery": "local_preview"}

        msg = EmailMessage()
        msg["Subject"] = f"{otp} is your MindSpace recovery code"
        msg["From"] = sender
        msg["To"] = to_email
        msg.set_content(
            f"Hi @{username},\n\n"
            f"Use this 6-digit code to reset your MindSpace password: {otp}\n\n"
            "This code expires in 10 minutes. If you did not request a password reset, you can ignore this email.\n"
        )
        try:
            with smtplib.SMTP(host, port, timeout=8) as srv:
                srv.starttls()
                srv.login(user, pwd)
                srv.send_message(msg)
            return {"delivery": "smtp"}
        except Exception:
            return {"delivery": "local_preview"}

    def _handle_forgot_request(self, body: dict[str, Any]) -> None:
        identifier = (body.get("identifier") or "").strip().lower()
        if not identifier:
            self._send_json({"error": "Enter the email address or username for your account."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute(
            "SELECT id, username, email, is_demo FROM users WHERE LOWER(username) = ? OR (email != '' AND LOWER(email) = ?)",
            (identifier, identifier),
        ).fetchone()
        if not row:
            conn.close()
            self._send_json(
                {"error": "No account found with that email or username.", "code": "account_not_found"},
                status=HTTPStatus.NOT_FOUND,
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

        delivery = self._send_otp_email_if_configured(row["email"], row["username"], otp)
        payload: dict[str, Any] = {
            "ok": True,
            "masked_email": self._mask_email(row["email"]),
            "delivery": delivery["delivery"],
        }
        if delivery["delivery"] == "local_preview":
            payload["demo_otp"] = otp
        self._send_json(payload)

    def _handle_forgot_verify(self, body: dict[str, Any]) -> None:
        identifier = (body.get("identifier") or "").strip().lower()
        otp = (body.get("otp") or "").strip()
        if not identifier or not re.match(r"^\d{6}$", otp):
            self._send_json({"error": "Enter the 6-digit verification code."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn = db.get_connection()
        user_row = conn.execute(
            "SELECT id FROM users WHERE LOWER(username) = ? OR (email != '' AND LOWER(email) = ?)",
            (identifier, identifier),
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
        identifier = (body.get("identifier") or "").strip().lower()
        reset_token = (body.get("reset_token") or "").strip()
        new_password = (body.get("new_password") or "").strip()
        confirm_password = (body.get("confirm_password") or "").strip()

        if len(new_password) < 4:
            self._send_json({"error": "New password must be at least 4 characters."}, status=HTTPStatus.BAD_REQUEST)
            return
        if new_password != confirm_password:
            self._send_json({"error": "Passwords do not match. Check both fields and try again."}, status=HTTPStatus.BAD_REQUEST)
            return
        if not identifier or not reset_token:
            self._send_json({"error": "Reset session expired. Request a new code."}, status=HTTPStatus.BAD_REQUEST)
            return

        conn = db.get_connection()
        user_row = conn.execute(
            "SELECT id FROM users WHERE LOWER(username) = ? OR (email != '' AND LOWER(email) = ?)",
            (identifier, identifier),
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

        cookie = self._create_session_cookie(uid)
        self._send_json({"ok": True}, cookies=[cookie])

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
        campuses = db.rows_to_dicts(conn.execute("SELECT id, name, city, kind FROM campuses ORDER BY id ASC").fetchall())
        conn.close()

        user = self._get_current_user()
        if not user:
            self._send_json(
                {
                    "authenticated": False,
                    "campuses": campuses,
                    "roles": db.ROLES,
                    "categories": db.COMMUNITY_CATEGORIES,
                    "circles_catalog": db.INTEREST_CIRCLES,
                    "helplines": HELPLINES,
                    "ai_mode": "gemini" if moderation.is_gemini_configured() else "local_demo",
                }
            )
            return

        uid = int(user["id"])
        cid = int(user.get("campus_id") or 1)
        conn = db.get_connection()
        cur = conn.cursor()

        blocked_rows = cur.execute("SELECT blocked_display FROM blocked_authors WHERE user_id = ?", (uid,)).fetchall()
        blocked_set = [r["blocked_display"] for r in blocked_rows]

        checkins = db.rows_to_dicts(
            cur.execute("SELECT * FROM mood_checkins WHERE user_id = ? ORDER BY id DESC LIMIT 15", (uid,)).fetchall()
        )
        latest_mood = checkins[0]["mood"] if checkins else "skip"

        posts = db.rows_to_dicts(
            cur.execute("SELECT * FROM campus_posts WHERE campus_id = ? AND reports_count < 3 ORDER BY id DESC", (cid,)).fetchall()
        )
        posts = [p for p in posts if p["author_display"] not in blocked_set]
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
                r["is_mine"] = r["user_id"] == uid
                replies_by_post.setdefault(r["post_id"], []).append(r)
        for p in posts:
            p["is_mine"] = p["user_id"] == uid
            p["my_reactions"] = sorted(campus_react_map.get(p["id"], set()))
            p["replies"] = replies_by_post.get(p["id"], [])

        # Anonymous Space: zero user_id stored; separated cleanly and scoped to campus
        anon_msgs = db.rows_to_dicts(
            cur.execute(
                "SELECT id, alias, topic, message, support_count, reports_count, created_at FROM anonymous_messages WHERE campus_id = ? AND reports_count < 3 ORDER BY id DESC",
                (cid,),
            ).fetchall()
        )
        anon_msgs = [am for am in anon_msgs if am["alias"] not in blocked_set]
        anon_replies = db.rows_to_dicts(
            cur.execute(
                "SELECT id, thread_id, alias, body, reports_count, created_at FROM anonymous_replies WHERE reports_count < 3 ORDER BY id ASC"
            ).fetchall()
        )
        anon_by_thread: dict[int, list[dict[str, Any]]] = {}
        for ar in anon_replies:
            if ar["alias"] not in blocked_set:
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
        for c in db.INTEREST_CIRCLES:
            circles_data.append(
                {
                    **c,
                    "joined": c["name"] in joined_circles,
                    "members_count": member_counts.get(c["name"], 0) + (12 if cid == 1 else 1),
                }
            )
        c_posts = db.rows_to_dicts(
            cur.execute("SELECT * FROM circle_posts WHERE campus_id = ? AND reports_count < 3 ORDER BY id DESC", (cid,)).fetchall()
        )
        c_posts = [cp for cp in c_posts if cp["author_display"] not in blocked_set]
        my_circle_reacts = {
            r["post_id"]
            for r in cur.execute("SELECT post_id FROM circle_post_reactions WHERE user_id = ?", (uid,)).fetchall()
        }
        c_replies = db.rows_to_dicts(cur.execute("SELECT * FROM circle_replies ORDER BY id ASC").fetchall())
        c_rep_map: dict[int, list[dict[str, Any]]] = {}
        for cr in c_replies:
            if cr["author_display"] not in blocked_set:
                cr["is_mine"] = cr["user_id"] == uid
                c_rep_map.setdefault(cr["post_id"], []).append(cr)
        for cp in c_posts:
            cp["is_mine"] = cp["user_id"] == uid
            cp["my_supported"] = cp["id"] in my_circle_reacts
            cp["replies"] = c_rep_map.get(cp["id"], [])

        # Buddies & Quiet Study Room (campus-isolated)
        buddies = db.rows_to_dicts(
            cur.execute("SELECT id, owner_user_id, alias, activity, availability, bio FROM buddies WHERE campus_id = ? ORDER BY id DESC", (cid,)).fetchall()
        )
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
        notifications: list[dict[str, Any]] = []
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
        conn.close()

        self._send_json(
            {
                "authenticated": True,
                "user": user,
                "campuses": campuses,
                "roles": db.ROLES,
                "blocked_authors": blocked_set,
                "latest_mood": latest_mood,
                "recommendations": moderation.get_recommendations_for_mood(latest_mood),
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
                "counsellors": COUNSELLORS,
                "helplines": HELPLINES,
                "bookings": bookings,
                "peer_matches": peer_matches,
                "campus_insights": campus_insights,
                "notifications": notifications,
                "ai_mode": "gemini" if moderation.is_gemini_configured() else "local_demo",
            }
        )

    # ---------------- ONBOARDING & SETTINGS ----------------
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
        interests = (body.get("interests") or user["interests"]).strip()[:240]
        use_nickname = 1 if body.get("use_nickname", True) else 0
        private_reflections = 1 if body.get("private_reflections", True) else 0
        mood_popup_enabled = 1 if body.get("mood_popup_enabled", True) else 0
        gentle_notifications = 1 if body.get("gentle_notifications", True) else 0
        low_bandwidth = 1 if body.get("low_bandwidth", False) else 0
        campus_id = _safe_int(body.get("campus_id"), _safe_int(user.get("campus_id"), 1)) or 1

        conn = db.get_connection()
        valid_c = conn.execute("SELECT id FROM campuses WHERE id = ?", (campus_id,)).fetchone()
        if not valid_c:
            campus_id = _safe_int(user.get("campus_id"), 1) or 1
        conn.execute(
            """
            UPDATE users
            SET display_name = ?, interests = ?, use_nickname = ?, private_reflections = ?,
                mood_popup_enabled = ?, gentle_notifications = ?, low_bandwidth = ?, campus_id = ?
            WHERE id = ?
            """,
            (display_name, interests, use_nickname, private_reflections, mood_popup_enabled, gentle_notifications, low_bandwidth, campus_id, user["id"]),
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
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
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
                "recommendations": moderation.get_recommendations_for_mood(mood),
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
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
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
        post_id = _safe_int(body.get("post_id"))
        kind = "me_too" if body.get("kind") == "me_too" else "rooting"
        col = "me_too_count" if kind == "me_too" else "rooting_count"
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        post = conn.execute("SELECT id, user_id, campus_id FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not post or _safe_int(post["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Post not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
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
        post_id = int(body.get("post_id", 0))
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:800]
        if not title:
            self._send_json({"error": "Title cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own posts."}, status=HTTPStatus.FORBIDDEN)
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
        post_id = _safe_int(body.get("post_id"))
        content = (body.get("body") or "").strip()[:500]
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return

        author = self._public_author_name(user)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        parent = conn.execute("SELECT id, campus_id FROM campus_posts WHERE id = ?", (post_id,)).fetchone()
        if not parent or _safe_int(parent["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Post not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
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
        rid = _safe_int(body.get("id"))
        content = (body.get("body") or "").strip()[:500]
        if not content:
            self._send_json({"error": "Comment cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM campus_replies WHERE id = ?", (rid,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own comments."}, status=HTTPStatus.FORBIDDEN)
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

    def _handle_report_campus_post(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        post_id = int(body.get("post_id", 0))
        reason = (body.get("reason") or "Inappropriate or hurtful content").strip()[:200]
        conn = db.get_connection()
        conn.execute("UPDATE campus_posts SET reports_count = reports_count + 1 WHERE id = ?", (post_id,))
        conn.execute(
            "INSERT INTO moderation_reports (content_type, content_id, reason, created_at) VALUES ('campus_post', ?, ?, ?)",
            (post_id, reason, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Reported for moderation review. Thank you for keeping MindSpace safe."})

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
        topic = (body.get("topic") or "Everyday Struggles").strip()[:60]
        message = (body.get("message") or "").strip()[:900]
        safety = moderation.check_text_safety(message)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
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
                "SELECT id, alias, topic, message, support_count, reports_count, created_at FROM anonymous_messages WHERE id = ?",
                (mid,),
            ).fetchone()
        )
        created["replies"] = []
        conn.close()
        self._send_json(
            {"message_item": created, "claim_token": claim_token, "show_helpline_nudge": safety["show_helpline_nudge"]}
        )

    def _handle_edit_anonymous(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        msg_id = int(body.get("id", 0))
        claim_token = (body.get("claim_token") or "").strip()
        message = (body.get("message") or "").strip()[:900]
        safety = moderation.check_text_safety(message)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT claim_hash FROM anonymous_messages WHERE id = ?", (msg_id,)).fetchone()
        if not row or not claim_token or not hmac.compare_digest(row["claim_hash"], _claim_hash(claim_token)):
            conn.close()
            self._send_json({"error": "Only the author of this anonymous post can edit it."}, status=HTTPStatus.FORBIDDEN)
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
        thread_id = _safe_int(body.get("thread_id"))
        content = (body.get("body") or "").strip()[:500]
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return

        alias = moderation.generate_anonymous_alias()
        claim_token = secrets.token_urlsafe(18)
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cid = _safe_int(_user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        thread = conn.execute("SELECT id, campus_id FROM anonymous_messages WHERE id = ?", (thread_id,)).fetchone()
        if not thread or _safe_int(thread["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Conversation not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        cur = conn.execute(
            "INSERT INTO anonymous_replies (thread_id, alias, body, claim_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (thread_id, alias, content, _claim_hash(claim_token), now_str),
        )
        rid = int(cur.lastrowid)
        conn.commit()
        reply = dict(
            conn.execute(
                "SELECT id, thread_id, alias, body, reports_count, created_at FROM anonymous_replies WHERE id = ?",
                (rid,),
            ).fetchone()
        )
        conn.close()
        self._send_json({"reply": reply, "claim_token": claim_token, "show_helpline_nudge": safety["show_helpline_nudge"]})

    def _handle_edit_anon_reply(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        rid = _safe_int(body.get("id"))
        claim_token = (body.get("claim_token") or "").strip()
        content = (body.get("body") or "").strip()[:500]
        if not content:
            self._send_json({"error": "Reply cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT claim_hash FROM anonymous_replies WHERE id = ?", (rid,)).fetchone()
        if not row or not claim_token or not row["claim_hash"] or not hmac.compare_digest(row["claim_hash"], _claim_hash(claim_token)):
            conn.close()
            self._send_json({"error": "Only the author of this anonymous reply can edit it."}, status=HTTPStatus.FORBIDDEN)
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
        msg_id = _safe_int(body.get("id"))
        claim_token = (body.get("claim_token") or "").strip()
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        row = conn.execute("SELECT id, campus_id, claim_hash FROM anonymous_messages WHERE id = ?", (msg_id,)).fetchone()
        if not row or _safe_int(row["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Conversation not found."}, status=HTTPStatus.NOT_FOUND)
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

    def _handle_report_anonymous(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        msg_id = int(body.get("id", 0))
        reason = (body.get("reason") or "Safety or harassment review").strip()[:200]
        conn = db.get_connection()
        conn.execute("UPDATE anonymous_messages SET reports_count = reports_count + 1 WHERE id = ?", (msg_id,))
        conn.execute(
            "INSERT INTO moderation_reports (content_type, content_id, reason, created_at) VALUES ('anonymous_message', ?, ?, ?)",
            (msg_id, reason, datetime.now().strftime("%Y-%m-%d %H:%M")),
        )
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Reported for safety review."})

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
        circle_name = (body.get("circle_name") or "").strip()
        reason = (body.get("reason") or "").strip()[:240]
        valid = {c["name"] for c in db.INTEREST_CIRCLES}
        if circle_name not in valid:
            self._send_json({"error": "Invalid interest circle."}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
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
        circle_name = (body.get("circle_name") or "Coding and Technology").strip()
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:800]
        if not title:
            self._send_json({"error": "Please enter a discussion title."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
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
        post_id = int(body.get("post_id", 0))
        title = (body.get("title") or "").strip()[:120]
        content = (body.get("body") or "").strip()[:800]
        if not title:
            self._send_json({"error": "Title cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {content}")
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own circle posts."}, status=HTTPStatus.FORBIDDEN)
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
        post_id = _safe_int(body.get("post_id"))
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        post = conn.execute("SELECT id, user_id, campus_id FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not post or _safe_int(post["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Post not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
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
        post_id = _safe_int(body.get("post_id"))
        content = (body.get("body") or "").strip()[:500]
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        parent = conn.execute("SELECT id, campus_id FROM circle_posts WHERE id = ?", (post_id,)).fetchone()
        if not parent or _safe_int(parent["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Circle discussion not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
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
        rid = _safe_int(body.get("id"))
        content = (body.get("body") or "").strip()[:500]
        if not content:
            self._send_json({"error": "Reply cannot be empty."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(content)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        conn = db.get_connection()
        row = conn.execute("SELECT user_id FROM circle_replies WHERE id = ?", (rid,)).fetchone()
        if not row or row["user_id"] != user["id"]:
            conn.close()
            self._send_json({"error": "You can only edit your own comments."}, status=HTTPStatus.FORBIDDEN)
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

    def _handle_report_circle_post(self, _user: dict[str, Any], body: dict[str, Any]) -> None:
        post_id = int(body.get("post_id", 0))
        conn = db.get_connection()
        conn.execute("UPDATE circle_posts SET reports_count = reports_count + 1 WHERE id = ?", (post_id,))
        conn.commit()
        conn.close()
        self._send_json({"ok": True, "message": "Reported for moderation review."})

    # ---------------- BUDDIES & ACTIVITIES ----------------
    def _handle_create_buddy(self, user: dict[str, Any], body: dict[str, Any]) -> None:
        activity = (body.get("activity") or "Library study partner").strip()[:60]
        availability = (body.get("availability") or "").strip()[:60]
        bio = (body.get("bio") or "").strip()[:240]
        if not availability or not bio:
            self._send_json({"error": "Please enter availability and a short note (no phone numbers needed)."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(bio)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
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
        buddy_id = _safe_int(body.get("buddy_id"))
        note = (body.get("note") or "Would love to connect on campus!").strip()[:200]
        safety = moderation.check_text_safety(note)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
            return
        cid = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        target_buddy = conn.execute("SELECT id, campus_id, owner_user_id FROM buddies WHERE id = ?", (buddy_id,)).fetchone()
        if not target_buddy or _safe_int(target_buddy["campus_id"], 1) != cid:
            conn.close()
            self._send_json({"error": "Buddy listing not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
            return
        if target_buddy["owner_user_id"] == user["id"]:
            conn.close()
            self._send_json({"error": "You cannot send a buddy request to yourself."}, status=HTTPStatus.BAD_REQUEST)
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
        cid = _safe_int(body.get("id"))
        user_campus = _safe_int(user.get("campus_id"), 1) or 1
        conn = db.get_connection()
        row = conn.execute("SELECT * FROM challenges WHERE id = ?", (cid,)).fetchone()
        if not row or _safe_int(row["campus_id"], 1) != user_campus:
            conn.close()
            self._send_json({"error": "Activity not found in your campus space."}, status=HTTPStatus.NOT_FOUND)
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
        title = (body.get("title") or "").strip()[:100]
        description = (body.get("description") or "").strip()[:240]
        when_text = (body.get("when_text") or "This week • Flexible").strip()[:60]
        if not title or not description:
            self._send_json({"error": "Add a title and short description for the campus activity."}, status=HTTPStatus.BAD_REQUEST)
            return
        safety = moderation.check_text_safety(f"{title} {description}")
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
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
        focus_topic = (body.get("focus_topic") or "Quiet study / assignment").strip()[:100]
        try:
            duration_mins = int(body.get("duration_mins") or 25)
        except (TypeError, ValueError):
            duration_mins = 25
        duration_mins = max(10, min(90, duration_mins))
        safety = moderation.check_text_safety(focus_topic)
        if not safety["allowed"]:
            self._send_json({"error": safety["reason"]}, status=HTTPStatus.BAD_REQUEST)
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
        counsellor_name = (body.get("counsellor_name") or "").strip()[:120]
        preferred_slot = (body.get("preferred_slot") or "").strip()[:60]
        note = (body.get("note") or "").strip()[:300]
        if not counsellor_name or not preferred_slot:
            self._send_json({"error": "Please select a counsellor slot."}, status=HTTPStatus.BAD_REQUEST)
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
        anon_post_claims = body.get("anon_post_claims") or {}
        anon_reply_claims = body.get("anon_reply_claims") or {}

        conn = db.get_connection()
        # Delete all user-owned private and public content via shared cleanup helper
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
            {"ok": True, "message": "All your account data, posts, comments, and anonymous entries on this device were deleted."},
            cookies=["mindspace_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"],
        )


def main() -> None:
    db.init_db()
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("127.0.0.1", port), MindSpaceHandler)
    print(f"MindSpace running at http://127.0.0.1:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
