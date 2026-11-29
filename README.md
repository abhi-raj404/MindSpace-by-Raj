# 🌿 MindSpace — Your Quiet Corner on Campus

**PS 05 · Everyday Student Well-Being**  
Built by **THE QUIET COLLECTIVE** · Abhijeet Raj · PW Institute of Innovation, Pune  
Presented at **Pune Hacks** by Nerds Room

---

## What is MindSpace?

MindSpace is an independent student mental well-being platform that gives every campus a private, judgment-free corner to reflect, connect anonymously, and access verified support — without streaks, scores, or social pressure.

### Core Features
- 🏫 **Multi-Campus Auth** — Register with email + unique username; choose your campus (college/school/organisation); feeds are campus-scoped
- 👤 **Role-based** — Student / Faculty / Counsellor roles at sign-up
- 🔒 **Anonymous Space** — Post & reply anonymously with zero-ID claim tokens (SHA-256 HMAC)
- 🪞 **Private Reflection & Multi-turn AI Companion** — Journal privately; Gemini-powered non-diagnostic reflection companion with Tele-MANAS helpline integration
- 📊 **k-Anonymised Campus Insights** — Wellness team dashboard with ≥5 threshold before any trend appears
- 🤫 **Quiet Study Room** — Focus timer & ambient sounds
- 🌬️ **Breathing Exercise** — Guided breathing with optional soft chime
- 💬 **Campus Circles & Posts** — College-scoped feed; comment edit/delete with ownership checks
- 🎭 **Demo Account** — 24-hour ephemeral accounts, all data auto-purged after expiry
- 🔑 **Forgot Password** — OTP via email (Instagram-style 3-step: Request → Verify → Reset)
- 🔐 **Password eye toggle**, animated mood check-in, motivational messages

---

## Running Locally

### Requirements
- Python 3.9+
- No external packages needed (stdlib only)

### Start the server
```bash
cd mindspace
python3 server.py
```

Open → [http://127.0.0.1:8080](http://127.0.0.1:8080)

### Demo login
```
Username: abhijeet
Password: mindspace2026
```
Or click **"Continue as Demo Student"** on the login page.

---

## Environment Variables (optional)

| Variable | Purpose |
|---|---|
| `GEMINI_API_KEY` | Live Gemini LLM for reflection companion |
| `SMTP_HOST` | SMTP server for OTP emails |
| `SMTP_PORT` | SMTP port (default 587) |
| `SMTP_USER` | SMTP username / email address |
| `SMTP_PASS` | SMTP password |
| `SMTP_FROM` | From address for OTP emails |

Without these, the server works in **demo mode** — OTPs are returned in the API response for local testing.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3 (stdlib `http.server`, `sqlite3`, `hashlib`, `hmac`) |
| Database | SQLite 3 (WAL mode, 25 tables, PBKDF2-HMAC-SHA256 passwords) |
| Frontend | Vanilla JS / HTML5 / CSS3 (SPA, no framework) |
| AI | Google Gemini API (optional, graceful fallback) |
| Security | k-anonymity ≥5, SHA-256 HMAC anon tokens, brute-force OTP lock |

---

## Project Structure

```
mindspace/
├── server.py          # HTTP server + REST API (~1800 lines)
├── db.py              # SQLite schema, migrations, demo purge
├── moderation.py      # AI safety, Gemini integration, reflection
├── pw_logo.jpg        # Campus logo asset
└── static/
    ├── index.html     # SPA shell
    ├── app.js         # Full SPA logic (~2400+ lines)
    └── styles.css     # Warm earth-tone design system
```

---

## Safety & Ethics

- Non-diagnostic language enforced — no diagnoses, no clinical labels
- **Tele-MANAS helpline `14416`** shown on any distress keyword detection
- All anonymous posts use zero-knowledge claim tokens — user identity is never stored against anonymous content
- k-anonymity threshold: campus insights only appear when ≥5 students share a pattern

---

## License

Built for Pune Hacks hackathon (PS 05). Academic / demonstration use.

---

*"A calm corner for every campus to belong and speak freely."*
