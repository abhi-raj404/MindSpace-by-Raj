"""Moderation, crisis-nudge detection, recommendations, and reflection helper.

Follows PS 05 MindSpace rules:
- Never diagnose mental-health conditions or claim AI replaces therapists.
- Never rank or score users against one another.
- Never use addictive streaks or pressure users to disclose feelings.
"""

from __future__ import annotations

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
}

DISTRESS_KEYWORDS = {
    "hopeless",
    "hurt myself",
    "self harm",
    "self-harm",
    "end it",
    "suicide",
    "no reason to live",
    "cannot go on",
    "can't go on",
    "panic attack",
    "breakdown",
    "give up on life",
}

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


def check_text_safety(text: str) -> dict[str, Any]:
    """Check user text for bullying/harassment and distress cues."""
    lowered = text.lower().strip()
    if not lowered:
        return {
            "allowed": False,
            "reason": "Please write a message before submitting.",
            "show_helpline_nudge": False,
        }

    for term in BLOCKED_TERMS:
        pattern = r"\b" + re.escape(term) + r"\b"
        if re.search(pattern, lowered):
            return {
                "allowed": False,
                "reason": (
                    "MindSpace protects a kind, anti-bullying community. "
                    "Please rephrase without hurtful or harassing language."
                ),
                "show_helpline_nudge": False,
            }

    distress_hit = any(keyword in lowered for keyword in DISTRESS_KEYWORDS)
    return {
        "allowed": True,
        "reason": None,
        "show_helpline_nudge": distress_hit,
    }


def get_recommendations_for_mood(mood: str) -> dict[str, Any]:
    """Return supportive, non-diagnostic dashboard recommendations for a mood."""
    return MOOD_RECOMMENDATIONS.get(mood, MOOD_RECOMMENDATIONS["skip"])


def is_gemini_configured() -> bool:
    return bool((os.environ.get("GEMINI_API_KEY") or "").strip())


def _call_gemini_if_configured(user_text: str, history: list[dict[str, str]] | None = None) -> str | None:
    """Optionally call Gemini API when GEMINI_API_KEY is configured in environment."""
    key = (os.environ.get("GEMINI_API_KEY") or "").strip()
    if not key:
        return None

    history_block = ""
    if history:
        recent = history[-6:]
        lines = []
        for item in recent:
            speaker = "Student" if item.get("role") == "user" else "Companion"
            lines.append(f"{speaker}: {item.get('content', '')}")
        history_block = "Recent reflection thread:\n" + "\n".join(lines) + "\n\n"

    prompt = (
        "You are MindSpace's gentle student reflection companion.\n"
        f"{history_block}"
        f'Student\'s latest message: "{user_text}"\n\n'
        "Strict rules:\n"
        "1. Never diagnose mental-health conditions or give medical advice.\n"
        "2. Never pretend to be a therapist, doctor, or replacement for human relationships.\n"
        "3. Never encourage unhealthy dependency—keep replies brief (2-3 calm sentences).\n"
        "4. Acknowledge what they specifically wrote, ask at most 1 gentle reflective question OR suggest 1 tiny practical step, rest, or human/campus connection.\n"
        "5. If they seem in severe distress, encourage speaking with a trusted person, campus support, "
        "or verified helplines (such as Tele-MANAS 14416 in India)."
    )

    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.6, "maxOutputTokens": 220},
    }
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"gemini-2.5-flash:generateContent?key={key}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        candidates = data.get("candidates") or []
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            if parts and parts[0].get("text"):
                return parts[0]["text"].strip()
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, KeyError, json.JSONDecodeError):
        return None
    return None


def _detect_reflection_themes(text: str) -> set[str]:
    low = text.lower()
    themes: set[str] = set()
    rules = {
        "presentation": ("present", "project", "pitch", "viva", "interview", "stage", "speak", "speech", "demo", "judge", "audience"),
        "nervous": ("nerv", "anxi", "anxio", "worr", "scare", "afraid", "fear", "panic", "tense", "jitter", "butterfl", "shaking"),
        "loneliness": ("understand", "lonely", "alone", "left out", "introvert", "friend", "nobody", "no one"),
        "academics": ("exam", "code", "coding", "python", "java", "marks", "grade", "behind", "study", "career", "assign", "quiz", "fail"),
        "family": ("home", "family", "parent", "hostel", "money", "fee", "homesick", "roommate"),
        "burnout": ("tired", "exhaust", "sleep", "burnout", "drain", "overwhelm", "headache", "heavy"),
        "sadness": ("sad", "cry", "down", "low", "disappoint", "lost", "hopeless", "hurt"),
        "positive": ("yes", "try", "will", "better", "calm", "step", "minute", "help", "okay", "ok", "thank", "good", "ready", "did"),
        "stuck": ("still", "hard", "can't", "cant", "don't", "dont", "stuck", "not working", "worse", "so much"),
    }
    for theme, stems in rules.items():
        if any(stem in low for stem in stems):
            themes.add(theme)
    return themes


def _build_local_companion_reply(user_text: str, prior: list[dict[str, str]]) -> str:
    user_turns = [h.get("content", "") for h in prior if h.get("role") == "user"]
    follow_up_count = len(user_turns)
    cur = _detect_reflection_themes(user_text)
    ctx = set(cur)
    for msg in user_turns:
        ctx |= _detect_reflection_themes(msg)

    # First-turn empathetic, topic-specific responses
    if follow_up_count == 0:
        if "presentation" in cur and ("nervous" in cur or "sadness" in cur or "burnout" in cur):
            return (
                "Feeling nervous before presenting a project you worked hard on is completely natural—your mind cares about how it goes. "
                "Try dropping your shoulders, taking three slow exhales longer than your inhales, and focusing on walking just one friendly listener through the first 30 seconds. "
                "Which part makes you feel most nervous right now: starting the opening, forgetting a detail, or answering questions?"
            )
        if "presentation" in cur:
            return (
                "Preparing to present a project takes real energy, even when you know your work well. "
                "You do not have to sound perfect—clear, honest enthusiasm about what you built connects far better than memorized lines. "
                "Would it help to write out your first two opening sentences right here so they feel steady?"
            )
        if "nervous" in cur:
            return (
                "When nerves build up, your body acts as if everything is urgent at once—even though you only need one small step right now. "
                "Try placing both feet flat on the floor and taking one slow 4-second inhale followed by a 6-second exhale. "
                "What is the main thing making you feel nervous right now?"
            )
        if "loneliness" in cur:
            return (
                "Feeling unseen or misunderstood—especially around people your own age—can feel exhausting. "
                "Your feelings make sense, and you do not have to force yourself into loud spaces to belong. "
                "What is one part of what you're carrying right now that you wish someone simply listened to without judging?"
            )
        if "academics" in cur:
            return (
                "It is very common to feel like everyone else already has things figured out, especially in coursework or coding. "
                "Real understanding grows through steady practice, not instant speed. "
                "If we shrink this down to just today, what is one tiny 20-minute step that would help you feel a little steadier?"
            )
        if "family" in cur:
            return (
                "Balancing family expectations, financial worries, or living away from home while studying takes real energy. "
                "Give yourself credit for navigating all of that quietly. "
                "Would writing a little more about what feels heaviest—or checking in with someone you trust—help ease the load tonight?"
            )
        if "burnout" in cur:
            return (
                "It sounds like your mind and energy have been running nonstop. Stepping back to rest is healthy, not falling behind. "
                "What is one thing on your plate today that can safely wait until tomorrow?"
            )
        if "sadness" in cur:
            return (
                "Thank you for putting that hurt into words instead of bottling it up alone. Hard days are allowed to feel heavy without you needing an instant fix. "
                "Would gentle distraction, a quiet walk, or talking to a trusted friend feel kindest right now?"
            )
        return (
            "Thank you for taking a quiet moment to put your thoughts into words. You do not have to solve everything at once. "
            "Looking at what you wrote, what feels most needed for you right now—calming your body, sorting one next step, or simply being heard?"
        )

    # Multi-turn follow-up responses carrying conversation context
    if follow_up_count >= 3 and "positive" not in cur:
        return (
            "You have reflected honestly across several turns today, and you do not have to keep pushing your mind in circles. "
            "Try stepping away from the screen for five quiet minutes, sipping some water, or reaching out to a friend or campus coordinator you trust."
        )

    if "positive" in cur and "nervous" not in cur and "stuck" not in cur:
        if "presentation" in ctx:
            return (
                "That sounds like a steady, grounded plan. Keep your opening simple, trust the work you actually built, and pause to breathe whenever you transition slides. "
                "You've got this—even taking one calm breath beforehand makes a real difference."
            )
        return (
            "That sounds like a really grounded step. Keep it light and gentle—even 10 or 15 calm minutes counts. "
            "Whenever you want, grab some water, stretch your shoulders, or take a quiet breather."
        )

    if ("nervous" in cur or "stuck" in cur) and "presentation" in ctx:
        return (
            "When nervousness spikes right before a project presentation, your adrenaline is just trying to prepare you—you don't have to eliminate it to do well. "
            "Try two rounds of slow 4-second inhales and 6-second exhales right now, then remind yourself: nobody in the room expects perfection, they just want to see what you built. "
            "Would running through just your first opening sentence here—or opening the Quiet Breathing Circle on Home—help right now?"
        )

    if "nervous" in cur:
        return (
            "Thank you for saying plainly how nervous you still feel—naming it openly takes away some of its grip. "
            "Rather than jumping ahead to worst-case outcomes, bring your attention back to this room for 30 seconds: unclench your jaw, drop your shoulders, and breathe out slowly. "
            "What is one tiny concrete thing within your control in the next 10 minutes?"
        )

    if "stuck" in cur or "sadness" in cur:
        return (
            "Thank you for being honest that it still feels heavy—you do not have to force positivity. "
            "If carrying this alone feels like too much right now, a 5-minute conversation with a friend, family member, or campus support desk can take real weight off. "
            "Would a quick 5-minute screen break or opening our Support resources feel helpful?"
        )

    if any(w in user_text.lower() for w in ("friend", "talk", "listen", "peer", "club")):
        return (
            "Connection does not need a big group—even one quiet tea chat, study buddy, or honest check-in helps. "
            "If you'd like low-pressure company without small talk, our Buddies & Quiet Study Room is always open."
        )

    if "academics" in ctx:
        return (
            "Staying in that comparison loop is exhausting, especially when coursework piles up. "
            "Pick just one small concept or file to work on for 15 quiet minutes—nothing else needs solving tonight."
        )

    return (
        "I hear what you are adding—taking time to untangle these thoughts already eases some of the mental noise. "
        "What feels like the kindest way to spend the next 15 minutes: tackling one tiny step, resting your eyes, or reaching out to someone?"
    )


def generate_reflection_reply(user_text: str, history: list[dict[str, str]] | None = None) -> dict[str, Any]:
    """Generate an empathetic, non-clinical single or multi-turn reflection response."""
    safety = check_text_safety(user_text)
    if safety["show_helpline_nudge"]:
        return {
            "reply": (
                "Thank you for trusting this private space with something so heavy. You do not have to carry "
                "this alone—MindSpace is a reflection tool, not professional care, so please consider reaching out "
                "to a real person right now. You can open the Support tab or call Tele-MANAS (14416) for free, "
                "confidential 24x7 support."
            ),
            "show_helpline_nudge": True,
            "source": "safety_support",
        }

    ai_reply = _call_gemini_if_configured(user_text, history=history)
    if ai_reply:
        return {
            "reply": ai_reply,
            "show_helpline_nudge": False,
            "source": "gemini",
        }

    reply = _build_local_companion_reply(user_text, history or [])
    return {
        "reply": reply,
        "show_helpline_nudge": False,
        "source": "local_companion",
    }
