"""SQLite database schema, secure password hashing, and multi-campus seed data."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import datetime, timedelta
from typing import Any

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_USE_TMP_DB = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV")) or not os.access(_BASE_DIR, os.W_OK)
DB_PATH = os.environ.get("MINDSPACE_DB_PATH") or os.path.join("/tmp" if _USE_TMP_DB else _BASE_DIR, "mindspace.db")
_INITIALIZING_DB = False

COMMUNITY_CATEGORIES = [
    "College Life",
    "Academics",
    "Friendships",
    "Hobbies",
    "Career and Future",
    "Experiences",
    "General Discussions",
]

INTEREST_CIRCLES = [
    {"name": "Coding and Technology", "desc": "Beginner-friendly Python, Java, web dev, and learning at your own pace."},
    {"name": "Gaming", "desc": "Casual co-op games, campus tournaments, and stress-free weekend sessions."},
    {"name": "Music", "desc": "Playlists, acoustic jams, lo-fi study tracks, and sharing favorite artists."},
    {"name": "Art and Creativity", "desc": "Sketching, photography, writing, and relaxed creative breaks."},
    {"name": "Reading", "desc": "Fiction, sci-fi, biographies, and quiet reading recommendations."},
    {"name": "Fitness", "desc": "Evening campus walks, badminton, yoga, and sustainable energy habits."},
    {"name": "Startups and Entrepreneurship", "desc": "Brainstorming ideas, hackathons, and learning from failures gently."},
    {"name": "Study Groups", "desc": "Low-pressure exam prep, lab doubts, and supportive accountability."},
]

ROLES = {
    "student": "Student",
    "club_lead": "Student Club / Peer Coordinator",
    "wellness_team": "Campus Wellness Team / Counsellor",
}


def get_connection() -> sqlite3.Connection:
    if not _INITIALIZING_DB and (not os.path.exists(DB_PATH) or os.path.getsize(DB_PATH) == 0):
        init_db()
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_password(password: str, salt: str | None = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000).hex()
    return f"{salt_val}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    if "$" not in stored_hash:
        return False
    salt_val, expected = stored_hash.split("$", 1)
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 120_000).hex()
    return hmac.compare_digest(actual, expected)


def _ensure_column(cur: sqlite3.Cursor, table: str, col: str, definition: str) -> None:
    cols = {row["name"] for row in cur.execute(f"PRAGMA table_info({table})").fetchall()}
    if col not in cols:
        cur.execute(f"ALTER TABLE {table} ADD COLUMN {col} {definition}")


def init_db() -> None:
    """Create tables, migrate legacy columns safely, and seed multi-campus data."""
    global _INITIALIZING_DB
    if _INITIALIZING_DB:
        return
    _INITIALIZING_DB = True
    try:
        db_dir = os.path.dirname(os.path.abspath(DB_PATH))
        if db_dir:
            os.makedirs(db_dir, exist_ok=True)
        conn = sqlite3.connect(DB_PATH)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
    except Exception:
        _INITIALIZING_DB = False
        raise
    try:
        _init_db_inner(conn)
    finally:
        _INITIALIZING_DB = False
        conn.close()


def _init_db_inner(conn: sqlite3.Connection) -> None:
    cur = conn.cursor()

    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS campuses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL DEFAULT 'India',
            kind TEXT NOT NULL DEFAULT 'College / Institute',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            email TEXT NOT NULL DEFAULT '',
            password_hash TEXT NOT NULL,
            display_name TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'student',
            campus_id INTEGER NOT NULL DEFAULT 1,
            interests TEXT NOT NULL DEFAULT 'Coding and Technology,Reading,Fitness',
            use_nickname INTEGER NOT NULL DEFAULT 1,
            private_reflections INTEGER NOT NULL DEFAULT 1,
            mood_popup_enabled INTEGER NOT NULL DEFAULT 1,
            gentle_notifications INTEGER NOT NULL DEFAULT 1,
            low_bandwidth INTEGER NOT NULL DEFAULT 0,
            is_demo INTEGER NOT NULL DEFAULT 0,
            demo_expires_at TEXT NOT NULL DEFAULT '',
            onboarding_done INTEGER NOT NULL DEFAULT 0,
            consent_accepted INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            is_preview INTEGER NOT NULL DEFAULT 0,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS password_reset_otps (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            email TEXT NOT NULL,
            otp_hash TEXT NOT NULL,
            reset_token_hash TEXT NOT NULL DEFAULT '',
            attempts INTEGER NOT NULL DEFAULT 0,
            verified INTEGER NOT NULL DEFAULT 0,
            used INTEGER NOT NULL DEFAULT 0,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS mood_checkins (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            campus_id INTEGER NOT NULL DEFAULT 1,
            mood TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS campus_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campus_id INTEGER NOT NULL DEFAULT 1,
            user_id INTEGER NOT NULL DEFAULT 0,
            circle TEXT NOT NULL,
            author_display TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            me_too_count INTEGER NOT NULL DEFAULT 0,
            rooting_count INTEGER NOT NULL DEFAULT 0,
            reports_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS campus_replies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL DEFAULT 0,
            author_display TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (post_id) REFERENCES campus_posts(id) ON DELETE CASCADE
        );

        -- TECHNICAL SEPARATION: Anonymous Space tables store ZERO user_id, ZERO email, ZERO profile links.
        CREATE TABLE IF NOT EXISTS anonymous_messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campus_id INTEGER NOT NULL DEFAULT 1,
            alias TEXT NOT NULL,
            topic TEXT NOT NULL,
            message TEXT NOT NULL,
            support_count INTEGER NOT NULL DEFAULT 0,
            reports_count INTEGER NOT NULL DEFAULT 0,
            claim_hash TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS anonymous_replies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            thread_id INTEGER NOT NULL,
            alias TEXT NOT NULL,
            body TEXT NOT NULL,
            reports_count INTEGER NOT NULL DEFAULT 0,
            claim_hash TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL,
            FOREIGN KEY (thread_id) REFERENCES anonymous_messages(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS anonymous_reaction_locks (
            lock_hash TEXT PRIMARY KEY,
            thread_id INTEGER NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS campus_post_reactions (
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            kind TEXT NOT NULL,
            PRIMARY KEY (user_id, post_id, kind)
        );

        CREATE TABLE IF NOT EXISTS circle_post_reactions (
            user_id INTEGER NOT NULL,
            post_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, post_id)
        );

        CREATE TABLE IF NOT EXISTS reflections (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            user_text TEXT NOT NULL,
            ai_reply TEXT NOT NULL,
            mood_tag TEXT NOT NULL DEFAULT 'reflection',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reflection_turns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            reflection_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (reflection_id) REFERENCES reflections(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS circle_memberships (
            user_id INTEGER NOT NULL,
            campus_id INTEGER NOT NULL DEFAULT 1,
            circle_name TEXT NOT NULL,
            PRIMARY KEY (user_id, circle_name)
        );

        CREATE TABLE IF NOT EXISTS circle_posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campus_id INTEGER NOT NULL DEFAULT 1,
            circle_name TEXT NOT NULL,
            user_id INTEGER NOT NULL DEFAULT 0,
            author_display TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            support_count INTEGER NOT NULL DEFAULT 0,
            reports_count INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS circle_replies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            post_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL DEFAULT 0,
            author_display TEXT NOT NULL,
            body TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (post_id) REFERENCES circle_posts(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS buddies (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campus_id INTEGER NOT NULL DEFAULT 1,
            owner_user_id INTEGER NOT NULL DEFAULT 0,
            alias TEXT NOT NULL,
            activity TEXT NOT NULL,
            availability TEXT NOT NULL,
            bio TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT ''
        );

        CREATE TABLE IF NOT EXISTS buddy_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            buddy_id INTEGER NOT NULL,
            from_user_id INTEGER NOT NULL,
            from_display TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Pending',
            created_at TEXT NOT NULL,
            FOREIGN KEY (buddy_id) REFERENCES buddies(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS challenges (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campus_id INTEGER NOT NULL DEFAULT 1,
            title TEXT NOT NULL,
            description TEXT NOT NULL,
            when_text TEXT NOT NULL DEFAULT 'This week • Flexible',
            participants_count INTEGER NOT NULL DEFAULT 0
        );

        CREATE TABLE IF NOT EXISTS challenge_joins (
            user_id INTEGER NOT NULL,
            challenge_id INTEGER NOT NULL,
            PRIMARY KEY (user_id, challenge_id)
        );

        CREATE TABLE IF NOT EXISTS study_room_presence (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            campus_id INTEGER NOT NULL DEFAULT 1,
            user_id INTEGER NOT NULL DEFAULT 0,
            display_name TEXT NOT NULL,
            focus_topic TEXT NOT NULL,
            duration_mins INTEGER NOT NULL DEFAULT 25,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS counsellor_requests (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL DEFAULT 1,
            campus_id INTEGER NOT NULL DEFAULT 1,
            counsellor_name TEXT NOT NULL,
            preferred_slot TEXT NOT NULL,
            note TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'Demo Request Saved',
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS blocked_authors (
            user_id INTEGER NOT NULL,
            blocked_display TEXT NOT NULL,
            PRIMARY KEY (user_id, blocked_display)
        );

        CREATE TABLE IF NOT EXISTS moderation_reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content_type TEXT NOT NULL,
            content_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS exit_feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            context_type TEXT NOT NULL,
            item_name TEXT NOT NULL,
            reason TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        """
    )

    # Safe migrations for existing DBs
    _ensure_column(cur, "users", "email", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "users", "role", "TEXT NOT NULL DEFAULT 'student'")
    _ensure_column(cur, "users", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "users", "low_bandwidth", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "users", "is_demo", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "users", "demo_expires_at", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "sessions", "is_preview", "INTEGER NOT NULL DEFAULT 0")
    cur.execute("UPDATE users SET email = 'abhijeet@mindspace.demo' WHERE id = 1 AND email = ''")
    cur.execute("UPDATE users SET email = 'wellness@mindspace.demo' WHERE username = 'wellness_demo' AND email = ''")
    cur.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_unique ON users(LOWER(email)) WHERE email != ''")
    _ensure_column(cur, "mood_checkins", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "mood_checkins", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "reflections", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "campus_posts", "user_id", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "campus_posts", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "campus_replies", "user_id", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "anonymous_messages", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "anonymous_messages", "claim_hash", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "anonymous_replies", "claim_hash", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "circle_memberships", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "circle_posts", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "buddies", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "buddies", "owner_user_id", "INTEGER NOT NULL DEFAULT 0")
    _ensure_column(cur, "buddies", "created_at", "TEXT NOT NULL DEFAULT ''")
    _ensure_column(cur, "challenges", "campus_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "challenges", "when_text", "TEXT NOT NULL DEFAULT 'This week • Flexible'")
    _ensure_column(cur, "counsellor_requests", "user_id", "INTEGER NOT NULL DEFAULT 1")
    _ensure_column(cur, "counsellor_requests", "campus_id", "INTEGER NOT NULL DEFAULT 1")

    now = datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M")

    # Seed campuses (multi-campus isolation!)
    cur.execute("SELECT COUNT(*) FROM campuses")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO campuses (id, name, city, kind, created_at) VALUES (?, ?, ?, ?, ?)",
            [
                (1, "PW Institute of Innovation, Pune", "Pune", "Engineering & Tech Institute", now_str),
                (2, "Horizon Institute of Technology", "Bengaluru", "University Campus (Demo)", now_str),
                (3, "Sahyadri Arts & Science College", "Pune", "Degree College (Demo)", now_str),
            ],
        )

    # Seed demo Student (id=1) & demo Wellness Team coordinator (id=2 if missing)
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO users (
                id, username, email, password_hash, display_name, role, campus_id, interests,
                use_nickname, private_reflections, mood_popup_enabled, gentle_notifications,
                low_bandwidth, onboarding_done, consent_accepted, created_at
            ) VALUES (1, 'abhijeet', 'abhijeet@mindspace.demo', ?, 'QuietCedar_01', 'student', 1, 'Coding and Technology,Reading,Fitness', 1, 1, 1, 1, 0, 0, 1, ?)
            """,
            (hash_password("mindspace2026"), now_str),
        )
    cur.execute("SELECT id FROM users WHERE username = 'wellness_demo'")
    if not cur.fetchone():
        cur.execute(
            """
            INSERT INTO users (
                username, email, password_hash, display_name, role, campus_id, interests,
                use_nickname, private_reflections, mood_popup_enabled, gentle_notifications,
                low_bandwidth, onboarding_done, consent_accepted, created_at
            ) VALUES ('wellness_demo', 'wellness@mindspace.demo', ?, 'CampusWellness_Desk', 'wellness_team', 1, 'Study Groups,Fitness', 1, 1, 0, 1, 0, 1, 1, ?)
            """,
            (hash_password("mindspace2026"), now_str),
        )

    # Seed mood check-ins (including extra anonymized Campus 1 check-ins for k-anonymity insights!)
    cur.execute("SELECT COUNT(*) FROM mood_checkins")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO mood_checkins (user_id, campus_id, mood, note, created_at) VALUES (?, ?, ?, ?, ?)",
            [
                (1, 1, "overwhelmed", "New semester schedules felt like a lot to take in at once.", (now - timedelta(days=4)).strftime("%Y-%m-%d %H:%M")),
                (1, 1, "lonely", "Quiet afternoon between lectures; didn't know who to sit with.", (now - timedelta(days=3)).strftime("%Y-%m-%d %H:%M")),
                (1, 1, "stressed", "Debugging my first Python assignment late at night.", (now - timedelta(days=2)).strftime("%Y-%m-%d %H:%M")),
                (1, 1, "calm", "Took a 20-minute evening walk around campus and felt steadier.", (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")),
                (0, 1, "stressed", "", (now - timedelta(hours=14)).strftime("%Y-%m-%d %H:%M")),
                (0, 1, "stressed", "", (now - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M")),
                (0, 1, "lonely", "", (now - timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")),
                (0, 1, "calm", "", (now - timedelta(hours=6)).strftime("%Y-%m-%d %H:%M")),
                (0, 1, "lonely", "", (now - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M")),
                (0, 1, "calm", "", (now - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M")),
            ],
        )

    # Seed Campus Community posts (Campus 1 & Campus 2 to prove isolation!)
    cur.execute("SELECT COUNT(*) FROM campus_posts")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO campus_posts (campus_id, user_id, circle, author_display, title, body, me_too_count, rooting_count, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (
                    1, 0, "College Life", "QuietOak_19",
                    "Does anyone else feel awkward walking into the canteen alone?",
                    "First semester here and everyone already seems to have a group. Just wanted to say hi to anyone else still finding their feet.",
                    14, 11, (now - timedelta(hours=18)).strftime("%Y-%m-%d %H:%M"),
                ),
                (
                    1, 0, "Academics", "CodeSprout_07",
                    "1st-semester CS student learning Python & Java from scratch—no rush!",
                    "Some classmates already built projects in school while I just started loops this week. Reminding myself everyone starts somewhere.",
                    21, 18, (now - timedelta(hours=10)).strftime("%Y-%m-%d %H:%M"),
                ),
                (
                    1, 0, "Hobbies", "SketchCorner_12",
                    "Saturday Evening Sketch & Tea Break on the Lawn (5:00 PM)",
                    "Bring any notebook or just come sit and listen to music. No art skills required—just a calm pause from screens.",
                    9, 16, (now - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M"),
                ),
                (
                    2, 0, "College Life", "BanyanShade_04",
                    "Horizon Campus Library Quiet Floor opens till 9 PM this week",
                    "Great spot if you prefer peaceful solo or buddy study near the east wing.",
                    7, 9, (now - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M"),
                ),
            ],
        )
        cur.executemany(
            "INSERT INTO campus_replies (post_id, user_id, author_display, body, created_at) VALUES (?, ?, ?, ?, ?)",
            [
                (1, 0, "WarmBreeze_11", "Same here! Happy to grab a quiet lunch together near Block B anytime.", (now - timedelta(hours=16)).strftime("%Y-%m-%d %H:%M")),
                (2, 0, "ByteLearner_03", "Right there with you! Let's revise Python basics at a steady pace without comparing.", (now - timedelta(hours=8)).strftime("%Y-%m-%d %H:%M")),
            ],
        )

    # Seed Anonymous Space threads including Ask Without Judgement Q&A
    cur.execute("SELECT COUNT(*) FROM anonymous_messages")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO anonymous_messages (campus_id, alias, topic, message, support_count, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (
                    1, "Quiet Cloud #34", "Loneliness",
                    "I am very introverted and sitting in a crowded lecture hall makes me feel invisible. I smile all day around roommates so nobody worries.",
                    19, (now - timedelta(hours=7)).strftime("%Y-%m-%d %H:%M"),
                ),
                (
                    1, "Warm Lantern #18", "Ask Without Judgement",
                    "Is it okay if I still get confused by functions and loops in 1st semester while others talk about building big projects?",
                    27, (now - timedelta(hours=4)).strftime("%Y-%m-%d %H:%M"),
                ),
                (
                    1, "Calm River #62", "Family Pressure",
                    "My family sacrificed a lot for my college fees and I feel scared of letting them down in first semester. Sharing here just to breathe.",
                    22, (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M"),
                ),
                (
                    2, "Starry Willow #11", "Ask Without Judgement",
                    "How do people manage homesickness during the first month away from home?",
                    8, (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M"),
                ),
            ],
        )
        cur.executemany(
            "INSERT INTO anonymous_replies (thread_id, alias, body, created_at) VALUES (?, ?, ?, ?)",
            [
                (1, "Soft Willow #41", "You are definitely not alone in feeling that way in big classes. Being quiet is completely okay.", (now - timedelta(hours=5)).strftime("%Y-%m-%d %H:%M")),
                (2, "Steady Harbor #09", "100% normal! Almost everyone starting CS feels lost on loops and functions at first. Practice 2 small problems a day—you've got this.", (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")),
            ],
        )

    # Seed Reflections
    cur.execute("SELECT COUNT(*) FROM reflections")
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO reflections (user_id, user_text, ai_reply, mood_tag, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                1,
                "Felt nervous before my first coding lab, then went for an evening walk and listened to music.",
                "It is very common in first year to feel nervous in early labs, and taking a walk with music was a gentle way to reset. What is one small thing from that lab that felt clearer afterward?",
                "reflection",
                (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M"),
            ),
        )

    # Seed Interest Circle memberships & posts
    cur.execute("SELECT COUNT(*) FROM circle_memberships")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO circle_memberships (user_id, campus_id, circle_name) VALUES (?, ?, ?)",
            [(1, 1, "Coding and Technology"), (1, 1, "Reading"), (1, 1, "Fitness")],
        )

    cur.execute("SELECT COUNT(*) FROM circle_posts")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO circle_posts (campus_id, circle_name, user_id, author_display, title, body, support_count, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            [
                (1, "Coding and Technology", 0, "PyBeginner_14", "1st-Semester Python & Java study check-in", "Anyone else practicing basic loops and functions slowly this week? Let's share beginner-friendly tips—zero gatekeeping.", 12, (now - timedelta(hours=12)).strftime("%Y-%m-%d %H:%M")),
                (1, "Music", 0, "LoFiNotes_08", "What study playlist keeps you calm without distracting you?", "Instrumental acoustic and rain sounds have saved my evening study sessions.", 9, (now - timedelta(hours=9)).strftime("%Y-%m-%d %H:%M")),
                (1, "Art and Creativity", 0, "InkLeaf_27", "5-minute doodle break before dinner", "Drawing one small thing on paper really helps clear screen fatigue.", 8, (now - timedelta(hours=6)).strftime("%Y-%m-%d %H:%M")),
                (1, "Study Groups", 0, "LibraryDesk_04", "Silent co-studying in Library Quiet Zone (6–7 PM)", "No pressure to talk—just good company while finishing daily notes.", 15, (now - timedelta(hours=3)).strftime("%Y-%m-%d %H:%M")),
            ],
        )

    # Seed Buddies & Quiet Study Room presence
    cur.execute("SELECT COUNT(*) FROM buddies")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO buddies (campus_id, owner_user_id, alias, activity, availability, bio, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (1, 0, "LeafReader_08", "Library study partner", "Weekdays 5–7 PM", "1st-year CS student. Happy to sit quietly and study Python/Java side by side.", now_str),
                (1, 0, "SunsetWalker_14", "Campus walk", "Daily 6:15 PM", "Looking for a relaxed 20-minute walk around campus to unwind after classes.", now_str),
                (1, 0, "ChaiNotes_29", "Tea or coffee conversation", "Sat 4:00 PM", "Fresher who loves lo-fi music, books, and easy, non-judgmental chats.", now_str),
                (1, 0, "CodeStep_05", "Coding partner", "Tue & Thu 7:00 PM", "Also learning from scratch! Let's solve 2 easy problems together slowly.", now_str),
                (1, 1, "QuietCedar_01", "Group study", "Wed 5:30 PM", "Hosted by you: calm 1st-semester revision session in the reading room.", now_str),
            ],
        )
        cur.execute(
            "INSERT INTO buddy_requests (buddy_id, from_user_id, from_display, note, status, created_at) VALUES (?, ?, ?, ?, 'Pending', ?)",
            (5, 0, "AmberLeaf_16", "Hi! Would love to join your calm Wednesday revision session.", (now - timedelta(hours=2)).strftime("%Y-%m-%d %H:%M")),
        )

    cur.execute("SELECT COUNT(*) FROM study_room_presence")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO study_room_presence (campus_id, user_id, display_name, focus_topic, duration_mins, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            [
                (1, 0, "LeafReader_08", "Python Functions Practice", 25, now_str),
                (1, 0, "NightOwl_14", "Discrete Math Reading", 25, now_str),
                (1, 0, "CodeStep_05", "Java OOP Basics", 40, now_str),
            ],
        )

    # Seed Campus Activities
    cur.execute("SELECT COUNT(*) FROM challenges")
    if cur.fetchone()[0] == 0:
        cur.executemany(
            "INSERT INTO challenges (campus_id, title, description, when_text, participants_count) VALUES (?, ?, ?, ?, ?)",
            [
                (1, "Campus Golden Hour Photo Walk", "Take a relaxed 20-minute walk and notice one peaceful corner on campus—no streaks or competition.", "Saturday • 5:30 PM", 38),
                (1, "Screen-Free Tea & Sketch Break", "Step away from laptops for 25 minutes with music, tea, or a notebook.", "Sunday • 4:30 PM", 52),
                (1, "Quiet Library Study Hour", "Sit together in the quiet reading zone—say hi or stay silent, whatever feels comfortable.", "Weekdays • 6:00 PM", 64),
            ],
        )
        cur.execute("INSERT OR IGNORE INTO challenge_joins (user_id, challenge_id) VALUES (1, 2)")

    purge_expired_demo_accounts(conn)
    conn.commit()


def delete_user_records(conn: sqlite3.Connection, uid: int, keep_primary_demo: bool = False) -> None:
    """Remove all user-owned private and public content cleanly without leaving orphan rows."""
    conn.execute("DELETE FROM mood_checkins WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM reflection_turns WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM reflections WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM counsellor_requests WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM circle_memberships WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM campus_post_reactions WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM circle_post_reactions WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM challenge_joins WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM campus_replies WHERE user_id = ? OR post_id IN (SELECT id FROM campus_posts WHERE user_id = ?)", (uid, uid))
    conn.execute("DELETE FROM campus_post_reactions WHERE post_id IN (SELECT id FROM campus_posts WHERE user_id = ?)", (uid,))
    conn.execute("DELETE FROM campus_posts WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM circle_replies WHERE user_id = ? OR post_id IN (SELECT id FROM circle_posts WHERE user_id = ?)", (uid, uid))
    conn.execute("DELETE FROM circle_post_reactions WHERE post_id IN (SELECT id FROM circle_posts WHERE user_id = ?)", (uid,))
    conn.execute("DELETE FROM circle_posts WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM buddy_requests WHERE from_user_id = ? OR buddy_id IN (SELECT id FROM buddies WHERE owner_user_id = ?)", (uid, uid))
    conn.execute("DELETE FROM buddies WHERE owner_user_id = ?", (uid,))
    conn.execute("DELETE FROM study_room_presence WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM blocked_authors WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM password_reset_otps WHERE user_id = ?", (uid,))
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (uid,))
    if keep_primary_demo and uid == 1:
        conn.execute("UPDATE users SET onboarding_done = 0 WHERE id = 1")
    else:
        conn.execute("DELETE FROM users WHERE id = ?", (uid,))


def purge_expired_demo_accounts(conn: sqlite3.Connection | None = None) -> int:
    """Delete any temporary demo accounts (and all their data) whose 24-hour window has expired."""
    owns_conn = conn is None
    if conn is None:
        conn = get_connection()
    now_iso = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    expired = conn.execute(
        "SELECT id FROM users WHERE is_demo = 1 AND demo_expires_at != '' AND demo_expires_at <= ?",
        (now_iso,),
    ).fetchall()
    for row in expired:
        delete_user_records(conn, int(row["id"]))
    if owns_conn:
        if expired:
            conn.commit()
        conn.close()
    return len(expired)


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [dict(r) for r in rows]
