"""Moderation, crisis-nudge detection, recommendations, and reflection helper.

Follows PS 05 MindSpace rules:
- Never diagnose mental-health conditions or claim AI replaces therapists.
- Never rank or score users against one another.
- Never use addictive streaks or pressure users to disclose feelings.
"""

from __future__ import annotations

import copy
import json
import os
import random
import re
import urllib.error
import urllib.request
from typing import Any

BLOCKED_TERMS = {
    "loser",
    "idiot",
    "stupid",
    "worthless",
    "pathetic",
    "shut up",
    "kill yourself",
    "kys",
    "die",
    "ugly",
    "freak",
    "dumb",
    "trash",
    "moron",
    "harass",
    "bully",
    "creep",
    "slut",
    "whore",
    "bitch",
    "bastard",
    "asshole",
    "retard",
    "retarded",
    "chutiya",
    "madarchod",
    "bhenchod",
    "behenchod",
    "bhosdike",
    "gandu",
    "harami",
    "kamina",
    "randi",
    "saala",
    "mc",
    "bc",
}

EXPLICIT_OBJECTIONABLE_TERMS = {
    "sex",
    "sexy",
    "sexual",
    "porn",
    "porno",
    "pornography",
    "nude",
    "nudes",
    "nudity",
    "xxx",
    "nsfw",
    "boobs",
    "tits",
    "dick",
    "cock",
    "pussy",
    "penis",
    "vagina",
    "horny",
    "hookup",
    "masturbate",
    "orgasm",
    "blowjob",
    "handjob",
    "fuck",
    "fucking",
    "fucked",
    "fucker",
    "motherfucker",
    "shit",
    "bullshit",
    "cunt",
    "dickhead",
    "rape",
    "rapist",
    "molest",
}

DISTRESS_KEYWORDS = {
    "hopeless",
    "hurt myself",
    "harm myself",
    "kill myself",
    "end my life",
    "taking my life",
    "want to die",
    "wanna die",
    "don't want to live",
    "dont want to live",
    "self harm",
    "self-harm",
    "suicidal",
    "end it all",
    "end it",
    "suicide",
    "no reason to live",
    "cannot go on",
    "can't go on",
    "panic attack",
    "breakdown",
    "give up on life",
    "why do i exist",
    "why i am even exist",
    "why am i even exist",
    "why even exist",
    "why am i alive",
    "why should i live",
    "point of living",
    "pointless to live",
}

EXISTENTIAL_PATTERNS = (
    r"\bwhy\b.*\bexist",
    r"\bwhy\b.*\balive\b",
    r"\bwhat('?s| is) the point\b.*\b(life|living|anything|all)\b",
    r"\bno point\b.*\b(living|exist|going on|trying)\b",
    r"\bwish i wasn'?t here\b",
)


def _has_existential_or_crisis_distress(lowered: str) -> bool:
    if any(keyword in lowered for keyword in DISTRESS_KEYWORDS):
        return True
    return any(re.search(pat, lowered) for pat in EXISTENTIAL_PATTERNS)

ANONYMOUS_ADJECTIVES = [
    "Quiet",
    "Gentle",
    "Warm",
    "Calm",
    "Kind",
    "Soft",
    "Steady",
    "Hopeful",
    "Starry",
    "Breezy",
]

ANONYMOUS_NOUNS = [
    "Cloud",
    "Lantern",
    "River",
    "Cedar",
    "Pebble",
    "Sparrow",
    "Meadow",
    "Harbor",
    "Willow",
    "Horizon",
]

MOOD_RECOMMENDATIONS: dict[str, dict[str, Any]] = {
    "happy": {
        "label": "Happy",
        "headline": "Glad today feels bright. Want to pass some warmth around campus?",
        "summary": "Great days are a natural moment to connect with peers or join a casual activity—never any pressure.",
        "exercise": {
            "mode": "light",
            "title": "A Quiet Note for Bright Days",
            "line": "Enjoy what is going right today—carry this light energy into your evening without rushing.",
            "steps": [],
        },
        "cards": [
            {
                "title": "Share a Positive Moment in Campus Community",
                "desc": "Post a small win, a helpful study tip, or an encouraging note for fellow first-years.",
                "target_tab": "campus",
                "cta": "Open Campus Community",
            },
            {
                "title": "Connect in an Interest Circle",
                "desc": "Say hello in Coding and Technology, Music, or Art and Creativity.",
                "target_tab": "circles",
                "cta": "Browse Interest Circles",
            },
            {
                "title": "Join a Fun Campus Activity",
                "desc": "Find a tea/coffee chat or weekend campus walk on the Buddy Board.",
                "target_tab": "buddies",
                "cta": "Explore Buddies & Activities",
            },
        ],
    },
    "calm": {
        "label": "Calm",
        "headline": "Steady, grounded days are a great space to explore at your own pace.",
        "summary": "Choose whatever feels nourishing today—quiet reflection, a hobby circle, or casual company.",
        "exercise": {
            "mode": "light",
            "title": "A Quiet Note for Steady Days",
            "line": "Stay unhurried today—small calm steps build far more than forcing speed.",
            "steps": [],
        },
        "cards": [
            {
                "title": "Offer to Be a Quiet Study Buddy",
                "desc": "Sit alongside a classmate in the library—no small talk required.",
                "target_tab": "buddies",
                "cta": "View Buddy Board",
            },
            {
                "title": "Explore Interest Circles",
                "desc": "Join Reading, Coding, or Art and Creativity discussions.",
                "target_tab": "circles",
                "cta": "Explore Circles",
            },
            {
                "title": "Capture a Thought Privately",
                "desc": "Note what helped today feel steady in your private reflection space.",
                "target_tab": "reflect",
                "cta": "Open Private Reflection",
            },
        ],
    },
    "okay": {
        "label": "Okay",
        "headline": "An ordinary, neutral day is completely valid.",
        "summary": "You do not have to feel super motivated—pick something light and comfortable.",
        "exercise": {
            "mode": "light",
            "title": "A Gentle Reminder",
            "line": "Ordinary days still move you forward—one light task and a breather is plenty.",
            "steps": [],
        },
        "cards": [
            {
                "title": "Browse Campus Community",
                "desc": "Read everyday stories from hostel life, academics, and student experiences.",
                "target_tab": "campus",
                "cta": "Open Campus Community",
            },
            {
                "title": "Check Out Upcoming Campus Activities",
                "desc": "See casual, no-streak group sessions happening around campus.",
                "target_tab": "buddies",
                "cta": "See Activities",
            },
            {
                "title": "2-Minute Check-In Reflection",
                "desc": "Jot down one small thing on your mind privately.",
                "target_tab": "reflect",
                "cta": "Open Reflection Space",
            },
        ],
    },
    "stressed": {
        "label": "Stressed",
        "headline": "A lot seems to be pulling at your attention right now. Let's slow down.",
        "summary": "These supportive options help ease immediate tension—they are relaxation aids, not medical advice.",
        "exercise": {
            "mode": "grounding",
            "title": "1-Minute Box Breathing",
            "steps": [
                "Inhale slowly for 4 seconds as the circle expands",
                "Hold gently for 4 seconds and let your shoulders drop",
                "Exhale softly for 4 seconds to release tension",
                "Pause for 4 seconds—one calm task at a time",
            ],
        },
        "cards": [
            {
                "title": "Sort One Worry in Private Reflection",
                "desc": "Write down what feels urgent and separate one small manageable step.",
                "target_tab": "reflect",
                "cta": "Start Private Reflection",
            },
            {
                "title": "Vent Safely in Anonymous Space",
                "desc": "Express academic or personal pressure without revealing your identity.",
                "target_tab": "anonymous",
                "cta": "Enter Anonymous Space",
            },
            {
                "title": "Academics & Study Groups",
                "desc": "Connect with peers pacing through first-year coursework together.",
                "target_tab": "circles",
                "cta": "Open Study Circles",
            },
        ],
    },
    "sad": {
        "label": "Sad",
        "headline": "Heavy days happen, and you do not have to pretend everything is fine.",
        "summary": "Take things gently. Expressing privately, reading supportive peers, or reaching a human can help.",
        "exercise": {
            "mode": "grounding",
            "title": "Gentle Self-Kindness Reset",
            "steps": [
                "Take 3 slow, gentle breaths without forcing yourself to 'cheer up'",
                "Sip water or something warm, or step into fresh air for 3 minutes",
                "Remind yourself that tough days do not define your whole semester",
                "Send a short message to someone you trust or write privately below",
            ],
        },
        "cards": [
            {
                "title": "Gentle Private Reflection Prompt",
                "desc": "Talk through what feels heavy with your private AI reflection companion.",
                "target_tab": "reflect",
                "cta": "Open Reflection Space",
            },
            {
                "title": "Quiet Support in Anonymous Space",
                "desc": "Share honestly using a temporary alias and receive kind peer responses.",
                "target_tab": "anonymous",
                "cta": "Open Anonymous Space",
            },
            {
                "title": "Support & Counselling Pathways",
                "desc": "Easy access to verified 24x7 helplines and campus support options.",
                "target_tab": "support",
                "cta": "View Support Resources",
            },
        ],
    },
    "lonely": {
        "label": "Lonely",
        "headline": "Feeling alone even on a busy campus is more common than people admit.",
        "summary": "Low-pressure, one-on-one or small-circle connections often feel much easier than big crowds.",
        "exercise": {
            "mode": "grounding",
            "title": "Warm Connection & Comfort Reset",
            "steps": [
                "Take 3 steady breaths—feeling out of place in college is common, not a flaw",
                "Put on comforting music or spend 5 minutes in a quiet shared spot",
                "Send a quick 'thinking of you' message to someone from home",
                "Explore a low-pressure 1-on-1 Study or Walk Buddy whenever ready",
            ],
        },
        "cards": [
            {
                "title": "Find a Low-Pressure Campus Buddy",
                "desc": "Connect for quiet library study, a campus walk, or a casual tea/coffee chat.",
                "target_tab": "buddies",
                "cta": "Browse Buddy Board",
            },
            {
                "title": "Join a Welcoming Interest Circle",
                "desc": "Meet students who share your hobbies—from Coding to Music or Reading.",
                "target_tab": "circles",
                "cta": "Explore Interest Circles",
            },
            {
                "title": "Read Friendships & Campus Stories",
                "desc": "See how fellow students navigate adjusting to college.",
                "target_tab": "campus",
                "cta": "Open Campus Community",
            },
        ],
    },
    "overwhelmed": {
        "label": "Overwhelmed",
        "headline": "When everything hits at once, pause—you only need one tiny next step.",
        "summary": "Try the quick grounding reset below, take a short break, or talk things out safely.",
        "exercise": {
            "mode": "grounding",
            "title": "5-4-3-2-1 Grounding Reset",
            "steps": [
                "Notice 5 things you can see around your room or desk",
                "Notice 4 things you can physically feel (chair, floor, cool air)",
                "Notice 3 soft sounds nearby",
                "Take 2 slow breaths and step away from your screen for 5 minutes",
            ],
        },
        "cards": [
            {
                "title": "Unburden in Anonymous Space",
                "desc": "Let out what feels overwhelming without your name or profile attached.",
                "target_tab": "anonymous",
                "cta": "Open Anonymous Space",
            },
            {
                "title": "Private Thought Sorter",
                "desc": "Write freely in your private journal without any judgement.",
                "target_tab": "reflect",
                "cta": "Open Private Reflection",
            },
            {
                "title": "Access Human Support Resources",
                "desc": "Reach verified 24x7 helplines or request campus support anytime.",
                "target_tab": "support",
                "cta": "View Support & Helplines",
            },
        ],
    },
    "unsure": {
        "label": "Unsure",
        "headline": "Not knowing exactly what you feel yet is completely okay.",
        "summary": "You do not have to label everything right away—take a calm breath or browse softly.",
        "exercise": {
            "mode": "light",
            "title": "Zero-Pressure Reminder",
            "line": "Clarity often shows up after a small pause—explore whichever corner feels easiest right now.",
            "steps": [],
        },
        "cards": [
            {
                "title": "Sort Thoughts Privately",
                "desc": "Write whatever comes to mind without needing neat answers yet.",
                "target_tab": "reflect",
                "cta": "Open Private Reflection",
            },
            {
                "title": "Browse Campus Stories",
                "desc": "Read relatable experiences from peers navigating college life.",
                "target_tab": "campus",
                "cta": "Open Campus Community",
            },
            {
                "title": "Sit in Quiet Study Room",
                "desc": "Co-work silently with peers on a light 25-minute desk timer.",
                "target_tab": "buddies",
                "cta": "Visit Study Room",
            },
        ],
    },
    "skip": {
        "label": "Skipped",
        "headline": "Welcome back to your quiet corner on campus.",
        "summary": "Check-ins are always optional. Explore any part of MindSpace at your own comfort level.",
        "exercise": {
            "mode": "light",
            "title": "Quiet Corner Note",
            "line": "Take your time—browse, reflect, or step away whenever you want without any pressure.",
            "steps": [],
        },
        "cards": [
            {
                "title": "Anonymous Space",
                "desc": "Express feelings without exposing your identity to other students.",
                "target_tab": "anonymous",
                "cta": "Enter Anonymous Space",
            },
            {
                "title": "Campus Community",
                "desc": "Read discussions on college life, academics, and friendships.",
                "target_tab": "campus",
                "cta": "Open Community",
            },
            {
                "title": "Private Reflection",
                "desc": "Write private diary notes or reflect gently with AI prompts.",
                "target_tab": "reflect",
                "cta": "Open Reflections",
            },
        ],
    },
}


def generate_anonymous_alias() -> str:
    """Create a fresh non-identifying alias for Anonymous Space."""
    return f"{random.choice(ANONYMOUS_ADJECTIVES)} {random.choice(ANONYMOUS_NOUNS)} #{random.randint(10, 99)}"


def _normalize_obfuscated(text: str) -> str:
    """Normalize leetspeak / separator tricks (e.g., s.e.x, s*x, s e x, f**k) for safety checks."""
    low = text.lower()
    # Collapse single-letter separated patterns like "s e x" or "s.e.x" or "s-e-x" or "s_e_x"
    collapsed = re.sub(r"\b([a-z])(?:[\s.*_\-!|]+([a-z])){1,12}\b", lambda m: re.sub(r"[\s.*_\-!|]+", "", m.group(0)), low)
    deleet = (
        collapsed.replace("0", "o")
        .replace("1", "i")
        .replace("3", "e")
        .replace("4", "a")
        .replace("@", "a")
        .replace("$", "s")
        .replace("5", "s")
        .replace("!", "i")
    )
    # Remove punctuation inside words like f*ck, s*x (preserving spaces)
    cleaned_inner = re.sub(r"(?<=[a-z])[*_\-.]+(?=[a-z])", "", deleet)
    return f"{low} {collapsed} {cleaned_inner}"


def check_text_safety(text: str, allow_explicit: bool = False) -> dict[str, Any]:
    """Check user text for distress cues and objectionable/explicit/harassing language."""
    lowered = text.lower().strip()
    if not lowered:
        return {
            "allowed": False,
            "code": "empty_message",
            "reason": "Please write a message before submitting.",
            "show_helpline_nudge": False,
        }

    # Check first-person crisis/distress cues before generic blocked words (e.g., "want to die")
    # so students in distress receive helpline care rather than a moderation error.
    if _has_existential_or_crisis_distress(lowered):
        return {
            "allowed": True,
            "reason": None,
            "show_helpline_nudge": True,
        }

    if allow_explicit:
        return {
            "allowed": True,
            "reason": None,
            "show_helpline_nudge": False,
        }

    scan_corpus = _normalize_obfuscated(lowered)

    for term in EXPLICIT_OBJECTIONABLE_TERMS:
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, scan_corpus):
            return {
                "allowed": False,
                "code": "moderation_blocked",
                "flagged_category": "Explicit or Objectionable Content",
                "reason": (
                    "MindSpace AI Shield paused this message because it contains explicit or objectionable wording "
                    "not allowed in shared campus feeds, circles, comments, or anonymous spaces. "
                    "Please rephrase—or use your private reflection journal if you need an unfiltered private outlet."
                ),
                "show_helpline_nudge": False,
            }

    for term in BLOCKED_TERMS:
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, scan_corpus):
            return {
                "allowed": False,
                "code": "moderation_blocked",
                "flagged_category": "Harassment or Abusive Language",
                "reason": (
                    "MindSpace AI Shield paused this message to protect a kind, anti-bullying campus community. "
                    "Please rephrase without hurtful or abusive words."
                ),
                "show_helpline_nudge": False,
            }

    return {
        "allowed": True,
        "reason": None,
        "show_helpline_nudge": False,
    }


def _build_note_tailored_advice(mood: str, clean_note: str) -> dict[str, Any]:
    """Generate specific dashboard personalization from a student's optional check-in line."""
    low = clean_note.lower()
    themes = _detect_reflection_themes(clean_note)

    if any(w in low for w in ("quiz", "exam", "test", "viva", "dsa", "python", "java", "coding", "code", "lab", "assignment", "project")):
        is_present = any(w in low for w in ("present", "demo", "viva", "pitch", "interview", "speech"))
        return {
            "headline": (
                "Steady nerves before presenting—focus on sharing what you built simply."
                if is_present
                else "One small step beats staring at the whole syllabus or codebase at once."
            ),
            "summary": f'Personalized from your note ("{clean_note}"): break things into one 20-minute block first, with zero comparison pressure.',
            "cards": [
                {
                    "title": "Quiet Co-Work for Your Study / Task",
                    "desc": f'Sit quietly in the 25-minute Study Room alongside peers while tackling "{clean_note}".',
                    "target_tab": "buddies",
                    "cta": "Open Study Room",
                },
                {
                    "title": "Check Coding & Study Circles",
                    "desc": "Read calm beginner-friendly tips or ask peers in Coding and Technology / Study Groups.",
                    "target_tab": "circles",
                    "cta": "Visit Circles",
                },
                {
                    "title": "Unpack Nerves Privately",
                    "desc": "Draft opening lines or release exam pressure privately with the reflection companion.",
                    "target_tab": "reflect",
                    "cta": "Open Reflection",
                },
            ],
        }

    if "loneliness" in themes or "crowd_lonely" in themes or any(w in low for w in ("home", "homesick", "miss", "alone", "nobody", "no friend", "lonely")):
        return {
            "headline": "Feeling disconnected on campus is real—and you don't have to force loud crowds.",
            "summary": f'Based on your note ("{clean_note}"): gentle 1-on-1 connection or listening quietly can help today feel warmer.',
            "cards": [
                {
                    "title": "Find a Quiet Walk or Chai Buddy",
                    "desc": "Look for someone free for a casual walk or silent library company inside your campus.",
                    "target_tab": "buddies",
                    "cta": "Browse Buddies",
                },
                {
                    "title": "Speak Gently Under an Alias",
                    "desc": "Share what feels lonely without attaching your name in Anonymous Space.",
                    "target_tab": "anonymous",
                    "cta": "Open Anonymous Space",
                },
                {
                    "title": "Reflect Privately Without Judgement",
                    "desc": "Put missing home or social tiredness into words privately.",
                    "target_tab": "reflect",
                    "cta": "Open Reflection",
                },
            ],
        }

    if "good_day" in themes or any(w in low for w in ("walk", "music", "tea", "chai", "good", "great", "happy", "solved", "proud", "relaxed", "peaceful")):
        return {
            "headline": "Hold onto what helped today feel steadier.",
            "summary": f'From your note ("{clean_note}"): small grounding rituals like this are worth noticing and repeating kindly.',
            "exercise": {
                "mode": "light",
                "title": "Personal Note Worth Remembering",
                "line": f'Today you noted: "{clean_note}" — let yourself appreciate that win without rushing to the next chore.',
                "steps": [],
            },
            "cards": [
                {
                    "title": "Share a Bright Campus Moment",
                    "desc": "Pass encouragement to classmates who might need a reminder things get lighter.",
                    "target_tab": "campus",
                    "cta": "Open Campus Community",
                },
                {
                    "title": "Save This in Your Private Journal",
                    "desc": "Record what actually helped today so you can look back on harder days.",
                    "target_tab": "reflect",
                    "cta": "Save in Reflection",
                },
                {
                    "title": "Explore an Interest Circle",
                    "desc": "Enjoy casual stories in Music, Reading, Fitness, or Art and Creativity.",
                    "target_tab": "circles",
                    "cta": "Explore Circles",
                },
            ],
        }

    if "burnout" in themes or any(w in low for w in ("sleep", "tired", "exhaust", "drain", "overwhelm", "headache", "heavy", "break", "stress")):
        return {
            "headline": "You deserve real rest before pushing through the rest of the day.",
            "summary": f'From your note ("{clean_note}"): lower the volume on non-urgent tasks and give your nervous system 5 quiet minutes.',
            "cards": [
                {
                    "title": "Unload Worry Anonymously",
                    "desc": "Put heavy feelings down gently under a temporary rotating alias.",
                    "target_tab": "anonymous",
                    "cta": "Open Anonymous Space",
                },
                {
                    "title": "Sort What Can Wait Privately",
                    "desc": "Separate tonight's non-negotiables from noise in your Private Reflection space.",
                    "target_tab": "reflect",
                    "cta": "Sort Thoughts",
                },
                {
                    "title": "Verified Support & Campus Care",
                    "desc": "Keep 24x7 human support and campus wellness hours one click away.",
                    "target_tab": "support",
                    "cta": "View Support",
                },
            ],
        }

    # Generic custom note: still honor their exact 1-line note openly in Home Dashboard!
    return {
        "headline": f'Keeping "{clean_note[:72]}{"..." if len(clean_note) > 72 else ""}" in mind today.',
        "summary": "Your dashboard reflects what you checked in with—move gently toward whichever space feels easiest right now.",
    }


def get_recommendations_for_mood(mood: str, note: str = "") -> dict[str, Any]:
    """Return supportive, non-diagnostic dashboard recommendations personalized by mood and optional note."""
    base = copy.deepcopy(MOOD_RECOMMENDATIONS.get(mood, MOOD_RECOMMENDATIONS["skip"]))
    clean_note = re.sub(r"\s+", " ", str(note or "")).strip()[:160]
    if not clean_note:
        base["note_echo"] = ""
        base["note_personalized"] = False
        return base

    tailored = _build_note_tailored_advice(mood, clean_note)
    base["note_echo"] = clean_note
    base["note_personalized"] = True
    if tailored.get("headline"):
        base["headline"] = tailored["headline"]
    if tailored.get("summary"):
        base["summary"] = tailored["summary"]
    if tailored.get("exercise"):
        base["exercise"] = tailored["exercise"]
    if tailored.get("cards"):
        base["cards"] = tailored["cards"]
    return base


_BASE_DIR = os.path.dirname(os.path.abspath(__file__))
_ENV_PATH = os.path.join(_BASE_DIR, ".env")

_SYSTEM_COMPANION_PROMPT = (
    "You are MindSpace's private student reflection companion inside an Indian & global college wellbeing platform.\n"
    "Voice & style:\n"
    "- Speak naturally, warmly, and directly like a calm, perceptive listener—NEVER sound like a scripted checklist or customer-support bot.\n"
    "- Respond directly to what the student just asked or shared in natural conversational English (match Hinglish gently if they write in Hinglish).\n"
    "- NEVER quote their short questions awkwardly back at them (e.g., avoid 'around \"what should i do\"') and NEVER repeat stiff openers like 'Thank you for putting your thoughts into words'.\n"
    "- Keep replies focused and human (2-4 natural sentences), practical or grounding when helpful, and ask at most 1 genuine follow-up question.\n"
    "- Safety boundaries: never diagnose medical/mental-health conditions, never prescribe treatment, and never claim to replace human connection.\n"
    "- If someone expresses despair, hopelessness, numbness, self-harm risk, or questions why they exist, respond with genuine care and warmly remind them real human support exists (trusted friends/family, campus support, or free 24x7 Tele-MANAS at 14416 in India)."
)


def _read_dotenv() -> dict[str, str]:
    """Read local .env file values without failing if missing or unreadable."""
    env_map: dict[str, str] = {}
    if not os.path.exists(_ENV_PATH):
        return env_map
    try:
        with open(_ENV_PATH, "r", encoding="utf-8") as f:
            for raw_line in f:
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if k:
                    env_map[k] = v
    except OSError:
        pass
    return env_map


def _get_cfg(key: str, default: str = "") -> str:
    val = (os.environ.get(key) or "").strip()
    if val:
        return val
    return (_read_dotenv().get(key) or default).strip()


def _mask_secret(raw: str) -> str:
    s = raw.strip()
    if len(s) <= 8:
        return "****" if s else ""
    return f"{s[:4]}...{s[-4:]}"


def get_ai_status() -> dict[str, Any]:
    """Return active AI provider configuration status without leaking full keys."""
    gemini_key = _get_cfg("GEMINI_API_KEY") or _get_cfg("GOOGLE_API_KEY")
    if gemini_key:
        return {
            "provider": "gemini",
            "configured": True,
            "model": _get_cfg("GEMINI_MODEL", "gemini-2.5-flash"),
            "masked_key": _mask_secret(gemini_key),
            "label": "Gemini Live AI",
        }
    groq_key = _get_cfg("GROQ_API_KEY")
    if groq_key:
        return {
            "provider": "groq",
            "configured": True,
            "model": _get_cfg("GROQ_MODEL", "llama-3.3-70b-versatile"),
            "masked_key": _mask_secret(groq_key),
            "label": "Groq Live AI",
        }
    openai_key = _get_cfg("OPENAI_API_KEY")
    if openai_key:
        return {
            "provider": "openai",
            "configured": True,
            "model": _get_cfg("OPENAI_MODEL", "gpt-4o-mini"),
            "masked_key": _mask_secret(openai_key),
            "label": "OpenAI Live AI",
        }
    ollama_model = _get_cfg("OLLAMA_MODEL")
    if ollama_model:
        return {
            "provider": "ollama",
            "configured": True,
            "model": ollama_model,
            "masked_key": "local",
            "label": f"Local Ollama ({ollama_model})",
        }
    return {
        "provider": "offline_adaptive",
        "configured": False,
        "model": "none",
        "masked_key": "",
        "label": "Offline Adaptive Companion (No API key set)",
    }


def save_ai_config_local(provider: str, api_key: str, model: str = "") -> tuple[bool, str]:
    """Persist API provider config into gitignored local .env and live process env."""
    prov = (provider or "gemini").strip().lower()
    key = (api_key or "").strip()
    mod = (model or "").strip()
    key_var = {
        "gemini": "GEMINI_API_KEY",
        "groq": "GROQ_API_KEY",
        "openai": "OPENAI_API_KEY",
        "ollama": "OLLAMA_MODEL",
    }.get(prov)
    if not key_var:
        return False, "Unsupported AI provider. Choose gemini, groq, openai, or ollama."
    if prov != "ollama" and len(key) < 10:
        return False, "Please paste a valid API key."

    if prov == "ollama":
        os.environ["OLLAMA_MODEL"] = mod or key or "llama3.2"
        updates = {"OLLAMA_MODEL": os.environ["OLLAMA_MODEL"]}
    else:
        os.environ[key_var] = key
        updates = {key_var: key}
        if mod:
            mvar = f"{prov.upper()}_MODEL"
            os.environ[mvar] = mod
            updates[mvar] = mod

    existing = _read_dotenv()
    existing.update(updates)
    try:
        with open(_ENV_PATH, "w", encoding="utf-8") as f:
            f.write("# Local MindSpace secrets (gitignored — never committed)\n")
            for k, v in existing.items():
                f.write(f"{k}={v}\n")
        return True, f"Saved {prov} configuration locally and activated live."
    except OSError as exc:
        return True, f"Activated in memory (could not write .env: {exc}). Set {key_var} in Vercel Env Vars for production."


def is_gemini_configured() -> bool:
    return bool(get_ai_status()["configured"])


def _call_gemini_rest(key: str, model: str, user_text: str, history: list[dict[str, str]]) -> str | None:
    contents = []
    for item in history[-10:]:
        role = "model" if item.get("role") == "assistant" else "user"
        txt = str(item.get("content") or "").strip()
        if txt:
            contents.append({"role": role, "parts": [{"text": txt}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    payload = {
        "systemInstruction": {"parts": [{"text": _SYSTEM_COMPANION_PROMPT}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.75, "maxOutputTokens": 420},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=14) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        candidates = data.get("candidates") or []
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            if parts and parts[0].get("text"):
                return parts[0]["text"].strip()
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, json.JSONDecodeError):
        return None
    return None


def _call_openai_compat(url: str, key: str, model: str, user_text: str, history: list[dict[str, str]]) -> str | None:
    messages: list[dict[str, str]] = [{"role": "system", "content": _SYSTEM_COMPANION_PROMPT}]
    for item in history[-10:]:
        role = "assistant" if item.get("role") == "assistant" else "user"
        txt = str(item.get("content") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})
    messages.append({"role": "user", "content": user_text})

    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    payload = {"model": model, "messages": messages, "temperature": 0.75, "max_tokens": 380}
    req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=14) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        choices = data.get("choices") or []
        if choices:
            msg = choices[0].get("message", {}).get("content", "")
            if msg:
                return msg.strip()
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, json.JSONDecodeError):
        return None
    return None


def _call_ollama_chat(model: str, user_text: str, history: list[dict[str, str]]) -> str | None:
    host = _get_cfg("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    messages = [{"role": "system", "content": _SYSTEM_COMPANION_PROMPT}]
    for item in history[-10:]:
        role = "assistant" if item.get("role") == "assistant" else "user"
        txt = str(item.get("content") or "").strip()
        if txt:
            messages.append({"role": role, "content": txt})
    messages.append({"role": "user", "content": user_text})
    payload = {"model": model, "messages": messages, "stream": False}
    req = urllib.request.Request(
        f"{host}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=18) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        txt = data.get("message", {}).get("content", "")
        return txt.strip() if txt else None
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, json.JSONDecodeError):
        return None


def _call_gemini_if_configured(user_text: str, history: list[dict[str, str]] | None = None) -> tuple[str | None, str]:
    """Call configured live LLM provider (Gemini, Groq, OpenAI, or Ollama) with multi-turn chat history."""
    hist = history or []
    gemini_key = _get_cfg("GEMINI_API_KEY") or _get_cfg("GOOGLE_API_KEY")
    if gemini_key:
        pref_model = _get_cfg("GEMINI_MODEL", "gemini-2.5-flash")
        for m in dict.fromkeys([pref_model, "gemini-2.5-flash", "gemini-2.0-flash"]):
            reply = _call_gemini_rest(gemini_key, m, user_text, hist)
            if reply:
                return reply, "gemini"

    groq_key = _get_cfg("GROQ_API_KEY")
    if groq_key:
        reply = _call_openai_compat(
            "https://api.groq.com/openai/v1/chat/completions",
            groq_key,
            _get_cfg("GROQ_MODEL", "llama-3.3-70b-versatile"),
            user_text,
            hist,
        )
        if reply:
            return reply, "groq"

    openai_key = _get_cfg("OPENAI_API_KEY")
    if openai_key:
        reply = _call_openai_compat(
            _get_cfg("OPENAI_BASE_URL", "https://api.openai.com/v1/chat/completions"),
            openai_key,
            _get_cfg("OPENAI_MODEL", "gpt-4o-mini"),
            user_text,
            hist,
        )
        if reply:
            return reply, "openai"

    ollama_model = _get_cfg("OLLAMA_MODEL")
    if ollama_model:
        reply = _call_ollama_chat(ollama_model, user_text, hist)
        if reply:
            return reply, "ollama"

    return None, ""


def test_live_ai_connection() -> dict[str, Any]:
    """Test configured live AI connection with a gentle one-line check."""
    status = get_ai_status()
    if not status["configured"]:
        return {
            "ok": False,
            "status": status,
            "error": "No AI API key configured yet. Add GEMINI_API_KEY (free on Google AI Studio) or GROQ_API_KEY above.",
        }
    reply, source = _call_gemini_if_configured("I feel overwhelmed with classes and don't know what to tackle first.")
    if reply:
        return {"ok": True, "status": status, "source": source, "sample_reply": reply}
    return {
        "ok": False,
        "status": status,
        "error": f"Key saved for {status['provider']}, but the live request could not reach the API (check key validity or network/sandbox access).",
    }


def _extract_focus_snippet(text: str) -> str:
    """Extract a concise, readable phrase from user input so replies feel directly attentive."""
    cleaned = re.sub(r"\s+", " ", str(text or "")).strip().strip(".!?\"'")
    if not cleaned:
        return "what you're carrying right now"
    words = cleaned.split()
    if len(words) > 12:
        return " ".join(words[:11]) + "..."
    return cleaned


def _detect_reflection_themes(text: str) -> set[str]:
    low = text.lower()
    themes: set[str] = set()
    # exact: full words/phrases (\bterm\b); prefix: word-start stems (\bstem)
    rules: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
        "existential": (
            ("why do i exist", "why i am even exist", "why am i even exist", "why even exist", "why am i alive", "why am i here", "pointless", "meaning of life", "matter to anyone", "no purpose"),
            ("exist", "meaningless", "worthless"),
        ),
        "bot_feedback": (
            ("like a bot", "like bot", "just a bot", "not ai", "robotic", "not helping", "generic reply", "same reply", "canned"),
            ("robot",),
        ),
        "greeting": (
            ("hi", "hello", "hey", "hiya"),
            (),
        ),
        "presentation": (
            ("project demo", "live demo", "class demo", "pitch", "viva", "stage", "audience", "slides"),
            ("present", "project", "interview", "speak", "speech", "judge"),
        ),
        "nervous": (
            (),
            ("nerv", "anxi", "anxio", "worr", "scare", "afraid", "fear", "panic", "tense", "jitter", "butterfl", "shaking", "feling"),
        ),
        "crowd_lonely": (
            ("around people", "in a crowd", "full of people", "with people", "nobody knows me", "no one knows me", "even when"),
            ("surrounded", "crowded"),
        ),
        "loneliness": (
            ("left out", "nobody understands", "no one understands"),
            ("understand", "lonely", "alone", "introvert", "friend", "nobody", "no one"),
        ),
        "relationships": (
            ("broke up", "break up", "heartbreak", "crush", "boyfriend", "girlfriend", "partner", "fight with", "argument", "ghosted", "ignored me"),
            ("relationship", "breakup"),
        ),
        "exam_fail": (
            ("bad grade", "low marks", "did badly", "messed up", "flunk", "failed", "failing", "fail"),
            ("backlog", "bombed"),
        ),
        "academics": (
            ("code", "coding", "python", "java", "marks", "grade", "quiz", "test", "dsa", "debug"),
            ("exam", "behind", "study", "assign", "semester", "course", "syllabus"),
        ),
        "family": (
            ("home", "mom", "dad", "fee", "fees", "hostel"),
            ("family", "parent", "mother", "father", "money", "homesick", "roommate"),
        ),
        "confused": (
            ("unsure", "don't know", "dont know", "what should i do", "direction", "career", "future", "lost", "meaning"),
            ("confus", "uncertain"),
        ),
        "burnout": (
            ("tired", "sleep", "insomnia", "drain", "headache", "heavy", "sleepy"),
            ("exhaust", "burnout", "overwhelm"),
        ),
        "sadness": (
            ("sad", "cry", "down", "low", "hurt", "crying", "empty", "numb"),
            ("disappoint", "hopeless", "guilt"),
        ),
        "good_day": (
            ("good day", "great day", "best day", "really good", "happy", "proud", "excited", "passed", "solved", "won", "relieved", "smiled", "wonderful"),
            ("gratef", "thankf"),
        ),
        "positive": (
            ("yes", "try", "better", "calm", "okay", "ok", "good", "ready", "helped"),
            ("thank",),
        ),
        "stuck": (
            ("still", "hard", "can't", "cant", "stuck", "not working", "worse", "so much"),
            (),
        ),
    }
    for theme, (exact_terms, prefix_terms) in rules.items():
        if any(re.search(rf"\b{re.escape(t)}\b", low) for t in exact_terms) or any(
            re.search(rf"\b{re.escape(p)}", low) for p in prefix_terms
        ):
            themes.add(theme)
    return themes


def _pick_non_repeating(candidates: list[str], prior_assistant: list[str]) -> str:
    """Choose the first reply candidate not already used in recent companion turns."""
    prev_set = {p.strip() for p in prior_assistant if p}
    for c in candidates:
        if c.strip() not in prev_set:
            return c
    return candidates[0]


def _build_local_companion_reply(user_text: str, prior: list[dict[str, str]]) -> str:
    user_turns = [h.get("content", "") for h in prior if h.get("role") == "user"]
    assistant_turns = [h.get("content", "") for h in prior if h.get("role") == "assistant"]
    follow_up_count = len(user_turns)
    cur = _detect_reflection_themes(user_text)
    ctx = set(cur)
    for msg in user_turns:
        ctx |= _detect_reflection_themes(msg)
    low = user_text.lower().strip()
    snippet = _extract_focus_snippet(user_text)
    is_question = "?" in user_text or bool(
        re.match(r"^(why|how|what|when|where|who|should|can|could|tell me|is there|am i)\b", low)
    )

    # Pure short greeting
    if "greeting" in cur and len(low.split()) <= 3 and len(cur) == 1:
        return _pick_non_repeating(
            [
                "Hey there—I'm here to listen whenever you want to talk something through. How is your day feeling right now?",
                "Hi. You have a quiet space here without any rush—what's been on your mind today?",
            ],
            assistant_turns,
        )

    # User calls out robotic / unhelpful prior response
    if "bot_feedback" in cur:
        return _pick_non_repeating(
            [
                "Fair point—that sounded way too scripted. Let me drop the generic checklist: tell me bluntly in one messy line what is actually bothering you right now.",
                "You're right to call that out. Let's step away from generic advice—what is the actual situation weighing on your head right now?",
            ],
            assistant_turns,
        )

    # Existential distress or questioning one's existence/worth (high empathy + direct response)
    if "existential" in cur or ("existential" in ctx and is_question):
        if follow_up_count == 0:
            return (
                "Questioning why you even exist usually happens when exhaustion, pain, or numbness quietly pile up—not because you don't matter. "
                "Your worth doesn't vanish on heavy, tired days. "
                "If hearing a calm human voice right now could help, Tele-MANAS (14416, free 24x7) or someone close is worth reaching out to—or tell me honestly, did something happen recently that sparked this?"
            )
        return _pick_non_repeating(
            [
                "I hear you asking that seriously again, and I won't brush past it with empty reassurance. "
                "When college pressure, loneliness, or numbness pile up without an outlet, the mind starts questioning the point of everything—not because life has no value, but because you are overloaded and shouldn't carry this alone. "
                "Could you talk to one real person tonight (a trusted friend, family member, campus counsellor, or free 24x7 helpline Tele-MANAS at 14416), or share what kind of weight made today feel like this?",
                "Asking why you even exist is a sign of how deeply drained or unseen you might feel right now—and you don't need to prove why you deserve to be here. "
                "Sometimes just sitting through one hard evening with human support instead of staying trapped in your own thoughts changes what tomorrow feels like. Have you felt alone with this for a few days, or did something hit tonight?",
            ],
            assistant_turns,
        )

    # First-turn directly tailored responses
    if follow_up_count == 0:
        if "good_day" in cur and not (cur & {"nervous", "sadness", "exam_fail", "burnout", "family"}):
            return (
                "I'm really glad today went well! Days like this deserve a moment to soak in. "
                "What happened today that felt especially good or relieving?"
            )
        if ("exam_fail" in cur or "academics" in cur) and ("family" in cur or "parent" in low) and ("nervous" in cur or "scare" in low or "fail" in low):
            return (
                "It sounds like the exam result itself hurts, and you're also carrying real fear about how your parents might react. "
                "Having both weights at the same time is exhausting. What worries you most about telling them?"
            )
        if "exam_fail" in cur:
            return (
                "Falling short on an exam after you've been trying stings deeply. "
                "One test result reflects one moment under pressure, not your capability as a student. "
                "When the sting settles a bit, do you feel more like venting what happened or planning one small recovery step?"
            )
        if "presentation" in cur and ("nervous" in cur or "sadness" in cur or "burnout" in cur):
            return (
                "Feeling nervous before presenting a project you worked hard on makes complete sense—it shows you care about your work. "
                "Try dropping your shoulders and taking three slow exhales while picturing explaining just your opening line to one friendly face. "
                "Which part triggers the nerves most: the first 30 seconds, forgetting details, or Q&A?"
            )
        if "presentation" in cur:
            return (
                "Preparing to present takes real energy, even when you know your topic well. "
                "You do not have to sound overly rehearsed—clear honesty about what you built resonates better than perfection. "
                "Would jotting down your opening two lines right here make it feel steadier?"
            )
        if "relationships" in cur:
            return (
                "Dealing with tension or hurt with someone you care about throws off focus for everything else too. "
                "Giving yourself a little breathing room before trying to fix it all at once protects your clarity. "
                "Are you feeling mostly hurt, frustrated, or unsure how to talk to them next?"
            )
        if "crowd_lonely" in cur or ("loneliness" in cur and any(k in low for k in ("surrounded", "around", "people", "crowd", "class"))):
            return (
                "Being surrounded by classmates while still feeling completely unseen is uniquely exhausting—noise isn't connection. "
                "Have you found even one low-pressure spot or person on campus where you don't feel like you have to perform?"
            )
        if "nervous" in cur:
            return (
                "When nerves build up, your body responds as if everything needs fixing at once. "
                "Try dropping your shoulders and taking a slow 4-second inhale followed by a longer 6-second exhale. "
                "What specific moment or worry is driving those nerves right now?"
            )
        if re.search(r"^(what should i do|what do i do|what can i do|idk|i don'?t know|help me|what next)\b", low) and len(low.split()) <= 7:
            return (
                "It's hard sitting with that stuck feeling when your next move isn't obvious. "
                "Give me the short version of what's happening—is this about classes/work, something personal with people around you, or just feeling overwhelmed overall?"
            )
        if "confused" in cur:
            return (
                "Feeling stuck without clear direction drains quiet energy fast. "
                "We don't have to solve everything at once—tell me which area feels foggiest right now: studies/career, a personal situation, or daily routine?"
            )
        if "loneliness" in cur:
            return (
                "Feeling disconnected on a campus full of people your own age is genuinely hard, especially when everyone else looks like they already have a group. "
                "You don't have to force yourself into loud circles just to belong. "
                "What would feel easier right now: a quiet study companion, an honest conversation, or simply getting feelings off your chest?"
            )
        if "academics" in cur:
            return (
                "Comparing your learning speed against classmates in coding or coursework wears anyone down fast. "
                "Skill builds in quiet, bumpy repetitions—not overnight. "
                "What is one tiny 20-minute piece you could touch today without judging the whole course?"
            )
        if "family" in cur:
            return (
                "Carrying family expectations, financial weight, or hostel homesickness alongside classes takes real quiet resilience. "
                "What feels heaviest about things with home or family right now?"
            )
        if "burnout" in cur:
            return (
                "Your mind and body sound like they have been running on empty. Stepping back to rest is maintenance, not falling behind. "
                "What is one expectation on your list today that can wait until tomorrow without any harm?"
            )
        if "sadness" in cur:
            return (
                "Carrying a heavy mood quietly by yourself takes a real toll, and you don't have to force cheerfulness right now. "
                "Would resting quietly, stepping outside for fresh air, or talking to someone you trust feel kinder tonight?"
            )
        if is_question:
            return (
                "That sounds like something you've been turning over quietly for a while. "
                "What happened today or this week that brought this question to the surface?"
            )
        return (
            "It sounds like this has been sitting heavily on your mind. "
            "If you want to unpack it slowly, what part of what's happening feels most draining right now?"
        )

    # Multi-turn follow-up responses carrying direct conversation context & non-repetition
    if follow_up_count >= 3 and "good_day" not in cur and "positive" not in cur and "existential" not in cur:
        return _pick_non_repeating(
            [
                "You've given honest words to several heavy layers already—you don't need to untangle every answer tonight. "
                "Stepping away from the screen for water, fresh air, or texting a trusted friend can help your head settle.",
                "We've unpacked quite a bit together here. Give yourself permission to rest for tonight—things often look clearer after sleep or a short walk.",
            ],
            assistant_turns,
        )

    if "good_day" in cur or ("positive" in cur and "nervous" not in cur and "stuck" not in cur and "sadness" not in cur):
        if "presentation" in ctx:
            return "That sounds steady and well grounded. Stick to your natural voice, trust what you actually built, and pause gently to breathe between points."
        if "exam_fail" in ctx or "family" in ctx:
            return "Approaching that conversation calmly and honestly takes courage—sharing a next step alongside the news usually lowers the tension on both sides."
        return "Holding onto bright moments like this builds real steadiness—enjoy the rest of your evening without overplanning tomorrow."

    if "exam_fail" in ctx and ("family" in ctx or "parent" in low or "angry" in low or "disappoint" in low):
        return (
            "Worrying about disappointing your parents can hurt even more than the grade itself. "
            "It often helps to pair honesty about what happened with one concrete plan for what you'll adjust next week. "
            "Would drafting your opening sentence here make it easier to say?"
        )

    if ("nervous" in cur or "stuck" in cur) and "presentation" in ctx:
        return (
            "Pre-demo adrenaline feels intense because you care about doing well, not because you're unprepared. "
            "Take two 4-second inhales and 6-second exhales right now—listeners just want to understand your idea, not watch perfection."
        )

    if "crowd_lonely" in ctx or "loneliness" in ctx:
        return _pick_non_repeating(
            [
                "Smiling through crowded classes when you feel disconnected inside drains energy fast. "
                "Instead of big groups, sitting once in the Quiet Study Room or picking one small Interest Circle lets real comfort form slowly.",
                "Being lonely around people isn't a flaw in you—it usually just means you haven't met peers on your quiet wavelength yet. What kind of low-pressure meetup would feel easiest to try this week?",
            ],
            assistant_turns,
        )

    if "nervous" in cur:
        return _pick_non_repeating(
            [
                "Saying it out loud takes away part of its grip. Drop your shoulders, unclench your jaw, and breathe out longer than you breathe in. "
                "What is one small 10-minute action inside your control right now?",
                "When nerves keep looping, shrinking your focus to just the next hour—water, one note, one calm breath—helps break the spiral.",
            ],
            assistant_turns,
        )

    if "academics" in ctx or is_question:
        if is_question:
            return _pick_non_repeating(
                [
                    "When everything feels muddled, the answer usually doesn't show up all at once—it starts by narrowing down what hurts or feels blocked first. Is the bigger weight right now practical pressure, emotional stress, or exhaustion?",
                    "If we take pressure off figuring out the whole long-term answer tonight, what single concrete change would make tomorrow feel 10% lighter?",
                ],
                assistant_turns,
            )
        return _pick_non_repeating(
            [
                "Trying to catch up in every subject at once triggers instant shutdown. Pick just one tiny file, concept, or question for 15 minutes cleanly—nothing else tonight.",
                "Steady small sessions beat guilt-filled marathons every time. Could you drop everything except one tiny step right now?",
            ],
            assistant_turns,
        )

    return _pick_non_repeating(
        [
            "Without judging yourself for how today feels, what do you think you need most tonight: rest, honest venting, or a little company?",
            "When thoughts stay tangled even after talking once, calling someone you trust—or taking 10 quiet screen-free minutes—often clears the static better than thinking harder.",
        ],
        assistant_turns,
    )


def generate_reflection_reply(user_text: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Generate an empathetic, non-clinical single or multi-turn reflection response."""
    lowered = user_text.lower().strip()
    explicit_self_harm = any(
        kw in lowered
        for kw in (
            "hurt myself",
            "harm myself",
            "kill myself",
            "end my life",
            "taking my life",
            "want to die",
            "wanna die",
            "don't want to live",
            "dont want to live",
            "self harm",
            "self-harm",
            "suicidal",
            "end it all",
            "suicide",
            "no reason to live",
            "give up on life",
        )
    )
    if explicit_self_harm:
        return {
            "reply": (
                "Thank you for trusting this private space with something so heavy. You do not have to carry "
                "this alone—MindSpace is a reflection tool, not professional care, so please reach out "
                "to a real person right now. Open the Support tab or call Tele-MANAS (14416) / Kiran (1800-599-0019) "
                "for free, confidential 24x7 support."
            ),
            "show_helpline_nudge": True,
            "source": "safety_support",
        }

    safety = check_text_safety(user_text, allow_explicit=True)
    show_nudge = bool(safety.get("show_helpline_nudge"))

    ai_reply, ai_source = _call_gemini_if_configured(user_text, history=history)
    if ai_reply:
        return {
            "reply": ai_reply,
            "show_helpline_nudge": show_nudge,
            "source": ai_source or "gemini",
        }

    reply = _build_local_companion_reply(user_text, history or [])
    return {
        "reply": reply,
        "show_helpline_nudge": show_nudge,
        "source": "offline_adaptive",
    }
