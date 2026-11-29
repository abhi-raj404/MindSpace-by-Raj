/* MindSpace Frontend Application */
const state = {
  data: null,
  activeView: "home",
  viewHistory: [],
  authMode: "signin",
  campusCategory: "All",
  anonTopic: "All",
  anonSearch: "",
  circleFilter: "All",
  buddyFilter: "All",
  selectedMood: null,
  leftAnonIds: new Set(),
  readNotifIds: new Set(),
  authBusy: false,
  studySeconds: 25 * 60,
  studyRunning: false,
  studyTimer: null,
  guidedTimer: null,
  chimeMuted: false,
};

const VIEW_TITLES = {
  home: "Home Dashboard",
  campus: "Campus Community",
  anonymous: "Anonymous Space",
  reflect: "Private Reflection & AI Space",
  circles: "Interest Circles",
  buddies: "Find a Buddy & Quiet Study Room",
  support: "Counsellors & Urgent Support",
  insights: "Campus Wellness Insights",
  settings: "Privacy & Settings",
};

const ANON_TOPICS = [
  "Ask Without Judgement",
  "Loneliness",
  "Academic Pressure",
  "Friendships",
  "Family Pressure",
  "Stress & Overthinking",
  "Everyday Struggles",
];

const BUDDY_ACTIVITIES = [
  "Library study partner",
  "Coding partner",
  "Campus walk",
  "Tea or coffee conversation",
  "Group study",
  "Hobby activities",
];

const CIRCLE_TONES = {
  "Coding and Technology": "tone-blue",
  Gaming: "tone-lavender",
  Music: "tone-rose",
  "Art and Creativity": "tone-terra",
  Reading: "tone-honey",
  Fitness: "tone-sage",
  "Startups and Entrepreneurship": "tone-peach",
  "Study Groups": "tone-slate",
};

const MOOD_SVGS = {
  happy: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#E7C98E" fill-opacity="0.45" stroke="#536E4D" stroke-width="2"/><path d="M14 17c.8-1.5 2.4-1.5 3.2 0M22.8 17c.8-1.5 2.4-1.5 3.2 0" stroke="#3D302A" stroke-width="2" stroke-linecap="round"/><path d="M14 23.5c1.8 2.8 10.2 2.8 12 0" stroke="#94442C" stroke-width="2.1" stroke-linecap="round"/></svg>`,
  calm: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#A9B9A3" fill-opacity="0.45" stroke="#3F573A" stroke-width="2"/><path d="M13 17.5h4M23 17.5h4" stroke="#3D302A" stroke-width="2" stroke-linecap="round"/><path d="M15 24c2 1.8 8 1.8 10 0" stroke="#3F573A" stroke-width="2" stroke-linecap="round"/></svg>`,
  okay: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#A9BBD0" fill-opacity="0.42" stroke="#46607E" stroke-width="2"/><circle cx="15" cy="17.5" r="1.5" fill="#3D302A"/><circle cx="25" cy="17.5" r="1.5" fill="#3D302A"/><line x1="14.5" y1="24.5" x2="25.5" y2="24.5" stroke="#46607E" stroke-width="2" stroke-linecap="round"/></svg>`,
  stressed: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#D98B70" fill-opacity="0.38" stroke="#94442C" stroke-width="2"/><path d="M13 15.5l4 1.8M27 15.5l-4 1.8" stroke="#3D302A" stroke-width="1.9" stroke-linecap="round"/><path d="M14 25.5c1.5-1.5 3 1.5 4.5 0s3 1.5 4.5 0 3 1.5 3 0" stroke="#94442C" stroke-width="2" stroke-linecap="round"/></svg>`,
  sad: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#A9BBD0" fill-opacity="0.48" stroke="#46607E" stroke-width="2"/><circle cx="15" cy="17.5" r="1.5" fill="#3D302A"/><circle cx="25" cy="17.5" r="1.5" fill="#3D302A"/><path d="M15 26c2-2 8-2 10 0" stroke="#46607E" stroke-width="2" stroke-linecap="round"/></svg>`,
  lonely: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#D9A7A0" fill-opacity="0.42" stroke="#8F4F48" stroke-width="2"/><circle cx="15" cy="17.5" r="1.5" fill="#3D302A"/><circle cx="25" cy="17.5" r="1.5" fill="#3D302A"/><path d="M15.5 25.5c1.5-1.8 7.5-1.8 9 0" stroke="#753F39" stroke-width="2" stroke-linecap="round"/></svg>`,
  overwhelmed: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#FAEBE4" stroke="#B85D40" stroke-width="2"/><path d="M13 17l3.5 1.5-3.5 1.5M27 17l-3.5 1.5 3.5 1.5" stroke="#3D302A" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/><ellipse cx="20" cy="25.5" rx="3.2" ry="2.2" fill="#94442C" fill-opacity="0.35" stroke="#94442C" stroke-width="1.8"/></svg>`,
  unsure: `<svg width="46" height="46" viewBox="0 0 40 40" fill="none" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="#C8B6D9" fill-opacity="0.45" stroke="#5D4776" stroke-width="2"/><circle cx="15" cy="18" r="1.5" fill="#3D302A"/><circle cx="25" cy="18" r="1.5" fill="#3D302A"/><path d="M15 24.5h9" stroke="#5D4776" stroke-width="2" stroke-linecap="round"/><circle cx="30" cy="9" r="2.2" fill="#A9BBD0"/></svg>`,
};

const PAGE_SCENES = {
  campus: `<svg width="152" height="108" viewBox="0 0 152 108" fill="none" aria-hidden="true">
    <ellipse cx="76" cy="56" rx="64" ry="44" fill="#EDF3EC"/>
    <path d="M26 78C36 42 54 28 76 28C98 28 116 42 126 78" stroke="#A9B9A3" stroke-width="2.2" stroke-dasharray="5 4"/>
    <g class="svg-sway"><path d="M36 46C24 38 26 22 40 24C50 26 50 40 36 46Z" fill="#A9B9A3" stroke="#536E4D" stroke-width="1.6"/></g>
    <g class="svg-float-slow">
      <circle cx="56" cy="52" r="10" fill="#F3D6C3" stroke="#3D302A" stroke-width="1.7"/>
      <path d="M41 82C42 68 48 64 56 64C64 64 70 68 71 82H41Z" fill="#A9B9A3" stroke="#3F573A" stroke-width="1.7"/>
    </g>
    <g class="svg-float-alt">
      <circle cx="96" cy="48" r="10" fill="#E6C5B2" stroke="#3D302A" stroke-width="1.7"/>
      <path d="M81 82C82 66 88 60 96 60C104 60 110 66 111 82H81Z" fill="#A9BBD0" stroke="#46607E" stroke-width="1.7"/>
    </g>
    <path d="M76 36L78 41L83 43L78 45L76 50L74 45L69 43L74 41Z" fill="#E7C98E" class="svg-twinkle"/>
  </svg>`,
  anonymous: `<svg width="152" height="108" viewBox="0 0 152 108" fill="none" aria-hidden="true">
    <ellipse cx="76" cy="56" rx="64" ry="44" fill="#FAF0EE"/>
    <g class="svg-bubble-rise">
      <rect x="22" y="24" width="66" height="34" rx="14" fill="#FFFFFF" stroke="#D9A7A0" stroke-width="2"/>
      <line x1="34" y1="36" x2="72" y2="36" stroke="#8F4F48" stroke-width="2.2" stroke-linecap="round"/>
      <line x1="34" y1="45" x2="58" y2="45" stroke="#D9A7A0" stroke-width="2.2" stroke-linecap="round"/>
    </g>
    <g class="svg-bubble-rise-alt">
      <rect x="64" y="54" width="66" height="32" rx="14" fill="#FAEBE4" stroke="#B85D40" stroke-width="2"/>
      <circle cx="80" cy="70" r="3" fill="#B85D40"/><circle cx="92" cy="70" r="3" fill="#B85D40"/><circle cx="104" cy="70" r="3" fill="#B85D40"/>
    </g>
    <path d="M120 20L122 25L127 27L122 29L120 34L118 29L113 27L118 25Z" fill="#E7C98E" class="svg-twinkle"/>
  </svg>`,
  reflect: `<svg width="152" height="108" viewBox="0 0 152 108" fill="none" aria-hidden="true">
    <ellipse cx="76" cy="56" rx="64" ry="44" fill="#F5F0FA"/>
    <rect x="38" y="24" width="68" height="62" rx="10" fill="#FFFFFF" stroke="#5D4776" stroke-width="2"/>
    <rect x="38" y="24" width="12" height="62" rx="4" fill="#C8B6D9" stroke="#5D4776" stroke-width="2"/>
    <line x1="60" y1="42" x2="94" y2="42" stroke="#C8B6D9" stroke-width="2.4" stroke-linecap="round"/>
    <line x1="60" y1="54" x2="88" y2="54" stroke="#A9BBD0" stroke-width="2.4" stroke-linecap="round"/>
    <line x1="60" y1="66" x2="78" y2="66" stroke="#C8B6D9" stroke-width="2.4" stroke-linecap="round"/>
    <g class="svg-pen-glide">
      <path d="M98 62L120 32L127 38L105 68L95 71L98 62Z" fill="#A9BBD0" stroke="#46607E" stroke-width="1.8" stroke-linejoin="round"/>
    </g>
    <path d="M24 28L26 33L31 35L26 37L24 42L22 37L17 35L22 33Z" fill="#C8B6D9" class="svg-twinkle"/>
    <path d="M128 70L130 74L134 76L130 78L128 82L126 78L122 76L126 74Z" fill="#E7C98E" class="svg-twinkle-delay"/>
  </svg>`,
  circles: `<svg width="152" height="108" viewBox="0 0 152 108" fill="none" aria-hidden="true">
    <ellipse cx="76" cy="56" rx="64" ry="44" fill="#EDF2F8"/>
    <circle cx="76" cy="54" r="34" stroke="#A9BBD0" stroke-width="1.8" stroke-dasharray="5 4" class="svg-ring-pulse"/>
    <circle cx="76" cy="54" r="14" fill="#FFFFFF" stroke="#46607E" stroke-width="2"/>
    <circle cx="44" cy="40" r="8" fill="#E7C98E" class="svg-float-slow"/>
    <circle cx="110" cy="38" r="8" fill="#C8B6D9" class="svg-float-alt"/>
    <circle cx="46" cy="74" r="7.5" fill="#D9A7A0" class="svg-float-alt"/>
    <circle cx="108" cy="74" r="7.5" fill="#A9B9A3" class="svg-float-slow"/>
  </svg>`,
  buddies: `<svg width="152" height="108" viewBox="0 0 152 108" fill="none" aria-hidden="true">
    <ellipse cx="76" cy="56" rx="64" ry="44" fill="#FBF4E2"/>
    <rect x="28" y="76" width="96" height="8" rx="4" fill="#D98B70" fill-opacity="0.55" stroke="#55463F" stroke-width="1.6"/>
    <g class="svg-lantern-glow">
      <polygon points="76,30 56,52 96,52" fill="#E7C98E" stroke="#7D5D21" stroke-width="1.8" stroke-linejoin="round"/>
      <ellipse cx="76" cy="58" rx="28" ry="12" fill="#E7C98E" fill-opacity="0.28"/>
    </g>
    <rect x="74" y="52" width="4" height="24" fill="#55463F"/>
    <rect x="38" y="64" width="24" height="12" rx="3" fill="#FFFFFF" stroke="#55463F" stroke-width="1.6" class="svg-float-slow"/>
    <rect x="92" y="62" width="22" height="14" rx="4" fill="#EDF3EC" stroke="#536E4D" stroke-width="1.6" class="svg-float-alt"/>
  </svg>`,
  support: `<svg width="152" height="108" viewBox="0 0 152 108" fill="none" aria-hidden="true">
    <ellipse cx="76" cy="56" rx="64" ry="44" fill="#EDF3EC"/>
    <circle cx="76" cy="52" r="32" stroke="#A9B9A3" stroke-width="1.8" class="svg-ring-pulse"/>
    <circle cx="76" cy="52" r="22" stroke="#A9BBD0" stroke-width="1.8" class="svg-ring-pulse" style="animation-delay: -1.6s;"/>
    <g class="svg-float-slow">
      <path d="M76 42c3.8-5.2 11.4-4.4 13 1.4 1.6 5.4-4.4 11.2-13 17.2-8.6-6-14.6-11.8-13-17.2 1.6-5.8 9.2-6.6 13-1.4Z" fill="#D98B70" stroke="#94442C" stroke-width="1.8"/>
    </g>
    <path d="M46 72c10 7 20 9 30 9s20-2 30-9" stroke="#536E4D" stroke-width="2.2" stroke-linecap="round"/>
  </svg>`,
};

const SECTION_ART = {
  homeCalm: MOOD_SVGS.calm,
  homeReset: MOOD_SVGS.stressed,
  anonymous: PAGE_SCENES.anonymous,
  reflect: PAGE_SCENES.reflect,
  study: PAGE_SCENES.buddies,
  support: PAGE_SCENES.support,
};

const CIRCLE_ICONS = {
  "Coding and Technology": `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/></svg>`,
  Gaming: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="6" width="20" height="12" rx="4"/><line x1="6" y1="12" x2="10" y2="12"/><line x1="8" y1="10" x2="8" y2="14"/><circle cx="16.5" cy="11.5" r="1"/><circle cx="18.5" cy="13.5" r="1"/></svg>`,
  Music: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>`,
  "Art and Creativity": `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19l7-7 3 3-7 7-3-3z"/><path d="M18 13l-1.5-7.5L2 2l3.5 14.5L13 18l5-5z"/></svg>`,
  Reading: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/></svg>`,
  Fitness: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>`,
  "Startups and Entrepreneurship": `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09z"/><path d="m12 15-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/></svg>`,
  "Study Groups": `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 10v6M2 10l10-5 10 5-10 5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/></svg>`,
};

const LANDING_MOOD_PREVIEWS = {
  happy: {
    orbClass: "happy",
    toneClass: "tone-sage",
    badgeText: "Positive Energy · Celebrate Gently",
    title: "Share a Bright Moment",
    body: "Capture what worked today in Private Reflection, pass encouragement on Campus Community, or invite a walk buddy.",
    hint: "Recommended: Campus Community + Private Wins",
  },
  calm: {
    orbClass: "calm",
    toneClass: "tone-sage",
    badgeText: "Calm Support · Stay Steady",
    title: "Light Daily Encouragement",
    body: "Browse stories inside your college, relax in an Interest Circle, or sit silently for 25 minutes in Study Room.",
    hint: "Recommended: Interest Circles + Quiet Study",
  },
  lonely: {
    orbClass: "lonely",
    toneClass: "tone-rose",
    badgeText: "Soft Connection · No Loud Crowds",
    title: "Quiet Belonging Without Small Talk",
    body: "Speak gently under a temporary alias like Calm River #62 or pair up in a quiet Study Group.",
    hint: "Recommended: Anonymous Space + Find a Buddy",
  },
  stressed: {
    orbClass: "stressed",
    toneClass: "tone-terra",
    badgeText: "Gentle Decompression · One Step First",
    title: "Quick Study-Break & Pressure Reset",
    body: "Slow down with our breathing circle, sort worries privately, or join a low-pressure Study Group.",
    hint: "Recommended: Breathing Circle + Private Reflection",
  },
  overwhelmed: {
    orbClass: "overwhelmed",
    toneClass: "tone-rose",
    badgeText: "Immediate Grounding · Zero Rush",
    title: "5-4-3-2-1 Sensory Grounding Reset",
    body: "Pause the rush with interactive grounding steps, unburden anonymously, or reach a 24x7 helpline anytime.",
    hint: "Recommended: 5-4-3-2-1 Reset + Support",
  },
  unsure: {
    orbClass: "unsure",
    toneClass: "tone-lavender",
    badgeText: "No Labels Needed · Move Slowly",
    title: "Not Sure What You Feel? That’s Okay",
    body: "Browse quietly in Preview mode or unpack mixed thoughts with our non-diagnostic companion.",
    hint: "Recommended: Read-Only Preview + Reflection",
  },
};

function applyLandingMood(moodKey) {
  const preview = LANDING_MOOD_PREVIEWS[moodKey] || LANDING_MOOD_PREVIEWS.happy;
  document.querySelectorAll("#landing-mood-pills .l-mood-pill").forEach((pill) => {
    const active = pill.dataset.lmood === moodKey;
    pill.classList.toggle("active", active);
    pill.setAttribute("aria-selected", active ? "true" : "false");
  });
  const orb = $("landing-aura-orb");
  if (orb) {
    orb.className = `sanctuary-orb-demo ${preview.orbClass}`;
  }
  const box = $("landing-mood-preview-box");
  if (box) {
    box.className = `feeling-response-panel ${preview.toneClass}`;
  }
  if ($("lm-badge")) $("lm-badge").textContent = preview.badgeText;
  if ($("lm-title")) $("lm-title").textContent = preview.title;
  if ($("lm-body")) $("lm-body").textContent = preview.body;
  if ($("lm-action-hint")) $("lm-action-hint").textContent = preview.hint;
}

function setButtonLoading(btn, loading, loadingLabel = "Working...") {
  if (!btn) return;
  if (loading) {
    if (!btn.dataset.origText) btn.dataset.origText = btn.textContent.trim();
    btn.disabled = true;
    btn.classList.add("is-loading");
    btn.setAttribute("aria-busy", "true");
    btn.textContent = loadingLabel;
  } else {
    btn.disabled = false;
    btn.classList.remove("is-loading");
    btn.removeAttribute("aria-busy");
    if (btn.dataset.origText) {
      btn.textContent = btn.dataset.origText;
      delete btn.dataset.origText;
    }
  }
}

function updateNotificationsUI() {
  const listEl = $("notif-list");
  const badgeEl = $("notif-count-badge");
  const bellBtn = $("notif-bell-btn");
  const items = state.data?.notifications || [];
  const unread = items.filter((n) => !state.readNotifIds.has(n.id));
  if (badgeEl) {
    badgeEl.textContent = "";
    badgeEl.classList.toggle("hidden", unread.length === 0);
  }
  if (bellBtn) {
    bellBtn.setAttribute(
      "aria-label",
      unread.length ? `Notifications (${unread.length} unread)` : "Notifications"
    );
  }
  if (!listEl) return;
  if (!items.length) {
    listEl.innerHTML = `<div class="muted" style="font-size:0.84rem;padding:10px;">All caught up—no new campus alerts right now.</div>`;
    return;
  }
  listEl.innerHTML = items
    .map((n) => {
      const isRead = state.readNotifIds.has(n.id);
      return `
        <button type="button" class="notif-pop-item ${isRead ? "is-read" : "is-unread"}" data-notif-id="${esc(n.id)}" data-notif-target="${esc(n.target_view || "home")}">
          <strong>${esc(n.title)}${isRead ? "" : " &bull; New"}</strong>
          <span>${esc(n.body)}${n.time ? ` (${esc(n.time)})` : ""}</span>
        </button>`;
    })
    .join("");
}

function avatarCrest(label, isAnon = false) {
  const ch = String(label || "M").trim().charAt(0).toUpperCase() || "M";
  return `<span class="avatar-crest ${isAnon ? "anon" : ""}" aria-hidden="true">${esc(ch)}</span>`;
}

function openAuthPortal(mode = "signin") {
  $("landing-showcase")?.classList.add("hidden");
  $("auth-portal")?.classList.remove("hidden");
  if (mode === "register") {
    $("tab-register")?.click();
  } else {
    $("tab-signin")?.click();
  }
  window.scrollTo({ top: 0, behavior: document.body.classList.contains("low-bandwidth") ? "auto" : "smooth" });
  $("auth-username")?.focus();
}

function openLandingShowcase() {
  $("auth-portal")?.classList.add("hidden");
  $("landing-showcase")?.classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: document.body.classList.contains("low-bandwidth") ? "auto" : "smooth" });
}

const $ = (id) => document.getElementById(id);

function playSoftChime() {
  if (state.chimeMuted || document.body.classList.contains("low-bandwidth")) return;
  try {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    [432, 648].forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now);
      gain.gain.setValueAtTime(0.001, now);
      gain.gain.exponentialRampToValueAtTime(idx === 0 ? 0.04 : 0.018, now + 0.08);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + 1.5);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now);
      osc.stop(now + 1.55);
    });
    setTimeout(() => ctx.close().catch(() => {}), 1700);
  } catch {
    // Audio playback may be blocked until user interaction; fail quietly
  }
}

function formatClock(totalSeconds) {
  const mins = String(Math.floor(totalSeconds / 60)).padStart(2, "0");
  const secs = String(totalSeconds % 60).padStart(2, "0");
  return `${mins}:${secs}`;
}

function populateAuthOptions(data) {
  const roleSel = $("auth-role");
  if (roleSel && data.roles) {
    const prev = roleSel.value || "student";
    roleSel.innerHTML = Object.entries(data.roles)
      .map(([k, label]) => `<option value="${esc(k)}">${esc(label)}</option>`)
      .join("");
    roleSel.value = data.roles[prev] ? prev : "student";
  }
  const campusSel = $("auth-campus");
  if (campusSel && Array.isArray(data.campuses)) {
    const prev = campusSel.value;
    campusSel.innerHTML =
      data.campuses
        .map((c) => `<option value="${c.id}">${esc(c.name)}${c.city ? ` (${esc(c.city)})` : ""}</option>`)
        .join("") + `<option value="__new__">+ Add your college / university...</option>`;
    if (prev && [...campusSel.options].some((o) => o.value === prev)) {
      campusSel.value = prev;
    }
  }
}

function getAnonClaims() {
  const uid = state.data?.user?.id;
  if (!uid) return {};
  try {
    return JSON.parse(localStorage.getItem(`mindspace_anon_claims_${uid}`) || "{}");
  } catch {
    return {};
  }
}

function saveAnonClaim(id, token) {
  const uid = state.data?.user?.id;
  if (!uid || !token) return;
  const claims = getAnonClaims();
  claims[String(id)] = token;
  localStorage.setItem(`mindspace_anon_claims_${uid}`, JSON.stringify(claims));
}

function removeAnonClaim(id) {
  const uid = state.data?.user?.id;
  if (!uid) return;
  const claims = getAnonClaims();
  delete claims[String(id)];
  localStorage.setItem(`mindspace_anon_claims_${uid}`, JSON.stringify(claims));
}

function getAnonReplyClaims() {
  const uid = state.data?.user?.id;
  if (!uid) return {};
  try {
    return JSON.parse(localStorage.getItem(`mindspace_anon_reply_claims_${uid}`) || "{}");
  } catch {
    return {};
  }
}

function saveAnonReplyClaim(id, token) {
  const uid = state.data?.user?.id;
  if (!uid || !token) return;
  const claims = getAnonReplyClaims();
  claims[String(id)] = token;
  localStorage.setItem(`mindspace_anon_reply_claims_${uid}`, JSON.stringify(claims));
}

function removeAnonReplyClaim(id) {
  const uid = state.data?.user?.id;
  if (!uid) return;
  const claims = getAnonReplyClaims();
  delete claims[String(id)];
  localStorage.setItem(`mindspace_anon_reply_claims_${uid}`, JSON.stringify(claims));
}

let editContext = null;
function openEditModal(ctx) {
  editContext = ctx;
  const hasTitle = ctx.kind === "campus" || ctx.kind === "circle";
  const isReply = ctx.kind === "campus_reply" || ctx.kind === "circle_reply" || ctx.kind === "anon_reply";
  $("edit-post-title").textContent = isReply ? "Update your comment" : "Update your message";
  $("edit-title-wrap").classList.toggle("hidden", !hasTitle);
  $("edit-title-input").required = hasTitle;
  $("edit-title-input").value = ctx.title || "";
  $("edit-body-input").value = ctx.body || "";
  $("edit-post-modal").classList.remove("hidden");
}

let reasonCallback = null;
function openReasonModal({ eyebrow, title, desc, chips, skipLabel, submitLabel, onConfirm }) {
  reasonCallback = onConfirm;
  $("reason-eyebrow").textContent = eyebrow || "Optional Feedback";
  $("reason-title").textContent = title;
  $("reason-desc").textContent = desc;
  $("reason-input").value = "";
  $("reason-skip-btn").textContent = skipLabel || "Skip & Continue";
  $("reason-submit-btn").textContent = submitLabel || "Submit Reason & Continue";
  $("reason-chips").innerHTML = (chips || [])
    .map((c) => `<button type="button" class="chip-toggle" data-rchip="${esc(c)}">${esc(c)}</button>`)
    .join("");
  $("reason-chips").querySelectorAll("[data-rchip]").forEach((b) => {
    b.onclick = () => {
      b.classList.toggle("selected");
      const picked = [...$("reason-chips").querySelectorAll(".chip-toggle.selected")].map((x) => x.dataset.rchip);
      $("reason-input").value = picked.join(", ");
    };
  });
  $("reason-modal").classList.remove("hidden");
}

function wireThreeDotMenus(root) {
  root.querySelectorAll("[data-more-btn]").forEach((btn) => {
    btn.onclick = (e) => {
      e.stopPropagation();
      const menu = btn.parentElement.querySelector(".more-menu");
      const wasHidden = menu.classList.contains("hidden");
      document.querySelectorAll(".more-menu").forEach((m) => m.classList.add("hidden"));
      if (wasHidden) menu.classList.remove("hidden");
    };
  });
}

function esc(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function showToast(msg) {
  const el = $("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(showToast._timer);
  showToast._timer = setTimeout(() => el.classList.add("hidden"), 3400);
}

function showHelplineNudge() {
  $("helpline-nudge").classList.remove("hidden");
}

function isPreviewMode() {
  const user = state.data?.user;
  return Boolean(user?.is_preview || (user?.is_demo && user?.role === "wellness_team"));
}

function showPreviewActionPrompt() {
  $("preview-action-modal").classList.remove("hidden");
}

async function openSignInFromPreview() {
  $("preview-action-modal").classList.add("hidden");
  try {
    state.activeView = "home";
    state.viewHistory = [];
    await api("/api/auth/logout", "POST", {});
    await loadApp({ resetView: true });
    openAuthPortal("signin");
  } catch (err) {
    showToast(err.message);
  }
}

async function api(path, method = "GET", body = null) {
  const opts = { method, headers: {} };
  if (body !== null) {
    opts.headers["Content-Type"] = "application/json";
    opts.body = JSON.stringify(body);
  }
  let res;
  try {
    res = await fetch(path, opts);
  } catch {
    throw new Error("Could not connect to the MindSpace server right now. Please refresh and try again.");
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const err = new Error(data.error || "Something went wrong. Please try again.");
    err.code = data.code || "";
    throw err;
  }
  return data;
}

let bootstrapSeq = 0;

async function loadApp(arg = false) {
  const opts = typeof arg === "object" && arg !== null ? arg : { openMoodAfter: Boolean(arg), resetView: false };
  const openMoodAfter = Boolean(opts.openMoodAfter);
  const resetView = Boolean(opts.resetView);
  const targetView = opts.targetView || null;
  const seq = ++bootstrapSeq;
  const data = await api("/api/bootstrap");
  if (seq !== bootstrapSeq) return state.data;
  state.data = data;
  populateAuthOptions(data);
  $("notif-popover")?.classList.add("hidden");

  if (!data.authenticated || !data.user) {
    state.activeView = "home";
    state.viewHistory = [];
    document.body.classList.remove("low-bandwidth");
    $("demo-banner")?.classList.add("hidden");
    $("auth-view").classList.remove("hidden");
    $("app-shell").classList.add("hidden");
    if (window.location.hash) {
      history.replaceState({ view: "auth" }, "", "/");
    }
    return data;
  }

  $("auth-view").classList.add("hidden");
  $("app-shell").classList.remove("hidden");
  const isLowBw = Boolean(data.user.low_bandwidth);
  document.body.classList.toggle("low-bandwidth", isLowBw);
  if ($("demo-banner")) {
    const isDemo = Boolean(data.user.is_demo && !isPreviewMode());
    $("demo-banner").classList.toggle("hidden", !isDemo);
    $("preview-banner").classList.toggle("hidden", !isPreviewMode());
    if (isDemo && $("demo-expiry-text")) {
      const hrs = data.user.demo_hours_left || 24;
      $("demo-expiry-text").textContent = `${hrs} ${hrs === 1 ? "hour" : "hours"} remaining`;
    }
  }
  $("topbar-user").textContent = isPreviewMode()
    ? `Browsing MindSpace Preview • ${data.user.campus_name || "Your Campus"}`
    : `Signed in as ${data.user.display_name} • ${data.user.campus_name || "Your Campus"}`;
  if ($("sidebar-campus-name")) {
    $("sidebar-campus-name").textContent = data.user.campus_name || "Your Campus Space";
  }
  if ($("sidebar-role-label")) {
    $("sidebar-role-label").textContent = data.user.role_label || "Student";
  }
  updateNotificationsUI();

  // Always default to Home Dashboard when explicitly entering from auth/demo/preview unless targetView is requested
  const hashView = window.location.hash.replace("#", "");
  const initialView = targetView && VIEW_TITLES[targetView]
    ? targetView
    : resetView
    ? "home"
    : VIEW_TITLES[hashView]
    ? hashView
    : state.activeView || "home";
  if (resetView || targetView || !history.state || history.state.view === "auth") {
    state.viewHistory = [];
    history.replaceState({ view: "home", guard: true }, "", "#home");
    history.pushState({ view: "home" }, "", "#home");
    if (initialView !== "home") {
      state.viewHistory.push("home");
      history.pushState({ view: initialView }, "", `#${initialView}`);
    }
  }
  switchView(initialView, { pushHistory: false });

  if (!data.user.onboarding_done) {
    openOnboardingModal();
  } else if (
    !isPreviewMode() &&
    (openMoodAfter ||
      (data.user.mood_popup_enabled && !sessionStorage.getItem("mindspace_mood_seen")))
  ) {
    openMoodModal();
  }
  return data;
}

function switchView(view, { pushHistory = true } = {}) {
  if (!VIEW_TITLES[view]) view = "home";
  if (pushHistory && view !== state.activeView) {
    state.viewHistory.push(state.activeView);
    history.pushState({ view }, "", `#${view}`);
  }
  state.activeView = view;
  const shell = $("app-shell");
  if (shell) shell.dataset.activeView = view;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
  });
  document.querySelectorAll(".view").forEach((s) => s.classList.add("hidden"));
  $(`view-${view}`).classList.remove("hidden");
  $("topbar-title").textContent = VIEW_TITLES[view] || "MindSpace";
  $("sidebar").classList.remove("open");
  renderActiveView();
  window.scrollTo(0, 0);
}

function renderActiveView() {
  if (!state.data?.authenticated) return;
  if (state.activeView !== "home" && state.guidedTimer) {
    clearInterval(state.guidedTimer);
    state.guidedTimer = null;
  }
  const handlers = {
    home: renderHome,
    campus: renderCampus,
    anonymous: renderAnonymous,
    reflect: renderReflect,
    circles: renderCircles,
    buddies: renderBuddies,
    support: renderSupport,
    insights: renderInsights,
    settings: renderSettings,
  };
  handlers[state.activeView]?.();
}

/* ---------------- HOME DASHBOARD ---------------- */
function renderHome() {
  if (state.guidedTimer) {
    clearInterval(state.guidedTimer);
    state.guidedTimer = null;
  }
  const { user, latest_mood, recommendations, campus_posts, circles, challenges, reflections } = state.data;
  const joinedCircles = circles.filter((c) => c.joined);
  const ex = recommendations.exercise;
  const exerciseHtml = !ex
    ? ""
    : ex.mode === "light"
    ? `
      <div class="calm-quote-bar">
        <span class="badge badge-terra">${esc(ex.title || "Daily Note")}</span>
        <span>${esc(ex.line || "")}</span>
      </div>`
    : `
      <div class="exercise-box">
        <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">
          <div>
            <strong>${esc(ex.title)}</strong>
            <span class="badge badge-terra" style="margin-left:6px;">Optional Calming Reset (Non-Medical)</span>
          </div>
          <div class="action-group">
            <button id="toggle-chime-btn" class="btn btn-outline btn-sm" type="button">${state.chimeMuted ? "Sound: Off" : "Sound: On"}</button>
            <button id="start-guided-pause" class="btn btn-soft btn-sm" type="button">Start Breathing Exercise</button>
          </div>
        </div>
        <div class="breath-stage">
          <div class="breath-orb-wrap"><div id="breath-orb" class="breath-orb"></div></div>
          <div>
            <strong id="breath-phase-label" style="display:block; font-size:0.92rem;">Quiet Breathing Circle</strong>
            <span class="tiny-note" style="margin:2px 0 0; display:block;">Optional pacing: breathe in gently as the circle expands, pause, and release slowly.</span>
          </div>
        </div>
        <ul id="guided-steps-list" class="grounding-list">${(ex.steps || []).map((s, idx) => `<li class="grounding-item" data-step-idx="${idx}" title="Click when completed"><span class="g-check">${idx + 1}</span><span>${esc(s)}</span></li>`).join("")}</ul>
        <div id="guided-pause-status" class="tiny-note hidden" style="margin-top:8px; font-weight:600; color:var(--terra-dark);"></div>
      </div>`;

  const recIcons = {
    anonymous: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>`,
    campus: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>`,
    reflect: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 19.5v-15A2.5 2.5 0 0 1 6.5 2H20v20H6.5a2.5 2.5 0 0 1 0-5H20"/></svg>`,
    circles: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg>`,
    buddies: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><polyline points="12 7 12 12 15 14"/></svg>`,
    support: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>`,
  };
  const tabCardTones = {
    anonymous: "card-rose",
    reflect: "card-lavender",
    campus: "card-sage",
    circles: "card-blue",
    buddies: "card-honey",
    support: "card-sage",
  };
  const recCards = (recommendations.cards || [])
    .map(
      (c) => `
      <div class="${tabCardTones[c.target_tab] || "card"} card-hover">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons[c.target_tab] || recIcons.reflect}</span>
          <h3 style="font-size:1.03rem; margin:0;">${esc(c.title)}</h3>
        </div>
        <p class="muted" style="font-size:0.89rem;">${esc(c.desc)}</p>
        <button class="btn btn-soft btn-sm" data-goto="${esc(c.target_tab)}" type="button">${esc(c.cta)}</button>
      </div>`
    )
    .join("");

  const moodKey = String(latest_mood || "calm").toLowerCase();
  const moodFaceSvg = MOOD_SVGS[moodKey] || MOOD_SVGS.calm;
  const moodTone = moodKey === "happy" || moodKey === "calm"
    ? { heroCls: "tone-sage", badgeCls: "badge-sage" }
    : moodKey === "lonely" || moodKey === "sad"
    ? { heroCls: "tone-rose", badgeCls: "badge-rose" }
    : moodKey === "unsure" || moodKey === "okay"
    ? { heroCls: "tone-lavender", badgeCls: "badge-lavender" }
    : { heroCls: "tone-terra", badgeCls: "badge-terra" };

  $("view-home").innerHTML = `
    <div class="page-hero-scene ${moodTone.heroCls}">
      <div class="scene-row" style="align-items:flex-start;">
        <div class="scene-copy">
          <span class="badge ${moodTone.badgeCls}">Current Mood: ${esc(recommendations.label || latest_mood)}</span>
          <h2 style="margin-top:8px;">Welcome back, ${esc(user.display_name)}.</h2>
          <p class="muted" style="margin-bottom:3px;"><strong>${esc(recommendations.headline)}</strong></p>
          <p class="muted" style="margin-bottom:0;">${esc(recommendations.summary)}</p>
        </div>
        <div style="display:flex; align-items:center; gap:12px;">
          <div class="scene-svg-stage" style="width:82px; height:82px;" aria-hidden="true">${moodFaceSvg}</div>
          <button id="home-change-mood" class="btn btn-outline btn-sm" type="button">Change Mood</button>
        </div>
      </div>
      ${exerciseHtml}
    </div>

    <h3 style="margin-bottom:12px;">Suggested for You Right Now <span class="badge badge-lavender">Supportive, not diagnostic</span></h3>
    <div class="grid-3" style="margin-bottom:22px;">${recCards}</div>

    <div class="grid-2">
      <div class="card-rose card-hover">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons.anonymous}</span>
          <div>
            <span class="eyebrow eyebrow-rose" style="margin-bottom:2px;">Safe Space</span>
            <h3 style="margin:0;">Anonymous Space</h3>
          </div>
        </div>
        <p class="muted">Share stress or loneliness under a rotating alias—no profile links shown.</p>
        <button class="btn btn-primary btn-sm" data-goto="anonymous" type="button">Enter Anonymous Space</button>
      </div>

      <div class="card-lavender card-hover">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons.reflect}</span>
          <div>
            <span class="eyebrow eyebrow-lavender" style="margin-bottom:2px;">Private Journal</span>
            <h3 style="margin:0;">Private Reflection</h3>
          </div>
        </div>
        <p class="muted">${reflections.length} private ${reflections.length === 1 ? "entry" : "entries"} saved to your account—visible only to you.</p>
        <button class="btn btn-lavender btn-sm" data-goto="reflect" type="button">Open Private Reflection</button>
      </div>

      <div class="card-sage card-hover">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons.campus}</span>
          <h3 style="margin:0;">Latest in Campus Community</h3>
        </div>
        ${
          campus_posts.slice(0, 2).map((p) => `
            <div style="padding:7px 0; border-bottom:1px solid var(--sage-border);">
              <div style="font-weight:600; font-size:0.91rem;">${esc(p.title)}</div>
              <div class="muted" style="font-size:0.79rem;">${esc(p.circle)} &bull; by ${esc(p.author_display)}</div>
            </div>`).join("") || `<p class="muted">No campus posts yet.</p>`
        }
        <button class="btn btn-sage btn-sm" style="margin-top:12px;" data-goto="campus" type="button">View Campus Community</button>
      </div>

      <div class="card-honey card-hover">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons.buddies}</span>
          <h3 style="margin:0;">Interest Circles &amp; Activities</h3>
        </div>
        <p class="muted" style="margin-bottom:6px;">Joined: ${joinedCircles.map((c) => esc(c.name)).join(", ") || "None yet"}.</p>
        <p class="muted">Next activity: <strong>${esc(challenges[0]?.title || "Campus Photo Walk")}</strong> (${esc(challenges[0]?.when_text || "This week")})</p>
        <div class="action-group">
          <button class="btn btn-honey btn-sm" data-goto="circles" type="button">Interest Circles</button>
          <button class="btn btn-outline btn-sm" data-goto="buddies" type="button">Find a Buddy</button>
          <button class="btn btn-terra-outline btn-sm" data-goto="support" type="button">Support</button>
        </div>
      </div>
    </div>
  `;

  $("home-change-mood").onclick = openMoodModal;
  $("guided-steps-list")?.querySelectorAll(".grounding-item").forEach((li) => {
    li.onclick = () => {
      const done = li.classList.toggle("grounding-done");
      const badge = li.querySelector(".g-check");
      if (badge) badge.textContent = done ? "✓" : String(Number(li.dataset.stepIdx) + 1);
    };
  });
  const chimeBtn = $("toggle-chime-btn");
  if (chimeBtn) {
    chimeBtn.onclick = () => {
      state.chimeMuted = !state.chimeMuted;
      chimeBtn.textContent = state.chimeMuted ? "Sound: Off" : "Sound: On";
      if (!state.chimeMuted) playSoftChime();
    };
  }
  const pauseBtn = $("start-guided-pause");
  if (pauseBtn && recommendations.exercise) {
    if (state.guidedTimer) {
      clearInterval(state.guidedTimer);
      state.guidedTimer = null;
    }
    const phases = [
      { cls: "inhale", label: "Breathe In Gently..." },
      { cls: "hold", label: "Pause Softly..." },
      { cls: "exhale", label: "Exhale Slowly..." },
    ];
    pauseBtn.onclick = () => {
      const items = [...$("guided-steps-list").querySelectorAll("li")];
      const status = $("guided-pause-status");
      const orb = $("breath-orb");
      const phaseLabel = $("breath-phase-label");
      if (state.guidedTimer) {
        clearInterval(state.guidedTimer);
        state.guidedTimer = null;
        items.forEach((li) => li.classList.remove("active-step"));
        orb?.classList.remove("inhale", "hold", "exhale");
        if (phaseLabel) phaseLabel.textContent = "Quiet Breathing Circle";
        status.classList.add("hidden");
        pauseBtn.textContent = "Start Breathing Exercise";
        return;
      }
      let step = 0;
      const highlight = (idx) => {
        items.forEach((li, i) => li.classList.toggle("active-step", i === idx));
        const p = phases[idx % phases.length];
        orb?.classList.remove("inhale", "hold", "exhale");
        orb?.classList.add(p.cls);
        if (phaseLabel) phaseLabel.textContent = p.label;
        playSoftChime();
        status.textContent = `Step ${idx + 1} of ${items.length}: ${items[idx].textContent}`;
        status.classList.remove("hidden");
      };
      highlight(0);
      pauseBtn.textContent = "Stop";
      state.guidedTimer = setInterval(() => {
        step += 1;
        if (step >= items.length) {
          clearInterval(state.guidedTimer);
          state.guidedTimer = null;
          items.forEach((li) => li.classList.remove("active-step"));
          orb?.classList.remove("inhale", "hold", "exhale");
          if (phaseLabel) phaseLabel.textContent = "Exercise Complete — Take Your Time";
          status.textContent = "Nice job taking a quiet moment for yourself.";
          pauseBtn.textContent = "Repeat Exercise";
          return;
        }
        highlight(step);
      }, 4200);
    };
  }
  $("view-home").querySelectorAll("[data-goto]").forEach((btn) => {
    btn.onclick = () => switchView(btn.dataset.goto);
  });
}

/* ---------------- CAMPUS COMMUNITY ---------------- */
function renderCampus() {
  const { categories, campus_posts, peer_matches, user } = state.data;
  const filtered =
    state.campusCategory === "All"
      ? campus_posts
      : campus_posts.filter((p) => p.circle === state.campusCategory);

  const chips = ["All", ...categories]
    .map(
      (cat) =>
        `<button class="chip ${state.campusCategory === cat ? "active" : ""}" data-cat="${esc(cat)}" type="button">${esc(cat)}</button>`
    )
    .join("");

  const postsHtml = filtered.length
    ? filtered
        .map((p) => {
          const isMine = Boolean(p.is_mine);
          const myReacts = new Set(p.my_reactions || []);
          const authorLabel = isMine ? `<span class="badge badge-you">You</span>` : `<span class="author-chip">${avatarCrest(p.author_display)}<strong>${esc(p.author_display)}</strong></span>`;
          const topRight = isMine
            ? `<div class="more-wrap">
                 <button class="more-btn" data-more-btn type="button" aria-label="Post options">&#8943;</button>
                 <div class="more-menu hidden">
                   <button type="button" data-edit-campus="${p.id}">Edit Post</button>
                   <button type="button" class="danger" data-del-campus="${p.id}">Delete Post</button>
                 </div>
               </div>`
            : `<div class="action-group">
                 <button class="btn btn-ghost btn-sm" data-block="${esc(p.author_display)}" type="button">Block</button>
                 <button class="btn btn-ghost btn-sm" data-report-post="${p.id}" type="button">Report</button>
               </div>`;
          const reactionsHtml = isMine
            ? `<div class="own-stats">
                 <span>Me too: <strong>${p.me_too_count}</strong></span>
                 <span>&bull;</span>
                 <span>Rooting for you: <strong>${p.rooting_count}</strong></span>
               </div>`
            : `<div class="action-group">
                 <button class="btn btn-soft btn-sm btn-react ${myReacts.has("me_too") ? "reacted" : ""}" data-react="${p.id}" data-kind="me_too" type="button">
                   Me too ${myReacts.has("me_too") ? "&#10003;" : ""} (${p.me_too_count})
                 </button>
                 <button class="btn btn-outline btn-sm btn-react ${myReacts.has("rooting") ? "reacted" : ""}" data-react="${p.id}" data-kind="rooting" type="button">
                   Rooting for you ${myReacts.has("rooting") ? "&#10003;" : ""} (${p.rooting_count})
                 </button>
               </div>`;
          return `
      <article class="post-card ${isMine ? "is-mine" : ""}">
        <div class="post-meta">
          <span><span class="badge">${esc(p.circle)}</span> &nbsp;${authorLabel} &bull; ${esc(p.created_at)}</span>
          ${topRight}
        </div>
        <div class="post-title">${esc(p.title)}</div>
        <div class="post-body">${esc(p.body)}</div>
        <div class="post-actions">${reactionsHtml}</div>
        <div class="reply-list">
          ${(p.replies || []).map((r) => `
            <div class="reply-item">
              <div class="reply-content"><strong>${r.is_mine ? "You" : esc(r.author_display)}:</strong> ${esc(r.body)}</div>
              ${r.is_mine ? `
                <div class="more-wrap">
                  <button class="more-btn" data-more-btn type="button" aria-label="Comment options">&#8943;</button>
                  <div class="more-menu hidden">
                    <button type="button" data-edit-creply="${p.id}:${r.id}">Edit Comment</button>
                    <button type="button" class="danger" data-del-creply="${r.id}">Delete Comment</button>
                  </div>
                </div>` : ""}
            </div>`).join("")}
          <form class="reply-form" data-reply-post="${p.id}">
            <input type="text" placeholder="Write a kind comment..." required maxlength="400" />
            <button class="btn btn-outline btn-sm" type="submit">Comment</button>
          </form>
        </div>
      </article>`;
        })
        .join("")
    : `<div class="card"><p class="muted">No posts in this category yet. Start a welcoming conversation!</p></div>`;

  $("view-campus").innerHTML = `
    <div class="page-hero-scene tone-sage">
      <div class="scene-row">
        <div class="scene-copy">
          <span class="eyebrow eyebrow-sage">Sage &amp; Peer Space &bull; Scoped to Your College</span>
          <h2 style="margin-bottom:4px;">Campus Community</h2>
          <p class="muted" style="margin-bottom:0;">Share honest student stories, study tips, and encouraging support (&ldquo;Me too&rdquo;, &ldquo;Rooting for you&rdquo;) inside your campus.</p>
        </div>
        <div class="scene-svg-stage" aria-hidden="true">${PAGE_SCENES.campus}</div>
      </div>
    </div>

    <div class="split-main">
      <div>
        <div class="chip-row">${chips}</div>
        <div class="feed-list">${postsHtml}</div>
      </div>

      <div class="stack">
        <div class="card-sage">
          <h3>Share with Campus Community</h3>
          <p class="muted">Posting as <strong>${esc(user.use_nickname ? user.display_name : `${user.display_name} (Campus)`)}</strong>. Supportive reactions only.</p>
          <form id="campus-post-form" class="stack">
            <div class="field">
              <label for="cp-cat">Category</label>
              <select id="cp-cat">${categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}</select>
            </div>
            <div class="field">
              <label for="cp-title">Title</label>
              <input id="cp-title" type="text" placeholder="Share a thought, update, or question..." required maxlength="120" />
            </div>
            <div class="field">
              <label for="cp-body">Details</label>
              <textarea id="cp-body" placeholder="Write respectfully..." required maxlength="800"></textarea>
            </div>
            <button class="btn btn-primary" type="submit">Publish Post</button>
          </form>
        </div>

        <div class="card-blue">
          <h4>Students with Similar Interests</h4>
          ${
            peer_matches.length
              ? peer_matches
                  .map(
                    (pm) => `
                  <div style="padding:8px 0; border-bottom:1px solid var(--blue-border); font-size:0.86rem;">
                    <strong>${esc(pm.display_name)}</strong>
                    <div class="muted" style="font-size:0.8rem;">${esc(pm.interests)}</div>
                  </div>`
                  )
                  .join("")
              : `<p class="muted">Create additional student accounts to discover peers here.</p>`
          }
        </div>
      </div>
    </div>
  `;

  $("view-campus").querySelectorAll("[data-cat]").forEach((b) => {
    b.onclick = () => {
      state.campusCategory = b.dataset.cat;
      renderCampus();
    };
  });

  $("campus-post-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/campus-posts", "POST", {
        circle: $("cp-cat").value,
        title: $("cp-title").value,
        body: $("cp-body").value,
      });
      if (res.show_helpline_nudge) showHelplineNudge();
      showToast("Posted to Campus Community.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };

  wireThreeDotMenus($("view-campus"));

  $("view-campus").querySelectorAll("[data-edit-campus]").forEach((b) => {
    b.onclick = () => {
      const post = campus_posts.find((x) => x.id === Number(b.dataset.editCampus));
      if (post) openEditModal({ kind: "campus", id: post.id, title: post.title, body: post.body });
    };
  });

  $("view-campus").querySelectorAll("[data-del-campus]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/campus-posts/delete", "POST", { post_id: Number(b.dataset.delCampus) });
      showToast("Post deleted.");
      await loadApp();
    };
  });

  $("view-campus").querySelectorAll("[data-edit-creply]").forEach((b) => {
    b.onclick = () => {
      const [postId, repId] = b.dataset.editCreply.split(":").map(Number);
      const post = campus_posts.find((x) => x.id === postId);
      const rep = post?.replies?.find((r) => r.id === repId);
      if (rep) openEditModal({ kind: "campus_reply", id: rep.id, body: rep.body });
    };
  });

  $("view-campus").querySelectorAll("[data-del-creply]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/campus-posts/reply/delete", "POST", { id: Number(b.dataset.delCreply) });
      showToast("Comment deleted.");
      await loadApp();
    };
  });

  $("view-campus").querySelectorAll("[data-react]").forEach((b) => {
    b.onclick = async () => {
      try {
        await api("/api/campus-posts/react", "POST", { post_id: Number(b.dataset.react), kind: b.dataset.kind });
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("view-campus").querySelectorAll("[data-reply-post]").forEach((form) => {
    form.onsubmit = async (e) => {
      e.preventDefault();
      const input = form.querySelector("input");
      try {
        const res = await api("/api/campus-posts/reply", "POST", {
          post_id: Number(form.dataset.replyPost),
          body: input.value,
        });
        if (res.show_helpline_nudge) showHelplineNudge();
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("view-campus").querySelectorAll("[data-report-post]").forEach((b) => {
    b.onclick = async () => {
      const res = await api("/api/campus-posts/report", "POST", { post_id: Number(b.dataset.reportPost) });
      showToast(res.message);
      await loadApp();
    };
  });

  $("view-campus").querySelectorAll("[data-block]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/block-author", "POST", { author_display: b.dataset.block });
      showToast(`Blocked ${b.dataset.block}. You can unblock anytime in Privacy & Settings.`);
      await loadApp();
    };
  });
}

/* ---------------- ANONYMOUS SPACE ---------------- */
function renderAnonymous() {
  const { anonymous_messages } = state.data;
  const claims = getAnonClaims();
  const replyClaims = getAnonReplyClaims();

  const ANON_STARTERS = [
    { label: "Wish I could say...", fill: "Something I wish I could say out loud right now is " },
    { label: "Quietly struggling...", fill: "Something I have been struggling with quietly lately is " },
    { label: "Just need listening", fill: "I do not need advice right now—I just need someone to listen about " },
  ];

  const getVisibleAnon = () => {
    const q = state.anonSearch.trim().toLowerCase();
    return anonymous_messages
      .filter((m) => !state.leftAnonIds.has(m.id))
      .filter((m) => state.anonTopic === "All" || m.topic === state.anonTopic)
      .filter((m) => {
        if (!q) return true;
        const replyText = (m.replies || []).map((r) => `${r.alias} ${r.body}`).join(" ");
        return `${m.topic} ${m.alias} ${m.message} ${replyText}`.toLowerCase().includes(q);
      });
  };

  const buildAnonCardsHtml = () => {
    const visible = getVisibleAnon();
    if (!visible.length) {
      const hasFilter = state.anonTopic !== "All" || state.anonSearch.trim().length > 0;
      return `<div class="card" style="display:flex;align-items:center;gap:16px;flex-wrap:wrap;">
        <div class="banner-art-box" aria-hidden="true">${SECTION_ART.anonymous}</div>
        <div style="flex:1;min-width:220px;">
          <strong>${hasFilter ? "No matching anonymous threads" : "Quiet corner right now"}</strong>
          <p class="muted" style="margin:4px 0 8px;">${hasFilter ? "Try clearing your search or switching back to All topics." : "No anonymous conversations right now—start the first gentle thought on the right."}</p>
          ${hasFilter ? `<button id="anon-clear-filters" class="btn btn-outline btn-sm" type="button">Show All Conversations</button>` : ""}
        </div>
      </div>`;
    }
    return visible
      .map((m) => {
        const claimToken = claims[String(m.id)] || "";
        const isMine = Boolean(claimToken);
        const authorBadge = isMine
          ? `<span class="badge badge-you">You</span> <span class="muted" style="font-size:0.8rem;">(${esc(m.alias)})</span>`
          : `<strong>${esc(m.alias)}</strong>`;
        const topRight = isMine
          ? `<div class="more-wrap">
               <button class="more-btn" data-more-btn type="button" aria-label="Anonymous post options">&#8943;</button>
               <div class="more-menu hidden">
                 <button type="button" data-edit-anon="${m.id}">Edit Message</button>
                 <button type="button" class="danger" data-del-anon="${m.id}">Delete Message</button>
               </div>
             </div>`
          : `<div class="action-group">
               <button class="btn btn-ghost btn-sm" data-anon-leave="${m.id}" type="button">Leave</button>
               <button class="btn btn-ghost btn-sm" data-anon-block="${esc(m.alias)}" type="button">Block</button>
               <button class="btn btn-ghost btn-sm" data-anon-report="${m.id}" type="button">Report</button>
             </div>`;
        const supportArea = isMine
          ? `<div class="own-stats"><span>I hear you: <strong>${m.support_count}</strong></span></div>`
          : `<button class="btn btn-soft btn-sm btn-react ${m.my_supported ? "reacted" : ""}" data-anon-support="${m.id}" type="button">
               I hear you ${m.my_supported ? "&#10003;" : ""} (${m.support_count})
             </button>`;
        return `
      <article class="post-card anon-card ${isMine ? "is-mine" : ""}">
        <div class="post-meta">
          <span class="author-chip"><span class="badge badge-terra">${esc(m.topic)}</span> ${isMine ? authorBadge : `${avatarCrest(m.alias, true)}${authorBadge}`} &bull; ${esc(m.created_at)}</span>
          ${topRight}
        </div>
        <div class="post-body">${esc(m.message)}</div>
        <div class="post-actions">${supportArea}</div>
        <div class="reply-list">
          ${(m.replies || []).map((r) => {
            const isMyRep = Boolean(replyClaims[String(r.id)]);
            const repAuthor = isMyRep ? `<span class="badge badge-you">You</span> <span class="muted">(${esc(r.alias)})</span>` : `<strong>${esc(r.alias)}:</strong>`;
            return `
              <div class="reply-item">
                <div class="reply-content">${repAuthor} ${esc(r.body)}</div>
                ${isMyRep ? `
                  <div class="more-wrap">
                    <button class="more-btn" data-more-btn type="button" aria-label="Reply options">&#8943;</button>
                    <div class="more-menu hidden">
                      <button type="button" data-edit-anon-reply="${m.id}:${r.id}">Edit Reply</button>
                      <button type="button" class="danger" data-del-anon-reply="${r.id}">Delete Reply</button>
                    </div>
                  </div>` : ""}
              </div>`;
          }).join("")}
          <form class="reply-form" data-anon-reply="${m.id}">
            <input type="text" placeholder="Reply gently under a fresh anonymous alias..." required maxlength="450" />
            <button class="btn btn-outline btn-sm" type="submit">Send Support</button>
          </form>
        </div>
      </article>`;
      })
      .join("");
  };

  const topicChips = ["All", ...ANON_TOPICS]
    .map(
      (t) =>
        `<button class="chip ${state.anonTopic === t ? "active" : ""}" data-atopic="${esc(t)}" type="button">${esc(t)}</button>`
    )
    .join("");

  $("view-anonymous").innerHTML = `
    <div class="page-hero-scene tone-rose">
      <div class="scene-row">
        <div class="scene-copy">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:4px;">
            <span class="eyebrow eyebrow-rose" style="margin-bottom:0;">Zero-ID Alias Separation &bull; Quiet Corner</span>
            <button id="ask-no-judge-btn" class="btn btn-soft btn-sm" type="button">Ask Without Judgement</button>
          </div>
          <h2 style="margin-bottom:6px;">Anonymous Space</h2>
          <p class="muted" style="margin-bottom:4px;">Every post uses a rotating alias (like <em>Quiet Cloud #34</em>)—no user IDs or profile links are stored on anonymous messages.</p>
          <p class="tiny-note" style="margin-top:0;"><strong>Safety Notice:</strong> Anti-bullying moderation, community reports, and crisis helpline nudges still apply.</p>
        </div>
        <div class="scene-svg-stage" aria-hidden="true">${PAGE_SCENES.anonymous}</div>
      </div>
    </div>

    <div class="split-main">
      <div>
        <div class="anon-search-bar">
          <input id="anon-search-input" type="search" value="${esc(state.anonSearch)}" placeholder="Search feelings, topics, or supportive replies..." aria-label="Search anonymous conversations" />
        </div>
        <div class="chip-row">${topicChips}</div>
        <div id="anon-feed-list" class="feed-list">${buildAnonCardsHtml()}</div>
      </div>

      <div class="card-rose">
        <h3>Start an Anonymous Conversation</h3>
        <p class="muted">Appear under a fresh temporary alias. Leave or block any thread anytime.</p>
        <div class="starter-row" aria-label="Conversation starters">
          ${ANON_STARTERS.map((s) => `<button type="button" class="starter-chip" data-anon-starter="${esc(s.fill)}">${esc(s.label)}</button>`).join("")}
        </div>
        <form id="anon-form" class="stack">
          <div class="field">
            <label for="anon-topic-sel">Topic</label>
            <select id="anon-topic-sel">${ANON_TOPICS.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("")}</select>
          </div>
          <div class="field">
            <label for="anon-msg">What is weighing on your mind?</label>
            <textarea id="anon-msg" placeholder="Share freely without judgement..." required maxlength="900"></textarea>
          </div>
          <button class="btn btn-primary" type="submit">Post Anonymously</button>
        </form>
      </div>
    </div>
  `;

  const wireAnonFeedActions = () => {
    const feedRoot = $("anon-feed-list");
    if (!feedRoot) return;
    wireThreeDotMenus(feedRoot);

    $("anon-clear-filters")?.addEventListener("click", () => {
      state.anonTopic = "All";
      state.anonSearch = "";
      renderAnonymous();
    });

    feedRoot.querySelectorAll("[data-edit-anon]").forEach((b) => {
      b.onclick = () => {
        const msg = anonymous_messages.find((x) => x.id === Number(b.dataset.editAnon));
        const claimsMap = getAnonClaims();
        if (msg) {
          openEditModal({
            kind: "anonymous",
            id: msg.id,
            body: msg.message,
            claimToken: claimsMap[String(msg.id)],
          });
        }
      };
    });

    feedRoot.querySelectorAll("[data-del-anon]").forEach((b) => {
      b.onclick = async () => {
        const id = Number(b.dataset.delAnon);
        const claimsMap = getAnonClaims();
        try {
          await api("/api/anonymous/delete", "POST", { id, claim_token: claimsMap[String(id)] || "" });
          removeAnonClaim(id);
          showToast("Anonymous message deleted.");
          await loadApp();
        } catch (err) {
          showToast(err.message);
        }
      };
    });

    feedRoot.querySelectorAll("[data-edit-anon-reply]").forEach((b) => {
      b.onclick = () => {
        const [threadId, repId] = b.dataset.editAnonReply.split(":").map(Number);
        const msg = anonymous_messages.find((x) => x.id === threadId);
        const rep = msg?.replies?.find((r) => r.id === repId);
        const claimsMap = getAnonReplyClaims();
        if (rep) {
          openEditModal({
            kind: "anon_reply",
            id: rep.id,
            body: rep.body,
            claimToken: claimsMap[String(rep.id)] || "",
          });
        }
      };
    });

    feedRoot.querySelectorAll("[data-del-anon-reply]").forEach((b) => {
      b.onclick = async () => {
        const id = Number(b.dataset.delAnonReply);
        const claimsMap = getAnonReplyClaims();
        try {
          await api("/api/anonymous/reply/delete", "POST", { id, claim_token: claimsMap[String(id)] || "" });
          removeAnonReplyClaim(id);
          showToast("Anonymous reply deleted.");
          await loadApp();
        } catch (err) {
          showToast(err.message);
        }
      };
    });

    feedRoot.querySelectorAll("[data-anon-support]").forEach((b) => {
      b.onclick = async () => {
        try {
          const id = Number(b.dataset.anonSupport);
          const claimsMap = getAnonClaims();
          await api("/api/anonymous/support", "POST", { id, claim_token: claimsMap[String(id)] || "" });
          await loadApp();
        } catch (err) {
          showToast(err.message);
        }
      };
    });

    feedRoot.querySelectorAll("[data-anon-reply]").forEach((form) => {
      form.onsubmit = async (e) => {
        e.preventDefault();
        const input = form.querySelector("input");
        try {
          const res = await api("/api/anonymous/reply", "POST", {
            thread_id: Number(form.dataset.anonReply),
            body: input.value,
          });
          saveAnonReplyClaim(res.reply.id, res.claim_token);
          if (res.show_helpline_nudge) showHelplineNudge();
          showToast(`Replied anonymously as ${res.reply.alias}.`);
          await loadApp();
        } catch (err) {
          showToast(err.message);
        }
      };
    });

    feedRoot.querySelectorAll("[data-anon-leave]").forEach((b) => {
      b.onclick = () => {
        state.leftAnonIds.add(Number(b.dataset.anonLeave));
        showToast("Conversation hidden from your view.");
        $("anon-feed-list").innerHTML = buildAnonCardsHtml();
        wireAnonFeedActions();
      };
    });

    feedRoot.querySelectorAll("[data-anon-block]").forEach((b) => {
      b.onclick = async () => {
        const alias = b.dataset.anonBlock;
        try {
          await api("/api/block-author", "POST", { author_display: alias });
          showToast(`Blocked ${alias}. Manage blocked aliases in Privacy & Settings.`);
          await loadApp();
        } catch (err) {
          showToast(err.message);
        }
      };
    });

    feedRoot.querySelectorAll("[data-anon-report]").forEach((b) => {
      b.onclick = async () => {
        const res = await api("/api/anonymous/report", "POST", { id: Number(b.dataset.anonReport) });
        showToast(res.message);
        await loadApp();
      };
    });
  };

  wireAnonFeedActions();

  $("anon-search-input")?.addEventListener("input", (e) => {
    state.anonSearch = e.target.value;
    $("anon-feed-list").innerHTML = buildAnonCardsHtml();
    wireAnonFeedActions();
  });

  $("view-anonymous").querySelectorAll("[data-atopic]").forEach((b) => {
    b.onclick = () => {
      state.anonTopic = b.dataset.atopic;
      renderAnonymous();
    };
  });

  $("view-anonymous").querySelectorAll("[data-anon-starter]").forEach((b) => {
    b.onclick = () => {
      const box = $("anon-msg");
      if (!box) return;
      box.value = b.dataset.anonStarter;
      box.focus();
      box.setSelectionRange(box.value.length, box.value.length);
    };
  });

  const askBtn = $("ask-no-judge-btn");
  if (askBtn) {
    askBtn.onclick = () => {
      state.anonTopic = "Ask Without Judgement";
      renderAnonymous();
      const sel = $("anon-topic-sel");
      if (sel) sel.value = "Ask Without Judgement";
      $("anon-msg")?.focus();
    };
  }

  $("anon-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/anonymous", "POST", {
        topic: $("anon-topic-sel").value,
        message: $("anon-msg").value,
      });
      saveAnonClaim(res.message_item.id, res.claim_token);
      if (res.show_helpline_nudge) showHelplineNudge();
      showToast(`Shared anonymously as ${res.message_item.alias}.`);
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };
}

/* ---------------- PRIVATE REFLECTION & AI SPACE ---------------- */
function renderReflect() {
  const { reflections, checkins, personal_patterns, ai_mode } = state.data;
  const isGemini = ai_mode === "gemini";
  const aiLabel = isGemini
    ? "Gemini Reflection Companion (Non-Diagnostic)"
    : "Demo Reflection Companion (Local Rule-Based Demo · Non-Diagnostic)";
  const companionHeading = isGemini
    ? "MindSpace Reflection Companion (Non-Diagnostic)"
    : "Demo Reflection Companion (Local Rule-Based · Non-Diagnostic)";

  const ribbonHtml = (personal_patterns?.mood_ribbon || []).length
    ? personal_patterns.mood_ribbon
        .map((m) => `<span class="ribbon-pill" style="text-transform:capitalize;">${esc(m)}</span>`)
        .join("")
    : `<span class="muted" style="font-size:0.84rem;">Check in when ready to build your private mood ribbon.</span>`;

  const cuesHtml = (personal_patterns?.helpful_cues || []).length
    ? `<div class="cue-list">${personal_patterns.helpful_cues.map((c) => `<span class="cue-chip">Helped before: ${esc(c)}</span>`).join("")}</div>`
    : "";

  const patternCardHtml = `
    <div class="pattern-card">
      <div class="post-meta" style="margin-bottom:4px;">
        <span class="badge badge-terra">What Helped Me • Private Pattern Card</span>
        <span class="tiny-note" style="margin:0;">Visible only to you • Not diagnostic</span>
      </div>
      <p class="muted" style="font-size:0.9rem; margin-bottom:8px;">${esc(personal_patterns?.summary || "Your recent reflections stay completely private to your account.")}</p>
      <div class="mood-ribbon">${ribbonHtml}</div>
      ${cuesHtml}
    </div>`;

  const prompts = [
    "I failed my exam and I am scared to tell my parents.",
    "I feel lonely even when I am surrounded by people.",
    "Feeling nervous as I have to present my project.",
    "I had a really good day today.",
  ];

  const entriesHtml = reflections.length
    ? reflections
        .map((r) => {
          const followupsHtml = (r.turns || [])
            .map((t) =>
              t.role === "user"
                ? `<div class="reflect-turn-user"><strong style="font-size:0.78rem; color:var(--brown-muted); display:block; margin-bottom:2px;">You</strong>${esc(t.content)}</div>`
                : `<div class="ai-bubble"><div class="ai-bubble-head"><span class="ai-spark-badge" aria-hidden="true">&#10022;</span><strong style="font-size:0.8rem; color:var(--terra-dark);">${esc(companionHeading)}</strong></div>${esc(t.content)}</div>`
            )
            .join("");
          return `
      <div class="reflection-entry">
        <div class="post-meta">
          <span><span class="badge">Private Entry</span> &bull; ${esc(r.created_at)}</span>
          <button class="btn btn-ghost btn-sm" data-del-ref="${r.id}" type="button">Delete</button>
        </div>
        <div style="font-weight:600; color:var(--brown);">${esc(r.user_text)}</div>
        <div class="ai-bubble">
          <div class="ai-bubble-head"><span class="ai-spark-badge" aria-hidden="true">&#10022;</span><strong style="font-size:0.8rem; color:var(--terra-dark);">${esc(companionHeading)}</strong></div>
          ${esc(r.ai_reply)}
        </div>
        ${followupsHtml}
        <form class="reply-form reflect-reply-form" data-reply-ref="${r.id}">
          <input type="text" placeholder="Reply gently to continue reflecting..." required maxlength="1200" />
          <button class="btn btn-soft btn-sm" type="submit">Continue</button>
        </form>
      </div>`;
        })
        .join("")
    : `<div class="card" style="display:flex;align-items:center;gap:14px;"><div class="banner-art-box" aria-hidden="true">${SECTION_ART.reflect}</div><div><strong>No private reflections yet</strong><p class="muted" style="margin:4px 0 0;">Write honestly above or pick one of the starter prompts—everything stays private to your account.</p></div></div>`;

  const moodTimeline = checkins.length
    ? checkins
        .map(
          (c) => `
      <div class="timeline-item">
        <div>
          <strong style="text-transform:capitalize;">${esc(c.mood)}</strong>
          <span class="muted" style="font-size:0.8rem;"> &bull; ${esc(c.created_at)}</span>
          ${c.note ? `<div class="muted" style="font-size:0.85rem;">${esc(c.note)}</div>` : ""}
        </div>
        <button class="btn btn-ghost btn-sm" data-del-mood="${c.id}" type="button">&times;</button>
      </div>`
        )
        .join("")
    : `<p class="muted">No mood check-ins saved yet.</p>`;

  $("view-reflect").innerHTML = `
    <div class="page-hero-scene tone-lavender">
      <div class="scene-row">
        <div class="scene-copy">
          <span class="eyebrow eyebrow-lavender">Private by Default &bull; ${esc(aiLabel)}</span>
          <h2 style="margin-bottom:4px;">Private Reflection Space</h2>
          <p class="muted" style="margin-bottom:4px;">Your thoughts stay strictly private to your account—reflective support only, never medical diagnosis.</p>
          ${isGemini ? "" : `<p class="tiny-note" style="margin-top:0;">Local demo companion active (live Gemini API key not set on this server).</p>`}
        </div>
        <div class="scene-svg-stage" aria-hidden="true">${PAGE_SCENES.reflect}</div>
      </div>
    </div>

    <div class="split-main">
      <div class="stack">
        <div class="card-lavender">
          <h3 style="margin-bottom:8px;">Write a Private Reflection</h3>
          <div class="chip-row">
            ${prompts.map((pr) => `<button class="chip" data-prompt="${esc(pr)}" type="button">${esc(pr)}</button>`).join("")}
          </div>
          <form id="reflect-form" class="stack">
            <textarea id="reflect-text" placeholder="Write honestly about your day, worries, or small wins..." required maxlength="1200"></textarea>
            <button class="btn btn-primary" type="submit">Save &amp; Reflect Gently</button>
          </form>
        </div>

        ${patternCardHtml}
        <div class="feed-list">${entriesHtml}</div>
      </div>

      <div class="card-blue">
        <h3>Personal Mood History</h3>
        <p class="muted">Visible only to you—never compared or ranked.</p>
        <div class="stack">${moodTimeline}</div>
      </div>
    </div>
  `;

  $("view-reflect").querySelectorAll("[data-prompt]").forEach((b) => {
    b.onclick = () => {
      $("reflect-text").value = b.dataset.prompt;
      $("reflect-text").focus();
    };
  });

  $("reflect-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/reflections", "POST", { text: $("reflect-text").value });
      if (res.show_helpline_nudge) showHelplineNudge();
      showToast("Private reflection saved.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };

  $("view-reflect").querySelectorAll("[data-del-ref]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/reflections/delete", "POST", { id: Number(b.dataset.delRef) });
      showToast("Reflection deleted.");
      await loadApp();
    };
  });

  $("view-reflect").querySelectorAll("[data-reply-ref]").forEach((form) => {
    form.onsubmit = async (e) => {
      e.preventDefault();
      const input = form.querySelector("input");
      try {
        const res = await api("/api/reflections/reply", "POST", {
          reflection_id: Number(form.dataset.replyRef),
          text: input.value,
        });
        if (res.show_helpline_nudge) showHelplineNudge();
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("view-reflect").querySelectorAll("[data-del-mood]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/checkin/delete", "POST", { id: Number(b.dataset.delMood) });
      showToast("Mood entry removed.");
      await loadApp();
    };
  });
}

/* ---------------- INTEREST CIRCLES ---------------- */
function renderCircles() {
  const { circles, circle_posts } = state.data;
  const visiblePosts =
    state.circleFilter === "All"
      ? circle_posts
      : circle_posts.filter((p) => p.circle_name === state.circleFilter);

  const circleCards = circles
    .map(
      (c) => `
    <div class="card circle-card-item ${CIRCLE_TONES[c.name] || "tone-blue"} ${c.joined ? "is-joined" : ""}">
      <div class="circle-head-row">
        <span class="circle-icon-badge" aria-hidden="true">${CIRCLE_ICONS[c.name] || CIRCLE_ICONS["Study Groups"]}</span>
        <div style="flex:1; min-width:0;">
          <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:6px;">
            <h4 style="font-size:0.98rem; margin-bottom:2px;">${esc(c.name)}</h4>
            <span class="badge">${c.members_count}</span>
          </div>
        </div>
      </div>
      <p class="muted" style="font-size:0.84rem; margin-bottom:12px;">${esc(c.desc)}</p>
      <div class="action-group">
        <button class="btn ${c.joined ? "btn-outline" : "btn-primary"} btn-sm" data-join-circle="${esc(c.name)}" type="button">
          ${c.joined ? "Joined ✓" : "Join Circle"}
        </button>
        <button class="btn btn-ghost btn-sm" data-filter-circle="${esc(c.name)}" type="button">Posts</button>
      </div>
    </div>`
    )
    .join("");

  const postsHtml = visiblePosts.length
    ? visiblePosts
        .map((p) => {
          const isMine = Boolean(p.is_mine);
          const authorLabel = isMine ? `<span class="badge badge-you">You</span>` : `<span class="author-chip">${avatarCrest(p.author_display)}<strong>${esc(p.author_display)}</strong></span>`;
          const topRight = isMine
            ? `<div class="more-wrap">
                 <button class="more-btn" data-more-btn type="button" aria-label="Circle post options">&#8943;</button>
                 <div class="more-menu hidden">
                   <button type="button" data-edit-circle="${p.id}">Edit Post</button>
                   <button type="button" class="danger" data-del-circle="${p.id}">Delete Post</button>
                 </div>
               </div>`
            : `<button class="btn btn-ghost btn-sm" data-creport="${p.id}" type="button">Report</button>`;
          const reactArea = isMine
            ? `<div class="own-stats"><span>Helpful: <strong>${p.support_count}</strong></span></div>`
            : `<button class="btn btn-soft btn-sm btn-react ${p.my_supported ? "reacted" : ""}" data-creact="${p.id}" type="button">
                 Helpful ${p.my_supported ? "&#10003;" : ""} (${p.support_count})
               </button>`;
          return `
      <article class="post-card ${isMine ? "is-mine" : ""}">
        <div class="post-meta">
          <span><span class="badge badge-terra">${esc(p.circle_name)}</span> &nbsp;${authorLabel} &bull; ${esc(p.created_at)}</span>
          ${topRight}
        </div>
        <div class="post-title">${esc(p.title)}</div>
        <div class="post-body">${esc(p.body)}</div>
        ${reactArea}
        <div class="reply-list">
          ${(p.replies || []).map((r) => `
            <div class="reply-item">
              <div class="reply-content"><strong>${r.is_mine ? "You" : esc(r.author_display)}:</strong> ${esc(r.body)}</div>
              ${r.is_mine ? `
                <div class="more-wrap">
                  <button class="more-btn" data-more-btn type="button" aria-label="Comment options">&#8943;</button>
                  <div class="more-menu hidden">
                    <button type="button" data-edit-circ-reply="${p.id}:${r.id}">Edit Comment</button>
                    <button type="button" class="danger" data-del-circ-reply="${r.id}">Delete Comment</button>
                  </div>
                </div>` : ""}
            </div>`).join("")}
          <form class="reply-form" data-creply="${p.id}">
            <input type="text" placeholder="Reply in this circle..." required maxlength="400" />
            <button class="btn btn-outline btn-sm" type="submit">Reply</button>
          </form>
        </div>
      </article>`;
        })
        .join("")
    : `<div class="card"><p class="muted">No discussions in this circle yet. Start one below!</p></div>`;

  $("view-circles").innerHTML = `
    <div class="page-hero-scene tone-blue">
      <div class="scene-row">
        <div class="scene-copy">
          <span class="eyebrow eyebrow-blue">8 Distinct Communities &bull; Everyday Belonging</span>
          <h2 style="margin-bottom:4px;">Interest Circles</h2>
          <p class="muted" style="margin-bottom:0;">Join hobby and study circles at your own pace—share small tips, music, art, or coding questions without social pressure.</p>
        </div>
        <div class="scene-svg-stage" aria-hidden="true">${PAGE_SCENES.circles}</div>
      </div>
    </div>

    <div class="grid-4" style="margin-bottom:24px;">${circleCards}</div>
    <div class="split-main">
      <div>
        <div class="chip-row">
          <button class="chip ${state.circleFilter === "All" ? "active" : ""}" data-filter-circle="All" type="button">All Circles</button>
          ${circles.map((c) => `<button class="chip ${state.circleFilter === c.name ? "active" : ""}" data-filter-circle="${esc(c.name)}" type="button">${esc(c.name)}</button>`).join("")}
        </div>
        <div class="feed-list">${postsHtml}</div>
      </div>

      <div class="card-blue">
        <h3>Start a Circle Discussion</h3>
        <form id="circle-post-form" class="stack">
          <div class="field">
            <label for="circ-sel">Interest Circle</label>
            <select id="circ-sel">${circles.map((c) => `<option value="${esc(c.name)}">${esc(c.name)}</option>`).join("")}</select>
          </div>
          <div class="field">
            <label for="circ-title">Topic</label>
            <input id="circ-title" type="text" placeholder="e.g., Beginner Python study tips?" required maxlength="120" />
          </div>
          <div class="field">
            <label for="circ-body">Message</label>
            <textarea id="circ-body" placeholder="Share ideas or questions..." required maxlength="800"></textarea>
          </div>
          <button class="btn btn-primary" type="submit">Post in Circle</button>
        </form>
      </div>
    </div>
  `;

  wireThreeDotMenus($("view-circles"));

  $("view-circles").querySelectorAll("[data-join-circle]").forEach((b) => {
    b.onclick = async () => {
      const circleName = b.dataset.joinCircle;
      const circleObj = circles.find((c) => c.name === circleName);
      if (circleObj && circleObj.joined) {
        openReasonModal({
          eyebrow: "Interest Circle",
          title: `Leave "${circleName}"?`,
          desc: "Optional: tell us why you're stepping back so clubs can improve—or skip right away.",
          chips: ["Too busy right now", "Different interests", "Just exploring", "Schedule clash"],
          skipLabel: "Skip & Leave Circle",
          submitLabel: "Submit & Leave Circle",
          onConfirm: async (reason) => {
            await api("/api/circles/toggle", "POST", { circle_name: circleName, reason });
            showToast(`Left ${circleName}.`);
            await loadApp();
          },
        });
        return;
      }
      const res = await api("/api/circles/toggle", "POST", { circle_name: circleName });
      showToast(res.joined ? `Joined ${res.circle_name}.` : `Left ${res.circle_name}.`);
      await loadApp();
    };
  });

  $("view-circles").querySelectorAll("[data-edit-circle]").forEach((b) => {
    b.onclick = () => {
      const p = circle_posts.find((x) => x.id === Number(b.dataset.editCircle));
      if (p) openEditModal({ kind: "circle", id: p.id, title: p.title, body: p.body });
    };
  });

  $("view-circles").querySelectorAll("[data-del-circle]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/circles/delete", "POST", { post_id: Number(b.dataset.delCircle) });
      showToast("Circle post deleted.");
      await loadApp();
    };
  });

  $("view-circles").querySelectorAll("[data-edit-circ-reply]").forEach((b) => {
    b.onclick = () => {
      const [postId, repId] = b.dataset.editCircReply.split(":").map(Number);
      const post = circle_posts.find((x) => x.id === postId);
      const rep = post?.replies?.find((r) => r.id === repId);
      if (rep) openEditModal({ kind: "circle_reply", id: rep.id, body: rep.body });
    };
  });

  $("view-circles").querySelectorAll("[data-del-circ-reply]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/circles/reply/delete", "POST", { id: Number(b.dataset.delCircReply) });
      showToast("Comment deleted.");
      await loadApp();
    };
  });

  $("view-circles").querySelectorAll("[data-filter-circle]").forEach((b) => {
    b.onclick = () => {
      state.circleFilter = b.dataset.filterCircle;
      renderCircles();
    };
  });

  $("circle-post-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/api/circles/posts", "POST", {
        circle_name: $("circ-sel").value,
        title: $("circ-title").value,
        body: $("circ-body").value,
      });
      showToast("Discussion posted.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };

  $("view-circles").querySelectorAll("[data-creact]").forEach((b) => {
    b.onclick = async () => {
      try {
        await api("/api/circles/react", "POST", { post_id: Number(b.dataset.creact) });
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("view-circles").querySelectorAll("[data-creply]").forEach((f) => {
    f.onsubmit = async (e) => {
      e.preventDefault();
      const input = f.querySelector("input");
      try {
        await api("/api/circles/reply", "POST", { post_id: Number(f.dataset.creply), body: input.value });
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("view-circles").querySelectorAll("[data-creport]").forEach((b) => {
    b.onclick = async () => {
      const res = await api("/api/circles/report", "POST", { post_id: Number(b.dataset.creport) });
      showToast(res.message);
      await loadApp();
    };
  });
}

/* ---------------- BUDDIES & ACTIVITIES ---------------- */
function renderBuddies() {
  const { buddies, incoming_buddy_requests, challenges, study_room } = state.data;
  const studyPeers = study_room || [];
  const amSeated = studyPeers.some((s) => s.is_mine);
  const filtered =
    state.buddyFilter === "All"
      ? buddies
      : buddies.filter((b) => b.activity === state.buddyFilter);

  const buddyCards = filtered
    .map(
      (b) => `
    <div class="card card-hover" style="border-top: 3px solid var(--honey);">
      <div class="post-meta">
        <span class="badge badge-honey">${esc(b.activity)}</span>
        <span>${esc(b.availability)}</span>
      </div>
      <div style="font-weight:700; font-size:1rem; margin-bottom:4px;">${b.is_mine ? '<span class="badge badge-you">You</span> ' : ""}${esc(b.alias)} ${b.is_mine ? '<span class="badge">Your Listing</span>' : ""}</div>
      <p class="muted" style="font-size:0.88rem;">${esc(b.bio)}</p>
      ${
        b.is_mine
          ? `<span class="tiny-note">Manage incoming requests in the right panel.</span>`
          : b.my_request_status
          ? `<button class="btn btn-outline btn-sm" style="background:var(--cocoa-deep); color:var(--ivory); border-color:var(--cocoa-deep);" data-withdraw-buddy="${b.id}" data-bact="${esc(b.activity)}" type="button">Request: ${esc(b.my_request_status)} &bull; Withdraw &#9662;</button>`
          : `<button class="btn btn-honey btn-sm" data-req-buddy="${b.id}" type="button">Send In-App Buddy Request</button>`
      }
    </div>`
    )
    .join("");

  const reqsHtml = incoming_buddy_requests.length
    ? incoming_buddy_requests
        .map(
          (r) => `
      <div class="timeline-item" style="flex-direction:column; align-items:stretch;">
        <div>
          <strong>${esc(r.from_display)}</strong> <span class="badge">${esc(r.status)}</span>
          <div class="muted" style="font-size:0.82rem;">For: ${esc(r.activity)}</div>
          <div style="font-size:0.88rem; margin-top:4px;">${esc(r.note)}</div>
        </div>
        ${
          r.status === "Pending"
            ? `<div class="action-group" style="margin-top:6px;">
                <button class="btn btn-primary btn-sm" data-respond="${r.id}" data-dec="accept" type="button">Accept</button>
                <button class="btn btn-outline btn-sm" data-respond="${r.id}" data-dec="decline" type="button">Decline</button>
              </div>`
            : ""
        }
      </div>`
        )
        .join("")
    : `<p class="muted">No incoming requests yet.</p>`;

  const challengeCards = challenges
    .map(
      (ch) => `
    <div class="card-linen">
      <div class="post-meta">
        <span class="badge">No Streaks • Optional</span>
        <span>${esc(ch.when_text)}</span>
      </div>
      <h4 style="margin-bottom:6px;">${esc(ch.title)}</h4>
      <p class="muted" style="font-size:0.88rem;">${esc(ch.description)}</p>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span class="muted" style="font-size:0.82rem;">${ch.participants_count} students interested</span>
        <button class="btn ${ch.joined ? "btn-outline" : "btn-primary"} btn-sm" data-join-ch="${ch.id}" type="button">
          ${ch.joined ? "Joined ✓" : "Join Activity"}
        </button>
      </div>
    </div>`
    )
    .join("");

  const studyDesksHtml = studyPeers.length
    ? studyPeers
        .map(
          (sr) => `
        <div class="study-desk-item ${sr.is_mine ? "is-mine" : ""}">
          <div>
            <strong style="font-size:0.9rem;"><span class="desk-lamp-dot" aria-hidden="true"></span>${sr.is_mine ? '<span class="badge badge-you">You</span> ' : ""}${esc(sr.display_name)}</strong>
            <div class="muted" style="font-size:0.82rem;">Working on: ${esc(sr.focus_topic)}</div>
          </div>
          <span class="badge">${sr.duration_mins}m</span>
        </div>`
        )
        .join("")
    : `<p class="muted" style="margin:0;">Quiet desks open—sit down whenever you want low-pressure company.</p>`;

  $("view-buddies").innerHTML = `
    <div class="page-hero-scene tone-honey">
      <div class="scene-row">
        <div class="scene-copy">
          <span class="eyebrow eyebrow-honey">Friendly Campus Company &bull; Zero Camera / Zero Mic</span>
          <h2 style="margin-bottom:4px;">Find a Buddy &amp; Quiet Study Room</h2>
          <p class="muted" style="margin-bottom:0;">Find a quiet study partner or sit in the silent study room. Personal phone numbers are never publicly shown.</p>
        </div>
        <div class="scene-svg-stage" aria-hidden="true">${PAGE_SCENES.buddies}</div>
      </div>
    </div>

    <div class="study-room-card">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap;">
        <div>
          <span class="eyebrow">Live Quiet Co-Working • Zero Camera / Zero Mic</span>
          <h3 style="margin-bottom:4px;">Campus Quiet Study Room (${studyPeers.length} ${studyPeers.length === 1 ? "peer" : "peers"} present)</h3>
          <p class="muted" style="margin-bottom:0; font-size:0.9rem;">Study alongside fellow students on your campus at your own pace—no rankings or productivity scores.</p>
        </div>
        ${amSeated ? `<button id="study-leave-btn" class="btn btn-outline btn-sm" type="button">Leave Study Desk</button>` : ""}
      </div>

      <div class="study-timer-row">
        <div>
          <span class="tiny-note" style="margin:0; display:block;">Optional Focus Timer</span>
          <div id="study-timer-clock" class="study-timer-clock">${formatClock(state.studySeconds)}</div>
        </div>
        <div class="action-group">
          <button id="study-timer-toggle" class="btn btn-soft btn-sm" type="button">${state.studyRunning ? "Pause Timer" : "Start Focus Timer"}</button>
          <button id="study-timer-reset" class="btn btn-outline btn-sm" type="button">Reset 25:00</button>
        </div>
      </div>

      ${
        amSeated
          ? ""
          : `<form id="study-join-form" class="action-group" style="align-items:center;">
               <input id="study-topic-input" type="text" placeholder="What are you quietly working on? (e.g., DSA arrays, notes)" maxlength="100" style="flex:1; min-width:200px;" />
               <select id="study-duration-sel" style="width:auto;">
                 <option value="25">25 min</option>
                 <option value="45">45 min</option>
                 <option value="15">15 min</option>
               </select>
               <button class="btn btn-primary btn-sm" type="submit">Sit at a Quiet Desk</button>
             </form>`
      }

      <div class="study-desk-list">${studyDesksHtml}</div>
    </div>

    <div class="split-main">
      <div>
        <div class="chip-row">
          <button class="chip ${state.buddyFilter === "All" ? "active" : ""}" data-bfilter="All" type="button">All</button>
          ${BUDDY_ACTIVITIES.map((a) => `<button class="chip ${state.buddyFilter === a ? "active" : ""}" data-bfilter="${esc(a)}" type="button">${esc(a)}</button>`).join("")}
        </div>
        <div class="grid-2">${buddyCards}</div>

        <h3 style="margin:26px 0 12px;">Campus Activities &amp; Positive Projects</h3>
        <div class="grid-3">${challengeCards}</div>
      </div>

      <div class="stack">
        <div class="card">
          <h4>Incoming Buddy Requests</h4>
          <div class="stack">${reqsHtml}</div>
        </div>

        <div class="card">
          <h4>Post a Buddy Availability</h4>
          <form id="buddy-create-form" class="stack">
            <div class="field">
              <label for="bd-act">Activity</label>
              <select id="bd-act">${BUDDY_ACTIVITIES.map((a) => `<option value="${esc(a)}">${esc(a)}</option>`).join("")}</select>
            </div>
            <div class="field">
              <label for="bd-avail">When</label>
              <input id="bd-avail" type="text" placeholder="e.g., Thu 5:30 PM" required maxlength="60" />
            </div>
            <div class="field">
              <label for="bd-bio">Short Note (no phone numbers)</label>
              <textarea id="bd-bio" placeholder="e.g., Quiet Python study in library..." required maxlength="240"></textarea>
            </div>
            <button class="btn btn-primary" type="submit">Post Availability</button>
          </form>
        </div>

        <div class="card-linen">
          <h4>Propose a Campus Activity</h4>
          <form id="ch-create-form" class="stack">
            <input id="ch-title" type="text" placeholder="Activity title" required maxlength="100" />
            <input id="ch-when" type="text" placeholder="Day & time (e.g., Sun 5 PM)" maxlength="60" />
            <textarea id="ch-desc" placeholder="Low-pressure description..." required maxlength="240"></textarea>
            <button class="btn btn-soft" type="submit">Add Activity</button>
          </form>
        </div>
      </div>
    </div>
  `;

  const updateClockEl = () => {
    const el = $("study-timer-clock");
    if (el) el.textContent = formatClock(state.studySeconds);
  };
  const toggleBtn = $("study-timer-toggle");
  if (toggleBtn) {
    toggleBtn.onclick = () => {
      if (state.studyRunning) {
        state.studyRunning = false;
        clearInterval(state.studyTimer);
        state.studyTimer = null;
        toggleBtn.textContent = "Start Focus Timer";
      } else {
        state.studyRunning = true;
        toggleBtn.textContent = "Pause Timer";
        if (state.studyTimer) clearInterval(state.studyTimer);
        state.studyTimer = setInterval(() => {
          if (state.studySeconds > 0) {
            state.studySeconds -= 1;
            updateClockEl();
          } else {
            state.studyRunning = false;
            clearInterval(state.studyTimer);
            state.studyTimer = null;
            playSoftChime();
            showToast("Quiet focus session complete—take a gentle stretch break.");
            renderBuddies();
          }
        }, 1000);
      }
    };
  }
  const resetBtn = $("study-timer-reset");
  if (resetBtn) {
    resetBtn.onclick = () => {
      state.studyRunning = false;
      if (state.studyTimer) {
        clearInterval(state.studyTimer);
        state.studyTimer = null;
      }
      state.studySeconds = 25 * 60;
      updateClockEl();
      if ($("study-timer-toggle")) $("study-timer-toggle").textContent = "Start Focus Timer";
    };
  }
  const joinForm = $("study-join-form");
  if (joinForm) {
    joinForm.onsubmit = async (e) => {
      e.preventDefault();
      try {
        const mins = Number($("study-duration-sel").value || 25);
        await api("/api/study-room/join", "POST", {
          focus_topic: $("study-topic-input").value || "Quiet study / reading",
          duration_mins: mins,
        });
        state.studySeconds = mins * 60;
        showToast("You joined the Campus Quiet Study Room.");
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  }
  const leaveStudyBtn = $("study-leave-btn");
  if (leaveStudyBtn) {
    leaveStudyBtn.onclick = async () => {
      await api("/api/study-room/leave", "POST", {});
      showToast("You stepped away from your quiet desk.");
      await loadApp();
    };
  }

  $("view-buddies").querySelectorAll("[data-bfilter]").forEach((b) => {
    b.onclick = () => {
      state.buddyFilter = b.dataset.bfilter;
      renderBuddies();
    };
  });

  $("view-buddies").querySelectorAll("[data-req-buddy]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/buddies/request", "POST", { buddy_id: Number(b.dataset.reqBuddy) });
      showToast("In-app buddy request sent.");
      await loadApp();
    };
  });

  $("view-buddies").querySelectorAll("[data-withdraw-buddy]").forEach((b) => {
    b.onclick = () => {
      const buddyId = Number(b.dataset.withdrawBuddy);
      const act = b.dataset.bact;
      openReasonModal({
        eyebrow: "Manage Buddy Request",
        title: `Withdraw your "${act}" request?`,
        desc: "Optional: let us know why you can't join anymore—or skip to remove your request right away.",
        chips: ["Schedule changed", "Found another time", "Too busy with classes", "Not comfortable right now"],
        skipLabel: "Skip & Withdraw",
        submitLabel: "Submit Reason & Withdraw",
        onConfirm: async (reason) => {
          await api("/api/buddies/withdraw", "POST", { buddy_id: buddyId, reason });
          showToast("Buddy request withdrawn.");
          await loadApp();
        },
      });
    };
  });

  $("view-buddies").querySelectorAll("[data-respond]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/buddies/respond", "POST", {
        request_id: Number(b.dataset.respond),
        decision: b.dataset.dec,
      });
      showToast(`Request ${b.dataset.dec === "accept" ? "accepted" : "declined"}.`);
      await loadApp();
    };
  });

  $("view-buddies").querySelectorAll("[data-join-ch]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/challenges/toggle", "POST", { id: Number(b.dataset.joinCh) });
      await loadApp();
    };
  });

  $("buddy-create-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/api/buddies/create", "POST", {
        activity: $("bd-act").value,
        availability: $("bd-avail").value,
        bio: $("bd-bio").value,
      });
      showToast("Buddy availability posted.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };

  $("ch-create-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await api("/api/challenges/create", "POST", {
        title: $("ch-title").value,
        when_text: $("ch-when").value,
        description: $("ch-desc").value,
      });
      showToast("Campus activity added.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };
}

/* ---------------- COUNSELLORS & URGENT SUPPORT ---------------- */
function renderSupport() {
  const { helplines, counsellors, bookings } = state.data;

  const helplineCards = helplines
    .map(
      (h) => `
    <div class="${h.verified ? "card-sage" : "card-blue"} card-hover">
      <div class="post-meta">
        <span class="badge ${h.verified ? "badge-dark" : "badge-blue"}">${esc(h.kind)}</span>
        <span class="badge">${h.verified ? "Verified Public Resource" : "Placeholder — Needs Institution Details"}</span>
      </div>
      <h4 style="margin-bottom:4px;">${esc(h.name)}</h4>
      <div style="font-size:1.05rem; font-weight:700; color:var(--cocoa-deep); margin-bottom:4px;">${esc(h.contact)}</div>
      <p class="muted" style="font-size:0.86rem; margin-bottom:0;">${esc(h.note)}</p>
    </div>`
    )
    .join("");

  const counsellorCards = counsellors
    .map(
      (c) => `
    <div class="card card-hover">
      <span class="badge badge-honey">Demo Placeholder — Not Real Staff</span>
      <h4 style="margin-top:8px;">${esc(c.name)}</h4>
      <p class="muted" style="font-size:0.86rem; margin-bottom:6px;">${esc(c.role)}</p>
      <p class="muted" style="font-size:0.86rem;"><strong>Focus:</strong> ${esc(c.focus)}</p>
      <form class="stack" data-book-counsellor="${esc(c.name)}">
        <select required>${c.slots.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("")}</select>
        <input type="text" placeholder="Optional note (demo only)" maxlength="240" />
        <button class="btn btn-soft btn-sm" type="submit">Save Demo Appointment Request</button>
      </form>
    </div>`
    )
    .join("");

  $("view-support").innerHTML = `
    <div class="page-hero-scene tone-blue">
      <div class="scene-row">
        <div class="scene-copy">
          <span class="eyebrow eyebrow-sage">Urgent Support vs. General Community</span>
          <h2 style="margin-bottom:4px;">Professional Care &amp; Verified Helplines</h2>
          <p class="muted" style="margin-bottom:0;">
            MindSpace is <strong>not a substitute for professional mental-health care</strong>. If you feel unsafe or in crisis, contact a verified 24x7 human helpline below.
          </p>
        </div>
        <div class="scene-svg-stage" aria-hidden="true">${PAGE_SCENES.support}</div>
      </div>
    </div>

    <h3 style="margin-bottom:12px;">Urgent Support &amp; Verified Helplines (India)</h3>
    <div class="grid-3" style="margin-bottom:26px;">${helplineCards}</div>

    <h3 style="margin-bottom:6px;">Campus Counselling Request (Demo Mode Placeholders)</h3>
    <p class="muted" style="margin-bottom:14px;">These slots are clearly marked placeholders for institutional integration—no external emails or real appointments are triggered in demo mode.</p>
    <div class="grid-2" style="margin-bottom:22px;">${counsellorCards}</div>

    <div class="card">
      <h4>Your Saved Demo Requests</h4>
      ${
        bookings.length
          ? `<div class="stack">${bookings
              .map(
                (b) =>
                  `<div class="timeline-item"><div><strong>${esc(b.counsellor_name)}</strong><div class="muted" style="font-size:0.84rem;">${esc(b.preferred_slot)} &bull; ${esc(b.status)}</div></div></div>`
              )
              .join("")}</div>`
          : `<p class="muted" style="margin-bottom:0;">No demo requests saved.</p>`
      }
    </div>
  `;

  $("view-support").querySelectorAll("[data-book-counsellor]").forEach((f) => {
    f.onsubmit = async (e) => {
      e.preventDefault();
      const slot = f.querySelector("select").value;
      const note = f.querySelector("input").value;
      await api("/api/counsellors/book", "POST", {
        counsellor_name: f.dataset.bookCounsellor,
        preferred_slot: slot,
        note,
      });
      showToast("Demo request saved locally (no external email sent).");
      await loadApp();
    };
  });
}

/* ---------------- CAMPUS WELLNESS INSIGHTS (K-ANONYMIZED) ---------------- */
function renderInsights() {
  const { user, campus_insights } = state.data;
  const ins = campus_insights || {};
  const moodThemes = ins.mood_themes || [];
  const anonTopics = ins.anon_topics || [];
  const popularCircles = ins.popular_circles || [];
  const maxMood = Math.max(1, ...moodThemes.map((m) => m.count));
  const maxTopic = Math.max(1, ...anonTopics.map((t) => t.count));

  const moodBars = moodThemes.length
    ? moodThemes
        .map(
          (m) => `
        <div class="insight-bar-row">
          <div class="insight-bar-head"><span style="text-transform:capitalize;">${esc(m.mood)}</span><span>${m.count} check-ins</span></div>
          <div class="insight-bar-track"><div class="insight-bar-fill" style="width:${Math.round((m.count / maxMood) * 100)}%"></div></div>
        </div>`
        )
        .join("")
    : `<p class="muted">Individual mood buckets remain hidden until at least ${ins.k_threshold || 3} students log a theme (k-anonymity protection).</p>`;

  const topicBars = anonTopics.length
    ? anonTopics
        .map(
          (t) => `
        <div class="insight-bar-row">
          <div class="insight-bar-head"><span>${esc(t.topic)}</span><span>${t.count} posts</span></div>
          <div class="insight-bar-track"><div class="insight-bar-fill" style="width:${Math.round((t.count / maxTopic) * 100)}%"></div></div>
        </div>`
        )
        .join("")
    : `<p class="muted">No anonymous topic trends recorded yet for this campus.</p>`;

  $("view-insights").innerHTML = `
    <div class="page-hero-scene tone-blue">
      <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:12px; flex-wrap:wrap;">
        <div>
          <span class="eyebrow eyebrow-blue">Institutional Privacy Lock &bull; K-Anonymity &ge; ${ins.k_threshold || 3}</span>
          <h2>${esc(user.campus_name || "Your Campus")} — Collective Pulse</h2>
          <p class="muted" style="margin-bottom:0;">
            Aggregate campus wellness signals with individual student check-ins and reflections kept strictly hidden.
          </p>
        </div>
        <span class="badge badge-dark">${esc(user.role_label || "Student")}</span>
      </div>
    </div>

    <div class="grid-3" style="margin-bottom:20px;">
      <div class="card-blue card-hover">
        <span class="tiny-note" style="margin-top:0;">Supportive Peer Signals</span>
        <div style="font-family:Georgia,serif; font-size:1.9rem; font-weight:700; margin:4px 0;">${ins.supportive_interactions || 0}</div>
        <p class="muted" style="font-size:0.86rem; margin:0;">Encouraging reactions &amp; buddy connections on campus.</p>
      </div>
      <div class="card-lavender card-hover">
        <span class="tiny-note" style="margin-top:0;">Support Pathways Used</span>
        <div style="font-family:Georgia,serif; font-size:1.9rem; font-weight:700; margin:4px 0;">${ins.support_pathways_accessed || 0}</div>
        <p class="muted" style="font-size:0.86rem; margin:0;">Aggregate demo counsellor / support requests.</p>
      </div>
      <div class="card-honey card-hover">
        <span class="badge badge-honey">Suggested Campus Action</span>
        <p style="font-size:0.92rem; font-weight:600; margin:10px 0 0;">${esc(ins.suggested_action || "Encourage low-pressure peer study breaks.")}</p>
      </div>
    </div>

    <div class="grid-2">
      <div class="card">
        <h3>Collective Mood Themes</h3>
        <p class="tiny-note" style="margin-top:0;">Only shown when &ge; ${ins.k_threshold || 3} check-ins share a theme so no individual student can be singled out.</p>
        <div class="insight-bar-list">${moodBars}</div>
        ${ins.suppressed_small_groups ? `<p class="tiny-note" style="color:var(--terra-dark);">Note: Some mood categories (&lt; ${ins.k_threshold || 3} check-ins) are hidden for student privacy.</p>` : ""}
      </div>

      <div class="card">
        <h3>Anonymous Conversation Demand</h3>
        <p class="tiny-note" style="margin-top:0;">Helps wellness teams understand what topics students hesitate to voice publicly.</p>
        <div class="insight-bar-list">${topicBars}</div>
        <h4 style="margin-top:18px;">Active Interest Circles</h4>
        <div class="chip-select" style="margin-top:8px;">
          ${popularCircles.map((c) => `<span class="badge">${esc(c.name)} (${c.members})</span>`).join("") || `<span class="muted">No circles joined yet.</span>`}
        </div>
      </div>
    </div>
  `;
}

/* ---------------- PRIVACY & SETTINGS ---------------- */
function renderSettings() {
  const { user, blocked_authors, circles, campuses } = state.data;
  const userInterests = new Set(
    (user.interests || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
  );

  $("view-settings").innerHTML = `
    <div class="split-main">
      <div class="card">
        <h3>Profile &amp; Privacy Preferences</h3>
        <form id="settings-form" class="stack">
          <div class="timeline-item" style="flex-wrap:wrap; gap:6px;">
            <div>
              <strong style="font-size:0.84rem;">Unique Username:</strong> <span class="muted">@${esc(user.username)}</span>
              ${user.email ? ` &bull; <strong style="font-size:0.84rem;">Private Email:</strong> <span class="muted">${esc(user.email)}</span>` : ""}
            </div>
            <span class="badge">Never shown publicly or anonymously</span>
          </div>
          <div class="field">
            <label for="set-display">Display Name / Nickname</label>
            <input id="set-display" type="text" value="${esc(user.display_name)}" required maxlength="32" />
          </div>
          <div class="field">
            <label for="set-campus">Active Campus Space <span class="badge" style="margin-left:6px;">${esc(user.role_label || "Student")}</span></label>
            <select id="set-campus">
              ${(campuses || [])
                .map(
                  (c) =>
                    `<option value="${c.id}" ${Number(c.id) === Number(user.campus_id) ? "selected" : ""}>${esc(c.name)}${c.city ? ` (${esc(c.city)})` : ""}</option>`
                )
                .join("")}
            </select>
          </div>
          <div class="field">
            <label>Interests</label>
            <div id="set-interests" class="chip-select">
              ${circles
                .map(
                  (c) =>
                    `<button type="button" class="chip-toggle ${userInterests.has(c.name) ? "selected" : ""}" data-int="${esc(c.name)}">${esc(c.name)}</button>`
                )
                .join("")}
            </div>
          </div>
          <div class="toggle-list">
            <label class="toggle-row"><input id="set-nick" type="checkbox" ${user.use_nickname ? "checked" : ""} /><span>Use nickname publicly in Campus Community</span></label>
            <label class="toggle-row"><input id="set-priv" type="checkbox" ${user.private_reflections ? "checked" : ""} /><span>Keep reflections &amp; mood check-ins private by default</span></label>
            <label class="toggle-row"><input id="set-popup" type="checkbox" ${user.mood_popup_enabled ? "checked" : ""} /><span>Show optional mood check-in pop-up when opening MindSpace</span></label>
            <label class="toggle-row"><input id="set-notif" type="checkbox" ${user.gentle_notifications ? "checked" : ""} /><span>Gentle activity reminders (never streak guilt)</span></label>
            <label class="toggle-row"><input id="set-lowbw" type="checkbox" ${user.low_bandwidth ? "checked" : ""} /><span>Turn off animations &amp; sound (better for slower Wi-Fi)</span></label>
          </div>
          <button class="btn btn-primary" type="submit">Save Preferences</button>
        </form>
      </div>

      <div class="stack">
        <div class="card-sage">
          <h4>What Data Is Collected &amp; Why</h4>
          <p class="muted" style="font-size:0.86rem;">
            <strong>Account &amp; Preferences:</strong> Stored for sign-in &amp; homepage personalization.<br/>
            <strong>Mood &amp; Reflections:</strong> Private to your user ID; never displayed publicly.<br/>
            <strong>Anonymous Space:</strong> Stored in separate tables without user IDs (safety moderation applies).
          </p>
        </div>

        <div class="card-blue">
          <h4>Blocked Display Names</h4>
          ${
            blocked_authors.length
              ? blocked_authors
                  .map(
                    (ba) =>
                      `<div class="timeline-item" style="margin-bottom:8px;"><span>${esc(ba)}</span><button class="btn btn-outline btn-sm" data-unblock="${esc(ba)}" type="button">Unblock</button></div>`
                  )
                  .join("")
              : `<p class="muted">You have not blocked any users.</p>`
          }
        </div>

        <div class="card-rose">
          <h4>Your Data Controls</h4>
          <div class="stack">
            <button id="export-data-btn" class="btn btn-outline" type="button">Download My Personal Data (JSON)</button>
            <button id="clear-history-btn" class="btn btn-terra-outline" type="button">Delete My Reflections &amp; Mood History</button>
            <button id="delete-account-btn" class="btn btn-danger" type="button">Delete Account &amp; Sign Out</button>
          </div>
        </div>
      </div>
    </div>
  `;

  $("set-interests").querySelectorAll(".chip-toggle").forEach((b) => {
    b.onclick = () => b.classList.toggle("selected");
  });

  $("settings-form").onsubmit = async (e) => {
    e.preventDefault();
    const ints = [...$("set-interests").querySelectorAll(".chip-toggle.selected")].map((b) => b.dataset.int).join(",");
    await api("/api/settings", "POST", {
      display_name: $("set-display").value,
      campus_id: Number($("set-campus").value || user.campus_id || 1),
      interests: ints,
      use_nickname: $("set-nick").checked,
      private_reflections: $("set-priv").checked,
      mood_popup_enabled: $("set-popup").checked,
      gentle_notifications: $("set-notif").checked,
      low_bandwidth: $("set-lowbw").checked,
    });
    showToast("Privacy and profile settings saved.");
    await loadApp();
  };

  $("view-settings").querySelectorAll("[data-unblock]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/unblock-author", "POST", { author_display: b.dataset.unblock });
      showToast(`Unblocked ${b.dataset.unblock}.`);
      await loadApp();
    };
  });

  $("export-data-btn").onclick = () => {
    window.location.href = "/api/privacy/export";
  };

  $("clear-history-btn").onclick = async () => {
    const res = await api("/api/privacy/clear", "POST", {});
    showToast(res.message);
    await loadApp();
  };

  $("delete-account-btn").onclick = async () => {
    const uid = state.data?.user?.id;
    const res = await api("/api/account/delete", "POST", {
      anon_post_claims: getAnonClaims(),
      anon_reply_claims: getAnonReplyClaims(),
    });
    if (uid) {
      localStorage.removeItem(`mindspace_anon_claims_${uid}`);
      localStorage.removeItem(`mindspace_anon_reply_claims_${uid}`);
    }
    sessionStorage.removeItem("mindspace_mood_seen");
    state.activeView = "home";
    state.viewHistory = [];
    showToast(res.message);
    await loadApp();
  };
}

/* ---------------- MODALS ---------------- */
function openOnboardingModal() {
  const { user, circles } = state.data;
  $("onb-display").value = user.display_name || "QuietCedar_01";
  const current = new Set((user.interests || "").split(",").map((s) => s.trim()));
  $("onb-interests").innerHTML = circles
    .map(
      (c) =>
        `<button type="button" class="chip-toggle ${current.has(c.name) ? "selected" : ""}" data-int="${esc(c.name)}">${esc(c.name)}</button>`
    )
    .join("");
  $("onb-interests").querySelectorAll(".chip-toggle").forEach((b) => {
    b.onclick = () => b.classList.toggle("selected");
  });
  $("onboarding-modal").classList.remove("hidden");
}

function openMoodModal() {
  state.selectedMood = null;
  $("mood-note").value = "";
  $("mood-save-btn").disabled = true;
  $("mood-options").querySelectorAll(".mood-btn").forEach((b) => b.classList.remove("selected"));
  $("mood-modal").classList.remove("hidden");
  if (!history.state?.modal) {
    history.pushState({ view: state.activeView, modal: "mood" }, "", `#${state.activeView}`);
  }
}

/* ---------------- GLOBAL EVENTS ---------------- */
function bindEvents() {
  $("tab-signin").onclick = () => {
    state.authMode = "signin";
    $("tab-signin").classList.add("active");
    $("tab-register").classList.remove("active");
    $("register-extra-wrap").classList.add("hidden");
    $("auth-user-label").textContent = "Email or Username";
    $("auth-username").placeholder = "e.g., abhijeet or you@college.edu";
    $("auth-email").required = false;
    $("auth-new-campus-name").required = false;
    $("forgot-link-row").classList.remove("hidden");
    $("auth-submit-btn").textContent = "Sign In to MindSpace";
    $("auth-error").classList.add("hidden");
  };

  $("tab-register").onclick = () => {
    state.authMode = "register";
    $("tab-register").classList.add("active");
    $("tab-signin").classList.remove("active");
    $("register-extra-wrap").classList.remove("hidden");
    $("auth-user-label").textContent = "Unique Username";
    $("auth-username").placeholder = "e.g., quiet_cedar (letters, numbers, _)";
    $("auth-email").required = true;
    $("auth-new-campus-name").required = $("auth-campus").value === "__new__";
    $("forgot-link-row").classList.add("hidden");
    $("auth-submit-btn").textContent = "Create MindSpace Account";
    $("auth-error").classList.add("hidden");
  };

  $("auth-campus").onchange = () => {
    const isNew = $("auth-campus").value === "__new__";
    $("new-campus-fields").classList.toggle("hidden", !isNew);
    $("auth-new-campus-name").required = state.authMode === "register" && isNew;
  };

  const eyeSvgOpen = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>`;
  const eyeSvgClosed = `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"/><line x1="1" y1="1" x2="23" y2="23"/></svg>`;
  const bindPasswordEye = (btnId, inputId) => {
    const btn = $(btnId);
    const inp = $(inputId);
    if (!btn || !inp) return;
    btn.innerHTML = eyeSvgOpen;
    btn.onclick = () => {
      const show = inp.type === "password";
      inp.type = show ? "text" : "password";
      btn.innerHTML = show ? eyeSvgClosed : eyeSvgOpen;
      btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    };
  };
  bindPasswordEye("toggle-password-btn", "auth-password");
  bindPasswordEye("toggle-forgot-pwd1", "forgot-new-pwd");
  bindPasswordEye("toggle-forgot-pwd2", "forgot-confirm-pwd");

  let forgotState = { identifier: "", resetToken: "" };
  const resetForgotUI = () => {
    $("forgot-req-form").classList.remove("hidden");
    $("forgot-verify-form").classList.add("hidden");
    $("forgot-reset-form").classList.add("hidden");
    $("forgot-demo-otp-box").classList.add("hidden");
    $("forgot-error").classList.add("hidden");
    $("forgot-sub").textContent = "Enter your email or username and we will send a 6-digit verification code.";
    $("forgot-otp").value = "";
    $("forgot-new-pwd").value = "";
    $("forgot-confirm-pwd").value = "";
  };
  $("forgot-password-btn").onclick = () => {
    resetForgotUI();
    $("forgot-identifier").value = $("auth-username").value.trim();
    $("auth-main-panel").classList.add("hidden");
    $("forgot-panel").classList.remove("hidden");
    $("forgot-identifier").focus();
  };
  $("forgot-back-btn").onclick = () => {
    $("forgot-panel").classList.add("hidden");
    $("auth-main-panel").classList.remove("hidden");
    resetForgotUI();
  };

  const requestForgotOtp = async (identifier) => {
    $("forgot-error").classList.add("hidden");
    try {
      const res = await api("/api/auth/forgot/request", "POST", { identifier });
      forgotState.identifier = identifier;
      $("forgot-req-form").classList.add("hidden");
      $("forgot-verify-form").classList.remove("hidden");
      $("forgot-sub").textContent = `Enter the 6-digit code sent to ${res.masked_email}.`;
      if (res.demo_otp) {
        $("forgot-demo-otp-box").innerHTML = `<strong>Local Inbox Preview:</strong> Your 6-digit code is <b style="letter-spacing:2px;">${esc(res.demo_otp)}</b> <span class="muted">(valid 10 min)</span>`;
        $("forgot-demo-otp-box").classList.remove("hidden");
      } else {
        $("forgot-demo-otp-box").classList.add("hidden");
      }
      $("forgot-otp").focus();
    } catch (err) {
      $("forgot-error").textContent = err.message;
      $("forgot-error").classList.remove("hidden");
    }
  };
  $("forgot-req-form").onsubmit = async (e) => {
    e.preventDefault();
    await requestForgotOtp($("forgot-identifier").value.trim());
  };
  $("forgot-resend-btn").onclick = async () => {
    if (forgotState.identifier) {
      await requestForgotOtp(forgotState.identifier);
      showToast("Fresh 6-digit code sent.");
    }
  };
  $("forgot-verify-form").onsubmit = async (e) => {
    e.preventDefault();
    $("forgot-error").classList.add("hidden");
    try {
      const res = await api("/api/auth/forgot/verify", "POST", {
        identifier: forgotState.identifier,
        otp: $("forgot-otp").value.trim(),
      });
      forgotState.resetToken = res.reset_token;
      $("forgot-verify-form").classList.add("hidden");
      $("forgot-reset-form").classList.remove("hidden");
      $("forgot-sub").textContent = "Code verified. Choose a new password for your MindSpace account.";
      $("forgot-new-pwd").focus();
    } catch (err) {
      $("forgot-error").textContent = err.message;
      $("forgot-error").classList.remove("hidden");
    }
  };
  $("forgot-reset-form").onsubmit = async (e) => {
    e.preventDefault();
    if (state.authBusy) return;
    $("forgot-error").classList.add("hidden");
    const resetBtn = $("forgot-reset-form").querySelector('button[type="submit"]');
    state.authBusy = true;
    setButtonLoading(resetBtn, true, "Updating password...");
    try {
      const res = await api("/api/auth/forgot/reset", "POST", {
        identifier: forgotState.identifier,
        reset_token: forgotState.resetToken,
        new_password: $("forgot-new-pwd").value,
        confirm_password: $("forgot-confirm-pwd").value,
      });
      if (!res?.ok) throw new Error("Could not complete password reset.");
      $("forgot-panel").classList.add("hidden");
      $("auth-main-panel").classList.remove("hidden");
      resetForgotUI();
      showToast("Password updated! You are now signed in.");
      await loadApp({ resetView: true });
    } catch (err) {
      $("forgot-error").textContent = err.message;
      $("forgot-error").classList.remove("hidden");
    } finally {
      state.authBusy = false;
      setButtonLoading(resetBtn, false);
    }
  };

  $("auth-form").onsubmit = async (e) => {
    e.preventDefault();
    if (state.authBusy) return;
    $("auth-error").classList.add("hidden");
    const submitBtn = $("auth-submit-btn");
    const ident = $("auth-username").value.trim();
    const pwd = $("auth-password").value;
    if (ident.length < 3) {
      $("auth-error").textContent = "Please enter at least 3 characters for your username or email.";
      $("auth-error").classList.remove("hidden");
      return;
    }
    if (pwd.length < 4) {
      $("auth-error").textContent = "Password must be at least 4 characters.";
      $("auth-error").classList.remove("hidden");
      return;
    }
    if (state.authMode === "register" && !$("auth-email").value.trim().includes("@")) {
      $("auth-error").textContent = "Please enter a valid college or personal email address.";
      $("auth-error").classList.remove("hidden");
      return;
    }
    state.authBusy = true;
    setButtonLoading(
      submitBtn,
      true,
      state.authMode === "register" ? "Creating account..." : "Signing in..."
    );
    try {
      const endpoint = state.authMode === "register" ? "/api/auth/register" : "/api/auth/login";
      const campusVal = $("auth-campus")?.value;
      const payload =
        state.authMode === "register"
          ? {
              email: $("auth-email").value.trim(),
              username: ident,
              password: pwd,
              display_name: $("auth-display").value,
              role: $("auth-role")?.value || "student",
              ...(campusVal === "__new__"
                ? {
                    new_campus_name: $("auth-new-campus-name").value.trim(),
                    new_campus_city: $("auth-new-campus-city").value.trim(),
                  }
                : { campus_id: Number(campusVal || 1) }),
            }
          : {
              identifier: ident,
              password: pwd,
            };
      const authRes = await api(endpoint, "POST", payload);
      if (!authRes?.authenticated) {
        throw new Error("Could not establish your MindSpace session. Please try again.");
      }
      state.leftAnonIds.clear();
      state.readNotifIds.clear();
      showToast(state.authMode === "register" ? "Account created! Welcome to MindSpace." : "Signed in successfully.");
      const data = await loadApp({ openMoodAfter: true, resetView: true });
      if (data?.authenticated && data?.user) {
        switchView("home", { pushHistory: false });
      }
    } catch (err) {
      if (err.code === "account_not_found") {
        const typed = $("auth-username").value.trim();
        $("auth-error").innerHTML = `No account found with that email or username. <button id="go-create-from-err" type="button" style="background:none;border:none;color:var(--terra-dark);font-weight:700;text-decoration:underline;cursor:pointer;padding:0 2px;">Create an account</button>`;
        $("go-create-from-err").onclick = () => {
          $("tab-register").click();
          if (typed.includes("@")) {
            $("auth-email").value = typed;
            $("auth-username").value = "";
            $("auth-username").focus();
          } else {
            $("auth-username").value = typed;
            $("auth-email").focus();
          }
        };
      } else {
        $("auth-error").textContent = err.message;
      }
      $("auth-error").classList.remove("hidden");
    } finally {
      state.authBusy = false;
      setButtonLoading(submitBtn, false);
    }
  };

  const runDemoLogin = async (triggerBtn = null) => {
    if (state.authBusy) return;
    state.authBusy = true;
    const activeBtn = triggerBtn || $("demo-login-btn");
    const allDemoBtns = [$("demo-login-btn"), $("hero-demo-btn"), $("landing-bottom-demo")].filter(Boolean);
    setButtonLoading(activeBtn, true, "Entering Demo...");
    allDemoBtns.forEach((b) => {
      if (b !== activeBtn) b.disabled = true;
    });
    try {
      sessionStorage.removeItem("mindspace_mood_seen");
      state.leftAnonIds.clear();
      state.readNotifIds.clear();
      state.anonSearch = "";
      const res = await api("/api/auth/demo", "POST", { role: "student" });
      if (!res?.authenticated || !res?.user_id) {
        throw new Error("Demo authentication could not be verified. Please try again.");
      }
      const data = await loadApp({ openMoodAfter: true, resetView: true });
      if (!data?.authenticated || !data?.user) {
        throw new Error("Could not load your demo workspace. Please retry.");
      }
      switchView("home", { pushHistory: false });
      showToast("Demo account ready—valid for 24 hours, then auto-deleted.");
    } catch (err) {
      if ($("auth-error") && !$("auth-portal")?.classList.contains("hidden")) {
        $("auth-error").textContent = err.message;
        $("auth-error").classList.remove("hidden");
      }
      showToast(err.message);
    } finally {
      state.authBusy = false;
      setButtonLoading(activeBtn, false);
      allDemoBtns.forEach((b) => {
        b.disabled = false;
      });
    }
  };

  const runPreviewLogin = async (triggerBtn = null, targetView = "home") => {
    if (state.authBusy) return;
    state.authBusy = true;
    const activeBtn = triggerBtn && triggerBtn.tagName === "BUTTON" ? triggerBtn : $("preview-mindspace-btn");
    setButtonLoading(activeBtn, true, "Opening Preview...");
    try {
      state.leftAnonIds.clear();
      state.readNotifIds.clear();
      const res = await api("/api/auth/preview", "POST", {});
      if (!res?.authenticated) {
        throw new Error("Preview session could not be confirmed.");
      }
      const data = await loadApp({ resetView: true, targetView });
      if (!data?.authenticated || !data?.user) {
        throw new Error("Could not verify preview workspace.");
      }
      showToast(
        targetView !== "home" && VIEW_TITLES[targetView]
          ? `Previewing ${VIEW_TITLES[targetView]} (read-only).`
          : "MindSpace preview ready."
      );
    } catch (err) {
      showToast(err.message);
    } finally {
      state.authBusy = false;
      setButtonLoading(activeBtn, false);
    }
  };

  $("demo-login-btn").onclick = (e) => runDemoLogin(e.currentTarget);
  $("preview-mindspace-btn").onclick = (e) => runPreviewLogin(e.currentTarget, "home");
  if ($("hero-demo-btn")) $("hero-demo-btn").onclick = (e) => runDemoLogin(e.currentTarget);
  if ($("landing-bottom-demo")) $("landing-bottom-demo").onclick = (e) => runDemoLogin(e.currentTarget);
  if ($("hero-preview-btn")) $("hero-preview-btn").onclick = (e) => runPreviewLogin(e.currentTarget, "home");
  if ($("landing-preview-top")) $("landing-preview-top").onclick = (e) => runPreviewLogin(e.currentTarget, "home");

  if ($("hero-explore-anchor")) {
    $("hero-explore-anchor").onclick = (e) => {
      e.preventDefault();
      $("explore-experience")?.scrollIntoView({
        behavior: document.body.classList.contains("low-bandwidth") ? "auto" : "smooth",
      });
    };
  }
  if ($("landing-goto-signin")) $("landing-goto-signin").onclick = () => openAuthPortal("signin");
  if ($("landing-goto-register")) $("landing-goto-register").onclick = () => openAuthPortal("register");
  if ($("hero-explore-btn")) $("hero-explore-btn").onclick = () => openAuthPortal("register");
  if ($("landing-bottom-join")) $("landing-bottom-join").onclick = () => openAuthPortal("signin");
  if ($("auth-back-landing")) $("auth-back-landing").onclick = openLandingShowcase;
  if ($("landing-brand-btn")) $("landing-brand-btn").onclick = openLandingShowcase;

  $("landing-mood-pills")?.querySelectorAll(".l-mood-pill").forEach((pill) => {
    const activate = () => applyLandingMood(pill.dataset.lmood);
    pill.onclick = activate;
    pill.onmouseenter = activate;
    pill.onfocus = activate;
  });

  document.querySelectorAll(".interactive-preview-card[data-preview-target]").forEach((card) => {
    card.setAttribute("tabindex", "0");
    card.setAttribute("role", "button");
    const openTarget = () => runPreviewLogin(null, card.dataset.previewTarget || "home");
    card.onclick = openTarget;
    card.onkeydown = (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openTarget();
      }
    };
  });

  $("demo-upgrade-btn").onclick = async () => {
    sessionStorage.removeItem("mindspace_mood_seen");
    state.leftAnonIds.clear();
    state.readNotifIds.clear();
    state.anonSearch = "";
    await api("/api/auth/logout", "POST", {});
    await loadApp({ resetView: true });
    openAuthPortal("register");
  };

  $("logout-btn").onclick = async () => {
    sessionStorage.removeItem("mindspace_mood_seen");
    state.leftAnonIds.clear();
    state.readNotifIds.clear();
    state.anonSearch = "";
    await api("/api/auth/logout", "POST", {});
    openLandingShowcase();
    await loadApp({ resetView: true });
  };

  $("notif-bell-btn")?.addEventListener("click", (e) => {
    e.stopPropagation();
    updateNotificationsUI();
    $("notif-popover")?.classList.toggle("hidden");
  });
  $("notif-popover")?.addEventListener("click", (e) => e.stopPropagation());
  $("notif-mark-read")?.addEventListener("click", () => {
    (state.data?.notifications || []).forEach((n) => state.readNotifIds.add(n.id));
    updateNotificationsUI();
  });
  $("notif-list")?.addEventListener("click", (e) => {
    const item = e.target instanceof Element ? e.target.closest(".notif-pop-item") : null;
    if (!item) return;
    if (item.dataset.notifId) state.readNotifIds.add(item.dataset.notifId);
    updateNotificationsUI();
    $("notif-popover")?.classList.add("hidden");
    const target = item.dataset.notifTarget;
    if (target && VIEW_TITLES[target]) switchView(target);
  });

  document.querySelectorAll(".nav-item").forEach((b) => {
    b.onclick = () => switchView(b.dataset.view);
  });

  $("brand-home-btn").onclick = () => switchView("home");
  document.addEventListener("click", () => {
    document.querySelectorAll(".more-menu").forEach((m) => m.classList.add("hidden"));
    $("notif-popover")?.classList.add("hidden");
  });

  $("edit-close-x").onclick = () => $("edit-post-modal").classList.add("hidden");
  $("edit-cancel-btn").onclick = () => $("edit-post-modal").classList.add("hidden");
  $("edit-post-form").onsubmit = async (e) => {
    e.preventDefault();
    if (!editContext) return;
    try {
      if (editContext.kind === "campus") {
        await api("/api/campus-posts/edit", "POST", {
          post_id: editContext.id,
          title: $("edit-title-input").value,
          body: $("edit-body-input").value,
        });
      } else if (editContext.kind === "circle") {
        await api("/api/circles/edit", "POST", {
          post_id: editContext.id,
          title: $("edit-title-input").value,
          body: $("edit-body-input").value,
        });
      } else if (editContext.kind === "anonymous") {
        await api("/api/anonymous/edit", "POST", {
          id: editContext.id,
          claim_token: editContext.claimToken || "",
          message: $("edit-body-input").value,
        });
      } else if (editContext.kind === "campus_reply") {
        await api("/api/campus-posts/reply/edit", "POST", {
          id: editContext.id,
          body: $("edit-body-input").value,
        });
      } else if (editContext.kind === "circle_reply") {
        await api("/api/circles/reply/edit", "POST", {
          id: editContext.id,
          body: $("edit-body-input").value,
        });
      } else if (editContext.kind === "anon_reply") {
        await api("/api/anonymous/reply/edit", "POST", {
          id: editContext.id,
          claim_token: editContext.claimToken || "",
          body: $("edit-body-input").value,
        });
      }
      $("edit-post-modal").classList.add("hidden");
      showToast(
        editContext.kind.endsWith("_reply") ? "Comment updated." : "Post updated."
      );
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };

  const closeReason = () => $("reason-modal").classList.add("hidden");
  $("reason-close-x").onclick = closeReason;
  $("reason-skip-btn").onclick = async () => {
    closeReason();
    if (reasonCallback) await reasonCallback("");
  };
  $("reason-submit-btn").onclick = async () => {
    const reason = $("reason-input").value.trim();
    closeReason();
    if (reasonCallback) await reasonCallback(reason);
  };

  $("open-mobile-nav").onclick = () => $("sidebar").classList.add("open");
  $("close-mobile-nav").onclick = () => $("sidebar").classList.remove("open");
  $("open-mood-btn").onclick = openMoodModal;
  $("urgent-help-btn").onclick = () => switchView("support");
  $("nudge-open-support").onclick = () => switchView("support");
  $("nudge-dismiss").onclick = () => $("helpline-nudge").classList.add("hidden");

  const closePreviewActionPrompt = () => $("preview-action-modal").classList.add("hidden");
  $("preview-action-close-x").onclick = closePreviewActionPrompt;
  $("preview-action-keep-browsing").onclick = closePreviewActionPrompt;
  $("preview-action-signin").onclick = openSignInFromPreview;
  $("preview-banner-signin").onclick = openSignInFromPreview;
  $("preview-action-modal").onclick = (event) => {
    if (event.target === $("preview-action-modal")) closePreviewActionPrompt();
  };

  const previewNavigationSelector = ".nav-item, #brand-home-btn, #open-mobile-nav, #close-mobile-nav, #urgent-help-btn, #logout-btn, #nudge-open-support, #nudge-dismiss, #preview-action-close-x, #preview-action-keep-browsing, #preview-action-signin, #preview-banner-signin, #notif-bell-btn, #notif-mark-read, .notif-pop-item, #anon-search-input, #anon-clear-filters, [data-goto], [data-cat], [data-atopic], [data-filter-circle], [data-bfilter]";
  document.addEventListener("click", (event) => {
    if (!isPreviewMode()) return;
    const control = event.target instanceof Element
      ? event.target.closest("button, input, textarea, select")
      : null;
    if (!control || control.matches(previewNavigationSelector)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    showPreviewActionPrompt();
  }, true);
  document.addEventListener("focusin", (event) => {
    if (!isPreviewMode()) return;
    const field = event.target instanceof Element
      ? event.target.closest("#app-shell input, #app-shell textarea, #app-shell select")
      : null;
    if (!field || field.matches("#anon-search-input")) return;
    field.blur();
    showPreviewActionPrompt();
  }, true);
  document.addEventListener("beforeinput", (event) => {
    if (!isPreviewMode() || !event.target.closest?.("#app-shell input, #app-shell textarea")) return;
    if (event.target.matches?.("#anon-search-input")) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    showPreviewActionPrompt();
  }, true);
  document.addEventListener("submit", (event) => {
    if (!isPreviewMode() || !event.target.closest?.("#app-shell")) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    showPreviewActionPrompt();
  }, true);

  $("quick-hide-btn").onclick = () => {
    $("quick-hide-screen").classList.remove("hidden");
    history.pushState({ view: state.activeView, quickHide: true }, "", `#${state.activeView}`);
  };
  $("exit-quick-hide").onclick = () => {
    $("quick-hide-screen").classList.add("hidden");
    if (history.state?.quickHide) history.back();
  };

  // Support trackpad swipe-right / browser Back button cleanly inside the app
  window.addEventListener("popstate", (e) => {
    if (!$("quick-hide-screen").classList.contains("hidden")) {
      $("quick-hide-screen").classList.add("hidden");
      return;
    }
    if (!$("mood-modal").classList.contains("hidden")) {
      $("mood-modal").classList.add("hidden");
      return;
    }
    if (state.data?.authenticated) {
      if (e.state?.guard) {
        state.viewHistory = [];
        switchView("home", { pushHistory: false });
        history.pushState({ view: "home" }, "", "#home");
        return;
      }
      const target = e.state?.view && VIEW_TITLES[e.state.view] ? e.state.view : "home";
      if (state.viewHistory.length > 0) state.viewHistory.pop();
      switchView(target, { pushHistory: false });
    }
  });

  $("onboarding-form").onsubmit = async (e) => {
    e.preventDefault();
    const ints = [...$("onb-interests").querySelectorAll(".chip-toggle.selected")].map((b) => b.dataset.int).join(",");
    try {
      await api("/api/onboarding", "POST", {
        display_name: $("onb-display").value,
        interests: ints,
        use_nickname: $("onb-nickname").checked,
        private_reflections: $("onb-private").checked,
        mood_popup_enabled: $("onb-popup").checked,
        consent_accepted: $("onb-consent").checked,
      });
      $("onboarding-modal").classList.add("hidden");
      showToast("Privacy preferences saved.");
      await loadApp(true);
    } catch (err) {
      showToast(err.message);
    }
  };

  $("mood-options").querySelectorAll(".mood-btn").forEach((b) => {
    b.onclick = () => {
      state.selectedMood = b.dataset.mood;
      $("mood-options").querySelectorAll(".mood-btn").forEach((x) => x.classList.remove("selected"));
      b.classList.add("selected");
      $("mood-save-btn").disabled = false;
    };
  });

  const skipMood = () => {
    sessionStorage.setItem("mindspace_mood_seen", "1");
    $("mood-modal").classList.add("hidden");
    if (history.state?.modal === "mood") {
      history.replaceState({ view: state.activeView }, "", `#${state.activeView}`);
    }
  };
  $("mood-skip-btn").onclick = skipMood;
  $("mood-skip-x").onclick = skipMood;

  $("mood-save-btn").onclick = async () => {
    if (!state.selectedMood) return;
    try {
      const res = await api("/api/checkin", "POST", {
        mood: state.selectedMood,
        note: $("mood-note").value,
      });
      sessionStorage.setItem("mindspace_mood_seen", "1");
      $("mood-modal").classList.add("hidden");
      if (history.state?.modal === "mood") {
        history.replaceState({ view: state.activeView }, "", `#${state.activeView}`);
      }
      if (res.show_helpline_nudge) showHelplineNudge();
      showToast("Homepage personalized for how you feel today.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  };
}

function initLandingReveal() {
  const sections = document.querySelectorAll(".reveal-section");
  if (!sections.length) return;
  if (!("IntersectionObserver" in window) || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) {
    sections.forEach((s) => s.classList.add("is-visible"));
    return;
  }
  const io = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (entry.isIntersecting) {
          entry.target.classList.add("is-visible");
          io.unobserve(entry.target);
        }
      });
    },
    { threshold: 0.08 }
  );
  sections.forEach((s) => {
    const rect = s.getBoundingClientRect();
    if (rect.top < window.innerHeight * 0.95) {
      s.classList.add("is-visible");
    } else {
      s.classList.add("reveal-pending");
      io.observe(s);
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  bindEvents();
  initLandingReveal();
  loadApp().catch((err) => showToast(err.message));
});
