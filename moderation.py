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


def check_text_safety(text: str) -> dict[str, Any]:
    """Check user text for distress cues and bullying/harassment."""
    lowered = text.lower().strip()
    if not lowered:
        return {
            "allowed": False,
            "reason": "Please write a message before submitting.",
            "show_helpline_nudge": False,
        }

    # Check first-person crisis/distress cues before generic blocked words (e.g., "want to die")
    # so students in distress receive helpline care rather than a moderation error.
    if any(keyword in lowered for keyword in DISTRESS_KEYWORDS):
        return {
            "allowed": True,
            "reason": None,
            "show_helpline_nudge": True,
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

    return {
        "allowed": True,
        "reason": None,
        "show_helpline_nudge": False,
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
    # exact: full words/phrases (\bterm\b); prefix: word-start stems (\bstem)
    rules: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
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
        "exam_fail": (
            ("bad grade", "low marks", "did badly", "messed up", "flunk", "failed", "failing", "fail"),
            ("backlog", "bombed"),
        ),
        "academics": (
            ("code", "coding", "python", "java", "marks", "grade", "quiz", "test"),
            ("exam", "behind", "study", "assign", "semester", "course"),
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
            ("tired", "sleep", "drain", "headache", "heavy", "sleepy"),
            ("exhaust", "burnout", "overwhelm"),
        ),
        "sadness": (
            ("sad", "cry", "down", "low", "hurt", "heartbreak", "crying"),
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


def _build_local_companion_reply(user_text: str, prior: list[dict[str, str]]) -> str:
    user_turns = [h.get("content", "") for h in prior if h.get("role") == "user"]
    follow_up_count = len(user_turns)
    cur = _detect_reflection_themes(user_text)
    ctx = set(cur)
    for msg in user_turns:
        ctx |= _detect_reflection_themes(msg)
    low = user_text.lower()

    # First-turn directly tailored, non-clinical responses
    if follow_up_count == 0:
        if "good_day" in cur and not (cur & {"nervous", "sadness", "exam_fail", "burnout", "family"}):
            return (
                "I'm really glad today went well! Days like this deserve a moment to soak in. "
                "What was the best part of your day?"
            )
        if ("exam_fail" in cur or "academics" in cur) and ("family" in cur or "parent" in low) and ("nervous" in cur or "scare" in low or "fail" in low):
            return (
                "It sounds like the exam result itself hurts, and you're also carrying real fear about how your parents might react. "
                "Having both weights at the same time is exhausting. What worries you most about telling them?"
            )
        if "exam_fail" in cur:
            return (
                "Failing an exam or falling short of what you hoped for stings deeply, especially when you've been trying. "
                "One test result reflects one moment under pressure, not your capability as a student. "
                "When the sting settles a bit, do you feel more like venting what happened or thinking through one small next step?"
            )
        if "presentation" in cur and ("nervous" in cur or "sadness" in cur or "burnout" in cur):
            return (
                "Feeling nervous before presenting a project you worked hard on makes complete sense—it shows you care about your work. "
                "Try dropping your shoulders and taking three exhales longer than your inhales while picturing explaining just the opening to one friendly face. "
                "Which part makes you feel most nervous right now: starting the opening, forgetting a detail, or answering questions?"
            )
        if "presentation" in cur:
            return (
                "Preparing to present takes real energy, even when you know your topic well. "
                "You do not have to sound rehearsed—honest clarity about what you built resonates far better than perfection. "
                "Would jotting down your opening two lines right here help it feel steadier?"
            )
        if "crowd_lonely" in cur or ("loneliness" in cur and any(k in low for k in ("surrounded", "around", "people", "crowd", "class"))):
            return (
                "That can feel really difficult—being around people doesn't always mean feeling genuinely connected to them. "
                "Do you feel that you haven't found people around campus you can comfortably be yourself around?"
            )
        if "nervous" in cur:
            return (
                "When nerves build up, your body responds as if everything needs fixing at once. "
                "Try placing both feet flat on the floor for a slow 4-second inhale and a 6-second exhale. "
                "What feels like the main trigger making you nervous right now?"
            )
        if "confused" in cur:
            return (
                "Sitting with uncertainty about your direction or what comes next can quietly drain a lot of energy. "
                "You don't need the whole semester mapped out tonight—just noticing what feels unclear is a valid starting point. "
                "What part of things feels most up in the air for you right now?"
            )
        if "loneliness" in cur:
            return (
                "Feeling disconnected or unseen—especially on a campus full of people your own age—is genuinely tough. "
                "You do not have to force yourself into loud groups just to fit in. "
                "What kind of connection feels missing right now: a quiet study partner, a real conversation, or simply feeling understood?"
            )
        if "academics" in cur:
            return (
                "Comparing your pace against everyone else in class or coding can wear anyone down fast. "
                "Understanding takes steady reps, not overnight speed. "
                "If we shrink this down to just today, what is one tiny 20-minute focus step that would feel manageable?"
            )
        if "family" in cur:
            return (
                "Carrying family expectations, financial worries, or living away from home in a hostel takes quiet resilience. "
                "Give yourself credit for navigating all of that alongside coursework. "
                "What feels heaviest about the situation at home or with your family right now?"
            )
        if "burnout" in cur:
            return (
                "It sounds like your mind and body have been running nonstop. Pausing to recharge is maintenance, not laziness. "
                "What is one thing on your plate today that can safely wait until tomorrow?"
            )
        if "sadness" in cur:
            return (
                "Thank you for putting that hurt into words instead of keeping it all inside. Heavy days don't require you to force positivity. "
                "Would resting, stepping out for fresh air, or talking with someone you trust feel kindest right now?"
            )
        return (
            "Thank you for putting your thoughts into words here. Take all the space you need—what stands out most for you in what you just shared?"
        )

    # Multi-turn follow-up responses carrying conversation context
    if follow_up_count >= 3 and "good_day" not in cur and "positive" not in cur:
        return (
            "You have worked through several thoughtful turns today, and you don't need to untangle every detail in one sitting. "
            "Stepping away from the screen for five quiet minutes, getting a glass of water, or talking with a trusted friend can help reset."
        )

    if "good_day" in cur or ("positive" in cur and "nervous" not in cur and "stuck" not in cur and "sadness" not in cur):
        if "good_day" in ctx:
            return (
                "Holding onto what made today go well is a great habit—small bright moments add up across the semester. "
                "Enjoy the rest of your day without worrying about tomorrow just yet."
            )
        if "presentation" in ctx:
            return (
                "That sounds like a steady, grounded plan. Keep your opening simple, trust the work you actually built, and pause to breathe between sections."
            )
        if "exam_fail" in ctx or "family" in ctx:
            return (
                "Taking an honest, calm approach like that shows real courage—starting the conversation gently often eases half the tension beforehand."
            )
        return (
            "That sounds like a really grounded step. Keep it light and kind—even 10 calm minutes counts."
        )

    if "exam_fail" in ctx and ("family" in ctx or "parent" in low or "angry" in low or "disappoint" in low):
        return (
            "Facing their disappointment or worrying about their reaction can make one bad grade feel ten times heavier. "
            "It can help to share both the result and one honest sentence about what you're already planning to adjust next. "
            "Would writing out how you want to open that conversation here feel useful?"
        )

    if ("nervous" in cur or "stuck" in cur) and "presentation" in ctx:
        return (
            "When nervousness spikes right before a project presentation, your adrenaline is just gearing up—you don't have to erase it to speak well. "
            "Try two slow 4-second inhales and 6-second exhales right now, then remember: nobody in the room expects perfection, they just want to hear what you built."
        )

    if "crowd_lonely" in ctx or "loneliness" in ctx:
        return (
            "Putting on a quiet smile around peers when you don't actually feel close to them is exhausting. "
            "Sometimes starting with just one low-pressure shared activity—like sitting in the Quiet Study Room or joining one small Interest Circle—feels far more natural than big social groups."
        )

    if "nervous" in cur:
        return (
            "Naming how nervous you still feel takes some of its edge off. "
            "Bring your attention back to this room for 30 seconds: unclench your jaw, drop your shoulders, and breathe out slowly. "
            "What is one tiny step within your control over the next 10 minutes?"
        )

    if "stuck" in cur or "sadness" in cur:
        return (
            "Thank you for being honest that it still feels heavy—you don't have to force cheerfulness. "
            "If carrying this alone feels too dense tonight, talking for 5 minutes with a friend, family member, or campus support desk can take real weight off. "
            "Our Support tab also lists free 24x7 confidential helplines anytime you want a human voice."
        )

    if any(w in low for w in ("friend", "talk", "listen", "peer", "club")):
        return (
            "Real connection doesn't require a huge group—even one quiet tea chat, study buddy, or honest check-in makes a difference."
        )

    if "academics" in ctx:
        return (
            "Staying trapped in that comparison loop is exhausting when coursework stacks up. "
            "Pick just one tiny file or question for 15 quiet minutes—nothing else needs solving right now."
        )

    return (
        "Thank you for adding that context. Giving your thoughts a quiet place to land helps clear mental fog—what feels kindest for you to do next?"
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
