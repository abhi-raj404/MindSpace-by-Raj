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
  settingsSection: "account",
  annFilter: "all",
  pendingReg: null,
  otpTimer: null,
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
  announcements: "College & Platform Announcements",
  feedback: "Feedback & Suggestions",
  settings: "Privacy & Settings",
  "pending-approval": "Pending Approval",
  "college-admin": "College Admin Console",
  "platform-admin": "Platform Governance Console",
};

const PENDING_ALLOWED_VIEWS = new Set(["pending-approval", "reflect", "settings", "feedback"]);

function isPendingStudent(u) {
  if (!u || u.is_demo || u.role !== "student") return false;
  const st = u.real_verification_status || u.verification_status;
  return st === "pending_approval" || st === "rejected";
}

function isPendingCollegeAdmin(u) {
  if (!u || u.is_demo || u.role !== "college_admin") return false;
  const cst = u.real_campus_status || u.campus_status;
  return cst === "pending_verification" || cst === "rejected" || cst === "suspended";
}

function isUserPendingApproval(u) {
  return isPendingStudent(u) || isPendingCollegeAdmin(u);
}

function applyUserPreferences(prefs) {
  const p = prefs || {};
  const themePref = p.theme || "light";
  const accentPref = p.accent_color || "terracotta";
  const prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
  const resolvedTheme = themePref === "system" ? (prefersDark ? "dark" : "light") : themePref;
  document.documentElement.classList.remove("theme-dark-init");
  document.body.classList.toggle("theme-dark", resolvedTheme === "dark");
  document.body.dataset.accent = accentPref;
  document.body.classList.remove("font-small", "font-medium", "font-large");
  document.body.classList.add(`font-${p.font_size || "medium"}`);
  document.body.classList.toggle("layout-compact", p.layout_density === "compact");
  document.body.classList.toggle("high-contrast", Boolean(p.high_contrast));
  if (p.reduced_motion || p.data_saver) {
    document.body.classList.add("low-bandwidth");
  }
  try {
    localStorage.setItem("mindspace_theme", themePref);
    localStorage.setItem("mindspace_accent", accentPref);
  } catch {}
}

function updatePasswordStrength(pwd, fillEl, labelEl) {
  if (!fillEl || !labelEl) return;
  const v = String(pwd || "");
  if (!v) {
    fillEl.style.width = "0%";
    labelEl.textContent = "";
    return;
  }
  let score = 0;
  if (v.length >= 6) score += 1;
  if (v.length >= 10) score += 1;
  if (/[A-Z]/.test(v) && /[a-z]/.test(v)) score += 1;
  if (/[0-9]/.test(v)) score += 1;
  if (/[^A-Za-z0-9]/.test(v)) score += 1;
  const levels = [
    ["20%", "#C24136", "Weak — add length & numbers"],
    ["45%", "#D28B24", "Fair — add uppercase or symbols"],
    ["70%", "#536E4D", "Good"],
    ["100%", "#2F5C2A", "Strong"],
  ];
  const idx = score <= 1 ? 0 : score === 2 ? 1 : score <= 4 ? 2 : 3;
  fillEl.style.width = levels[idx][0];
  fillEl.style.background = levels[idx][1];
  labelEl.textContent = levels[idx][2];
}

async function openAnnouncementModal(ann) {
  if (!ann) return;
  const badges = [];
  if (ann.is_pinned) badges.push(`<span class="badge badge-terra">Pinned</span>`);
  if (ann.priority && ann.priority !== "Normal") {
    badges.push(`<span class="badge ${ann.priority === "Urgent" ? "badge-warn" : "badge-honey"}">${esc(ann.priority)}</span>`);
  }
  if (ann.is_platform_wide) badges.push(`<span class="badge badge-lavender">Platform-Wide</span>`);
  badges.push(`<span class="badge badge-blue">${esc(ann.category || "Announcement")}</span>`);
  $("ann-modal-badges").innerHTML = badges.join("");
  $("ann-modal-title").textContent = ann.title;
  $("ann-modal-meta").textContent = `Issued by ${ann.campus_name || "Campus Administration"} • ${ann.author_name} • ${ann.created_at}`;
  $("ann-modal-body").textContent = ann.body;
  $("announcement-detail-modal").classList.remove("hidden");
  if (!ann.is_read) {
    try {
      await api("/api/announcements/read", "POST", { announcement_id: ann.id });
      ann.is_read = 1;
      await loadApp();
    } catch {
      // ignore read sync error
    }
  }
}

let pwdConfirmCallback = null;
function openPasswordConfirmModal({ eyebrow, title, descHtml, submitLabel, requireFinalCheck = false, isDemo = false, danger = false, onVerify }) {
  pwdConfirmCallback = onVerify;
  $("pwd-confirm-eyebrow").textContent = eyebrow || "Security Verification";
  $("pwd-confirm-title").textContent = title || "Confirm your password";
  $("pwd-confirm-desc").innerHTML = descHtml || "";
  $("pwd-confirm-input").value = "";
  $("pwd-confirm-input").required = !isDemo;
  $("pwd-confirm-input-wrap").classList.toggle("hidden", Boolean(isDemo));
  $("pwd-confirm-final-check").checked = false;
  $("pwd-confirm-final-wrap").classList.toggle("hidden", !requireFinalCheck);
  $("pwd-confirm-error").classList.add("hidden");
  const btn = $("pwd-confirm-submit-btn");
  btn.textContent = submitLabel || "Verify & Continue";
  btn.className = `btn ${danger ? "btn-danger-fill" : "btn-primary"}`;
  $("password-confirm-modal").classList.remove("hidden");
  if (!isDemo) $("pwd-confirm-input")?.focus();
}

const VALID_APP_VIEWS = new Set(Object.keys(VIEW_TITLES));
let uploadedCoLogoDataUrl = "";
let uploadedCaLogoDataUrl = "";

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

function getDefaultDashboardView(data = state.data) {
  const u = data?.user;
  if (!data?.demo_explorer && isUserPendingApproval(u)) return "pending-approval";
  const role = u?.role || "student";
  if (role === "platform_admin") return "platform-admin";
  if (role === "college_admin") return "college-admin";
  return "home";
}

function parseCurrentRoute() {
  const rawPath = (window.location.pathname || "/").replace(/\/+$/, "") || "/";
  const hashView = (window.location.hash || "").replace(/^#/, "").trim();
  if (rawPath === "/" && hashView) {
    if (hashView === "landing") return { kind: "landing" };
    if (hashView === "login") return { kind: "auth", mode: "signin" };
    if (hashView === "register") return { kind: "auth", mode: "register" };
    if (hashView === "onboard-college") return { kind: "auth", mode: "onboard" };
    if (VALID_APP_VIEWS.has(hashView)) return { kind: "app", view: hashView };
  }
  if (rawPath === "/" || rawPath === "/landing") return { kind: "landing" };
  if (rawPath === "/login") return { kind: "auth", mode: "signin" };
  if (rawPath === "/register") return { kind: "auth", mode: "register" };
  if (rawPath === "/onboard-college") return { kind: "auth", mode: "onboard" };
  const slug = rawPath.slice(1);
  if (VALID_APP_VIEWS.has(slug)) return { kind: "app", view: slug };
  return { kind: "landing" };
}

function urlForRoute(route) {
  if (route.kind === "landing") return "/";
  if (route.kind === "auth") {
    if (route.mode === "register") return "/register";
    if (route.mode === "onboard") return "/onboard-college";
    return "/login";
  }
  if (route.kind === "app" && VALID_APP_VIEWS.has(route.view)) {
    return `/${route.view}`;
  }
  return "/home";
}

function syncHistoryUrl(route, mode = "push") {
  const targetUrl = urlForRoute(route);
  const currentUrl = window.location.pathname + window.location.hash;
  if (currentUrl !== targetUrl) {
    if (mode === "replace") {
      history.replaceState(route, "", targetUrl);
    } else if (mode === "push") {
      history.pushState(route, "", targetUrl);
    }
  } else {
    history.replaceState(route, "", targetUrl);
  }
}

function setAuthTab(mode = "signin") {
  state.authMode = mode;
  $("tab-signin")?.classList.toggle("active", mode === "signin");
  $("tab-register")?.classList.toggle("active", mode === "register");
  $("tab-onboard")?.classList.toggle("active", mode === "onboard");
  $("signin-form")?.classList.toggle("hidden", mode !== "signin");
  $("register-form")?.classList.toggle("hidden", mode !== "register");
  $("verify-otp-panel")?.classList.add("hidden");
  $("college-onboard-form")?.classList.toggle("hidden", mode !== "onboard");
  $("auth-demo-footer")?.classList.toggle("hidden", mode === "onboard");
  $("forgot-panel")?.classList.add("hidden");
  $("auth-main-panel")?.classList.remove("hidden");
  $("signin-error")?.classList.add("hidden");
  $("register-error")?.classList.add("hidden");
  $("verify-otp-error")?.classList.add("hidden");
  $("co-error")?.classList.add("hidden");
}

function openAuthPortal(mode = "signin", { pushHistory = true, preselectCampusId = null } = {}) {
  $("app-shell")?.classList.add("hidden");
  $("auth-view")?.classList.remove("hidden");
  $("landing-showcase")?.classList.add("hidden");
  $("auth-portal")?.classList.remove("hidden");
  setAuthTab(mode);
  if (preselectCampusId && $("reg-campus")) {
    $("reg-campus").value = String(preselectCampusId);
    $("reg-campus").dispatchEvent(new Event("change"));
  }
  if (pushHistory) {
    syncHistoryUrl({ kind: "auth", mode }, "push");
  }
  window.scrollTo({ top: 0, behavior: document.body.classList.contains("low-bandwidth") ? "auto" : "smooth" });
  if (mode === "signin") $("signin-identifier")?.focus();
  else if (mode === "register") $("reg-email")?.focus();
  else $("co-name")?.focus();
}

function openLandingShowcase({ pushHistory = true } = {}) {
  $("app-shell")?.classList.add("hidden");
  $("auth-view")?.classList.remove("hidden");
  $("auth-portal")?.classList.add("hidden");
  $("landing-showcase")?.classList.remove("hidden");

  const isAuth = Boolean(state.data?.authenticated && state.data?.user);
  $("landing-guest-actions")?.classList.toggle("hidden", isAuth);
  $("landing-member-actions")?.classList.toggle("hidden", !isAuth);
  if (isAuth && $("landing-member-pill")) {
    const u = state.data.user;
    $("landing-member-pill").textContent = `${u.display_name} • ${u.campus_name || "MindSpace"}`;
  }
  renderLandingCampuses();

  if (pushHistory) {
    syncHistoryUrl({ kind: "landing" }, "push");
  }
  window.scrollTo({ top: 0, behavior: document.body.classList.contains("low-bandwidth") ? "auto" : "smooth" });
}

function renderLandingCampuses() {
  const grid = $("landing-campus-grid");
  if (!grid) return;
  const filterText = ($("landing-campus-filter")?.value || "").trim().toLowerCase();
  const campuses = (state.data?.campuses || []).filter((c) => {
    if (!filterText) return true;
    return (
      String(c.name || "").toLowerCase().includes(filterText) ||
      String(c.city || "").toLowerCase().includes(filterText) ||
      String(c.domain || "").toLowerCase().includes(filterText)
    );
  });
  if (!campuses.length) {
    grid.innerHTML = `<div class="campus-dir-card"><p class="muted" style="margin:0;">No approved campus matches "${esc(filterText)}" yet. You can submit your college using <strong>Onboard Your College</strong>.</p></div>`;
    return;
  }
  grid.innerHTML = campuses
    .map((c) => {
      const initials = String(c.name || "M")
        .split(/\s+/)
        .slice(0, 2)
        .map((w) => w.charAt(0).toUpperCase())
        .join("") || "MS";
      const logoMarkup = c.logo_url
        ? `<img class="campus-crest-img" src="${esc(c.logo_url)}" alt="${esc(c.name)} crest" />`
        : `<div class="campus-crest-fallback" aria-hidden="true">${esc(initials)}</div>`;
      return `
        <article class="campus-dir-card">
          <div>
            <div class="campus-card-head">
              ${logoMarkup}
              <div>
                <strong style="display:block; color:var(--cocoa-deep); font-size:0.98rem;">${esc(c.name)}</strong>
                <span class="muted" style="font-size:0.8rem;">${esc(c.city || "India")} &bull; ${esc(c.kind || "Verified Campus")}</span>
              </div>
            </div>
            <p class="muted" style="font-size:0.84rem; margin:10px 0 8px;">${esc(c.description || "Private isolated wellbeing space for verified campus peers.")}</p>
          </div>
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
            <span class="status-pill status-approved">Verified Campus${c.domain ? ` &bull; @${esc(c.domain)}` : ""}</span>
            <button type="button" class="btn btn-soft btn-sm landing-join-campus-btn" data-join-campus="${c.id}">Join Space</button>
          </div>
        </article>`;
    })
    .join("");

  grid.querySelectorAll(".landing-join-campus-btn").forEach((btn) => {
    btn.onclick = () => {
      if (state.data?.authenticated) {
        switchView(getDefaultDashboardView(), { pushHistory: true });
      } else {
        openAuthPortal("register", { pushHistory: true, preselectCampusId: btn.dataset.joinCampus });
      }
    };
  });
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

function getRegCampusFiltered(campuses) {
  const q = ($("reg-campus-search")?.value || "").trim().toLowerCase();
  if (!q) return campuses;
  return campuses.filter(
    (c) =>
      String(c.name || "").toLowerCase().includes(q) ||
      String(c.city || "").toLowerCase().includes(q) ||
      String(c.domain || "").toLowerCase().includes(q)
  );
}

function updateRegCampusLabel() {
  const campusSel = $("reg-campus");
  const labelEl = $("reg-campus-label");
  if (!campusSel || !labelEl) return;
  const val = campusSel.value;
  if (val === "__new__") {
    labelEl.textContent = "+ My college isn't listed (Request Verification)...";
  } else {
    const picked = (state.data?.campuses || []).find((c) => String(c.id) === String(val));
    if (picked) {
      labelEl.textContent = `${picked.name}${picked.city ? ` (${picked.city})` : ""}${picked.status === "pending_verification" ? " — Pending Verification" : ""}`;
    } else {
      labelEl.textContent = "Select a college or university...";
    }
  }
  const isNew = val === "__new__";
  $("new-campus-fields")?.classList.toggle("hidden", !isNew);
  if ($("reg-new-campus-name")) {
    $("reg-new-campus-name").required = state.authMode === "register" && isNew;
  }
}

function renderRegCampusDropdownList(campuses) {
  const campusSel = $("reg-campus");
  const listEl = $("reg-campus-list");
  if (!campusSel || !listEl) return;
  const filtered = getRegCampusFiltered(campuses);
  const currentVal = campusSel.value;
  const itemsHtml = filtered
    .map((c) => {
      const isPending = c.status === "pending_verification";
      const isSel = String(c.id) === String(currentVal);
      return `
        <button type="button" class="campus-combo-item ${isSel ? "selected" : ""}" data-campus-pick="${c.id}" role="option" aria-selected="${isSel}">
          <span class="campus-combo-item-text">
            <span class="campus-combo-item-name">${esc(c.name)}</span>
            <span class="campus-combo-meta">${esc(c.city || "India")}${c.domain ? ` &bull; @${esc(c.domain)}` : ""}</span>
          </span>
          <span class="campus-combo-pill ${isPending ? "pending" : "verified"}">${isPending ? "Pending Verification" : "Verified"}</span>
        </button>`;
    })
    .join("");
  const newOptHtml = `
    <button type="button" class="campus-combo-item ${currentVal === "__new__" ? "selected" : ""}" data-campus-pick="__new__" role="option" aria-selected="${currentVal === "__new__"}">
      <span class="campus-combo-item-text">
        <span class="campus-combo-item-name">+ My college isn't listed...</span>
        <span class="campus-combo-meta">Request adding your campus space</span>
      </span>
      <span class="campus-combo-pill custom">Request</span>
    </button>`;
  listEl.innerHTML =
    (itemsHtml || `<div class="tiny-note" style="padding:8px 10px; margin:0;">No registered college matches that search.</div>`) + newOptHtml;

  listEl.querySelectorAll("[data-campus-pick]").forEach((btn) => {
    btn.onclick = () => {
      campusSel.value = btn.dataset.campusPick;
      updateRegCampusLabel();
      $("reg-campus-panel")?.classList.add("hidden");
      $("reg-campus-trigger")?.setAttribute("aria-expanded", "false");
    };
  });
}

function populateAuthOptions(data) {
  const campusSel = $("reg-campus");
  if (campusSel && Array.isArray(data.campuses)) {
    const prev = campusSel.value;
    campusSel.innerHTML =
      data.campuses
        .map((c) => `<option value="${c.id}">${esc(c.name)}${c.city ? ` (${esc(c.city)})` : ""}</option>`)
        .join("") + `<option value="__new__">+ My college isn't listed (Request Verification)...</option>`;
    if (prev && [...campusSel.options].some((o) => o.value === prev)) {
      campusSel.value = prev;
    } else if (data.campuses.length) {
      campusSel.value = String(data.campuses[0].id);
    }
    updateRegCampusLabel();
    renderRegCampusDropdownList(data.campuses);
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
  const hasTitle = Boolean(ctx.hasTitle || ctx.kind === "campus" || ctx.kind === "circle");
  const hasExtra = Boolean(ctx.hasExtra);
  const isReply =
    ctx.isReply ||
    ctx.kind === "campus_reply" ||
    ctx.kind === "circle_reply" ||
    ctx.kind === "anon_reply" ||
    String(ctx.contentType || "").endsWith("_reply");
  $("edit-post-title").textContent =
    ctx.modalTitle || (ctx.kind === "admin_edit" ? `Admin Edit (${ctx.itemLabel || "Content"})` : isReply ? "Update your comment" : "Update your message");
  $("edit-title-label").textContent = ctx.titleLabel || "Title";
  $("edit-extra-label").textContent = ctx.extraLabel || "When / Schedule";
  $("edit-body-label").textContent = ctx.bodyLabel || "Message";
  $("edit-title-wrap").classList.toggle("hidden", !hasTitle);
  $("edit-title-input").required = hasTitle;
  $("edit-title-input").value = ctx.title || "";
  $("edit-extra-wrap").classList.toggle("hidden", !hasExtra);
  $("edit-extra-input").required = hasExtra;
  $("edit-extra-input").value = ctx.extra || "";
  $("edit-body-input").value = ctx.body || "";
  $("edit-post-modal").classList.remove("hidden");
}

function isAdminUser() {
  const r = state.data?.user?.role;
  return r === "college_admin" || r === "platform_admin";
}

function isPendingMembership() {
  const u = state.data?.user;
  if (!u || u.is_demo || u.role !== "student") return false;
  return u.verification_status === "pending_approval" || u.verification_status === "rejected";
}

function pendingMembershipBannerHtml() {
  const u = state.data?.user;
  let html = "";
  if (u && !u.is_demo && !u.is_preview && u.email_verified === 0) {
    html += `
    <div class="pending-member-banner" role="status" style="margin-bottom:10px;">
      <div>
        <strong style="color:#7E561C;">Verify Your Email Address</strong>
        <p class="muted" style="margin:3px 0 0; font-size:0.84rem;">
          Enter the 6-digit verification code sent to <strong>${esc(u.email)}</strong> to verify your email.${state.pendingEmailOtp ? ` (Local preview code: <strong>${esc(state.pendingEmailOtp)}</strong>)` : ""}
        </p>
      </div>
      <div class="action-group" style="align-items:center; flex-wrap:wrap;">
        <input id="banner-email-otp" type="text" inputmode="numeric" maxlength="6" placeholder="6-digit code" style="width:116px; padding:6px 10px; font-size:0.86rem;" value="${esc(state.pendingEmailOtp || "")}" />
        <button class="btn btn-primary btn-sm" data-verify-email-btn type="button">Verify Email</button>
        <button class="btn btn-outline btn-sm" data-resend-email-btn type="button">Resend Code</button>
      </div>
    </div>`;
  }
  if (!isPendingMembership()) return html;
  const rejected = u.verification_status === "rejected";
  html += `
    <div class="pending-member-banner" role="status">
      <div>
        <strong style="color:${rejected ? "#8A2E27" : "#7E561C"};">
          ${rejected ? "Campus Join Request Declined" : "Campus Join Request Pending College Admin Approval"}
        </strong>
        <p class="muted" style="margin:3px 0 0; font-size:0.84rem;">
          ${
            rejected
              ? `Your join request for ${esc(u.campus_name || "this campus")} was declined. Contact your institution coordinator or switch campuses in Privacy &amp; Settings.`
              : `Your account is connected to ${esc(u.campus_name || "your campus")} and waiting for College Admin approval to unlock campus posting, replies, circles, and buddy actions. Private Reflection stays open anytime.`
          }
        </p>
      </div>
      <div class="action-group">
        <button class="btn btn-lavender btn-sm" data-goto="reflect" type="button">Open Private Reflection</button>
        <button class="btn btn-outline btn-sm" data-goto="settings" type="button">Privacy &amp; Settings</button>
      </div>
    </div>`;
  return html;
}

let shieldRetryEl = null;
function openSafetyShieldModal({ category, message, retryEl } = {}) {
  shieldRetryEl = retryEl || null;
  if ($("shield-category-badge")) {
    $("shield-category-badge").textContent = category || "Explicit or Objectionable Language";
  }
  if ($("shield-modal-msg")) {
    $("shield-modal-msg").textContent =
      message ||
      "MindSpace AI Safety Shield blocked explicit, abusive, or harassing language in shared campus spaces.";
  }
  const canReflect = Boolean(state.data?.authenticated && state.data?.user);
  $("shield-reflect-btn")?.classList.toggle("hidden", !canReflect);
  $("shield-modal")?.classList.remove("hidden");
}

function clientCheckModeration(text) {
  const raw = String(text || "").trim().toLowerCase();
  if (!raw) return null;
  const norm = raw
    .replaceAll("0", "o")
    .replaceAll("1", "i")
    .replaceAll("3", "e")
    .replaceAll("4", "a")
    .replaceAll("5", "s")
    .replaceAll("@", "a")
    .replaceAll("$", "s");
  const collapsed = norm.replace(/[^a-z]+/g, " ");
  const tight = norm.replace(/[^a-z]+/g, "");
  const wordRe = /\b(sex|sexual|sexy|porn|porno|pornography|nude|nudes|naked|horny|dick|cock|pussy|boobs|tits|fuck|fucking|fucked|bitch|whore|slut|bastard|asshole|cunt|rape|kill yourself|kys|worthless loser)\b/i;
  const compactList = ["fuck", "porno", "pornography", "blowjob", "handjob", "rape", "kys", "asshole", "bastard", "whore", "bitch"];
  const spacedExplicitRe = /\bs[\W_]*e[\W_]*x\b|\bf[\W_]*u[\W_]*c[\W_]*k\b|\bp[\W_]*o[\W_]*r[\W_]*n\b|\bn[\W_]*u[\W_]*d[\W_]*e\b/i;
  if (wordRe.test(raw) || wordRe.test(collapsed) || spacedExplicitRe.test(norm) || compactList.some((w) => tight.includes(w))) {
    return {
      category: "Explicit or Objectionable Language",
      message:
        "MindSpace AI Safety Shield prevents explicit, sexual, abusive, or harassing words in shared campus spaces. Please rephrase respectfully—or switch to Private Reflection if you need a strictly private unfiltered space.",
    };
  }
  return null;
}

function handleActionError(err, retryEl = null) {
  if (err && err.code === "moderation_blocked") {
    openSafetyShieldModal({
      category: err.flaggedCategory || "Community Safety",
      message: err.message,
      retryEl,
    });
    return;
  }
  showToast(err?.message || "Could not complete request.");
}

const ADMIN_DELETE_PRESETS = [
  "Community Guidelines Violation",
  "Harassment, Bullying, or Disrespect",
  "Explicit or Objectionable Language",
  "Spam or Off-Topic Content",
  "Privacy or Personal Info Exposure",
  "Safety or Misinformation Concern",
];

let adminDeleteContext = null;
function openAdminDeleteModal({ contentType, contentId, itemLabel }) {
  adminDeleteContext = { contentType, contentId, itemLabel };
  $("admin-delete-eyebrow").textContent = state.data?.user?.role === "platform_admin" ? "Platform Admin Moderation" : "College Admin Moderation";
  $("admin-delete-title").textContent = `Delete ${itemLabel || "item"} with public reason`;
  $("admin-delete-reason").value = "";
  $("admin-delete-error").classList.add("hidden");
  $("admin-delete-chips").innerHTML = ADMIN_DELETE_PRESETS.map(
    (p) => `<button type="button" class="chip-toggle" data-adchip="${esc(p)}">${esc(p)}</button>`
  ).join("");
  $("admin-delete-chips").querySelectorAll("[data-adchip]").forEach((b) => {
    b.onclick = () => {
      $("admin-delete-chips").querySelectorAll(".chip-toggle").forEach((x) => x.classList.remove("selected"));
      b.classList.add("selected");
      $("admin-delete-reason").value = b.dataset.adchip;
      $("admin-delete-error").classList.add("hidden");
    };
  });
  $("admin-delete-modal").classList.remove("hidden");
}

function renderTombstoneCard(itemLabel, item, badgeLabel = "") {
  const who = item.deleted_by_role || "Admin";
  return `
    <article class="deleted-tombstone">
      <div class="deleted-tombstone-head">
        <span>${badgeLabel ? `<span class="badge">${esc(badgeLabel)}</span> ` : ""}${esc(itemLabel)} deleted by ${esc(who)}</span>
        <span class="tiny-note" style="margin:0;">${esc(item.deleted_at || item.created_at || "")}</span>
      </div>
      <div class="deleted-tombstone-reason">
        <strong>Reason:</strong> ${esc(item.deletion_reason || "Removed by campus moderation")}
      </div>
    </article>`;
}

function renderTombstoneReply(itemLabel, rep) {
  const who = rep.deleted_by_role || "Admin";
  return `
    <div class="reply-item deleted-reply-tombstone">
      <div class="reply-content">
        <strong style="color:#8A2E27;">${esc(itemLabel)} deleted by ${esc(who)}</strong>
        <span class="tiny-note" style="margin-left:6px;">&bull; Reason: ${esc(rep.deletion_reason || "Guidelines violation")}</span>
      </div>
    </div>`;
}

function wireAdminModerationButtons(root) {
  if (!root || !isAdminUser()) return;
  root.querySelectorAll("[data-admin-edit]").forEach((btn) => {
    btn.onclick = (e) => {
      e.stopPropagation();
      openEditModal({
        kind: "admin_edit",
        contentType: btn.dataset.adminType,
        contentId: Number(btn.dataset.adminId),
        itemLabel: btn.dataset.adminLabel || "Item",
        hasTitle: btn.dataset.hasTitle === "1",
        titleLabel: btn.dataset.titleLabel || "Title",
        hasExtra: btn.dataset.hasExtra === "1",
        extraLabel: btn.dataset.extraLabel || "When / Availability",
        bodyLabel: btn.dataset.bodyLabel || "Message",
        title: btn.dataset.adminTitle || "",
        extra: btn.dataset.adminExtra || "",
        body: btn.dataset.adminBody || "",
      });
    };
  });
  root.querySelectorAll("[data-admin-del]").forEach((btn) => {
    btn.onclick = (e) => {
      e.stopPropagation();
      openAdminDeleteModal({
        contentType: btn.dataset.adminType,
        contentId: Number(btn.dataset.adminId),
        itemLabel: btn.dataset.adminLabel || "Item",
      });
    };
  });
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
    await loadApp({ forceLanding: true });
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
    err.flaggedCategory = data.flagged_category || "";
    throw err;
  }
  return data;
}

let bootstrapSeq = 0;

async function loadApp(arg = false) {
  const opts = typeof arg === "object" && arg !== null ? arg : { openMoodAfter: Boolean(arg), resetView: false };
  const openMoodAfter = Boolean(opts.openMoodAfter);
  const targetView = opts.targetView || null;
  const forceLanding = Boolean(opts.forceLanding);
  const seq = ++bootstrapSeq;
  const data = await api("/api/bootstrap");
  if (seq !== bootstrapSeq) return state.data;
  state.data = data;
  populateAuthOptions(data);
  $("notif-popover")?.classList.add("hidden");

  const route = parseCurrentRoute();

  if (!data.authenticated || !data.user) {
    stopRealtimeSync();
    state.activeView = "home";
    state.viewHistory = [];
    document.body.classList.remove("low-bandwidth");
    $("demo-banner")?.classList.add("hidden");
    $("preview-banner")?.classList.add("hidden");
    $("demo-explorer-banner")?.classList.add("hidden");
    $("nav-college-admin")?.classList.add("hidden");
    $("nav-platform-admin")?.classList.add("hidden");
    if (!forceLanding && route.kind === "auth") {
      openAuthPortal(route.mode || "signin", { pushHistory: false });
      syncHistoryUrl({ kind: "auth", mode: route.mode || "signin" }, "replace");
    } else if (!forceLanding && route.kind === "app") {
      openAuthPortal("signin", { pushHistory: false });
      syncHistoryUrl({ kind: "auth", mode: "signin" }, "replace");
    } else {
      openLandingShowcase({ pushHistory: false });
      syncHistoryUrl({ kind: "landing" }, forceLanding ? "push" : "replace");
    }
    return data;
  }

  // Authenticated state: toggle role consoles, campus metadata, banners, preferences
  const user = data.user;
  const isLowBw = Boolean(user.low_bandwidth);
  document.body.classList.toggle("low-bandwidth", isLowBw);
  applyUserPreferences(data.user_preferences || {});
  const unreadAnn = Number(data.unread_announcements_count || 0);
  if ($("nav-ann-badge")) {
    $("nav-ann-badge").textContent = String(unreadAnn);
    $("nav-ann-badge").classList.toggle("hidden", unreadAnn <= 0);
  }
  if ($("demo-banner")) {
    const isDemo = Boolean(user.is_demo && !isPreviewMode());
    $("demo-banner").classList.toggle("hidden", !isDemo);
    $("preview-banner")?.classList.toggle("hidden", !isPreviewMode());
    if (isDemo && $("demo-expiry-text")) {
      const hrs = user.demo_hours_left || 24;
      $("demo-expiry-text").textContent = `${hrs} ${hrs === 1 ? "hour" : "hours"} remaining`;
    }
  }
  const inDemoExplorer = Boolean(data.demo_explorer);
  if ($("demo-explorer-banner")) {
    $("demo-explorer-banner").classList.toggle("hidden", !inDemoExplorer);
    if (inDemoExplorer) {
      const isNowApproved = !isUserPendingApproval(user);
      $("demo-explorer-title").textContent = isNowApproved
        ? `🎉 ${user.real_campus_name || "Your campus"} approved your access!`
        : "Exploring Demo College (Read-Only Sample)";
      $("demo-explorer-sub").textContent = isNowApproved
        ? "You can finish what you're doing here or enter your real college anytime."
        : `Fictional sample community while your request for ${user.real_campus_name || "your college"} is pending.`;
      $("demo-explorer-enter-real")?.classList.toggle("hidden", !isNowApproved);
      $("demo-explorer-exit")?.classList.toggle("hidden", isNowApproved);
    }
  }
  $("topbar-user").textContent = isPreviewMode()
    ? `Browsing MindSpace Preview • ${user.campus_name || "Your Campus"}`
    : `Signed in as ${user.display_name} • ${user.campus_name || "Your Campus"}`;
  if ($("sidebar-campus-name")) {
    $("sidebar-campus-name").textContent = user.campus_name || "Your Campus Space";
  }
  if ($("sidebar-role-label")) {
    const vText =
      user.campus_status === "pending_verification"
        ? " • Pending Verification"
        : user.verification_status === "pending_approval"
        ? " • Join Request Pending"
        : user.verification_status === "rejected"
        ? " • Join Declined"
        : user.verification_status === "role_pending_approval"
        ? " • Role Pending Approval"
        : "";
    $("sidebar-role-label").textContent = `${user.role_label || "Student"}${vText}`;
  }
  const logoEl = $("sidebar-campus-logo");
  if (logoEl) {
    if (user.campus_logo_url) {
      logoEl.src = user.campus_logo_url;
      logoEl.alt = `${user.campus_name || "Campus"} logo`;
      logoEl.classList.remove("hidden");
    } else {
      logoEl.classList.add("hidden");
    }
  }
  const effectiveNavRole = data.demo_explorer ? "student" : (user.role || "student");
  document.querySelectorAll(".nav-item[data-role-nav]").forEach((btn) => {
    const allowed = (btn.dataset.roleNav || "").split(",").map((s) => s.trim());
    btn.classList.toggle("hidden", !allowed.includes(effectiveNavRole));
  });
  $("nav-college-admin")?.classList.toggle("hidden", user.role !== "college_admin" || Boolean(data.demo_explorer) || isPendingCollegeAdmin(user));
  $("nav-platform-admin")?.classList.toggle("hidden", user.role !== "platform_admin");
  updateNotificationsUI();
  initRealtimeSync(data.sync_sig);
  checkApprovalWelcome(data);

  // Route Decision:
  // - Returning to "/" while signed in cleanly shows the Landing Page with "Go to Dashboard" & "Sign Out"
  // - Login/register submission navigates straight to targetView / default dashboard via pushHistory
  if (forceLanding || (!targetView && !opts.resetView && route.kind === "landing")) {
    openLandingShowcase({ pushHistory: forceLanding });
    return data;
  }

  let initialView = targetView && VALID_APP_VIEWS.has(targetView)
    ? targetView
    : opts.resetView || route.kind === "auth"
    ? getDefaultDashboardView(data)
    : route.kind === "app" && VALID_APP_VIEWS.has(route.view)
    ? route.view
    : getDefaultDashboardView(data);

  if (initialView === "college-admin" && user.role !== "college_admin") {
    initialView = getDefaultDashboardView(data);
  }
  if (initialView === "platform-admin" && user.role !== "platform_admin") {
    initialView = getDefaultDashboardView(data);
  }

  const pushNav = Boolean(opts.pushRoute);
  const preserveScroll = !targetView && !opts.resetView && !forceLanding && !pushNav;
  switchView(initialView, { pushHistory: pushNav, preserveScroll });
  if (!pushNav) {
    syncHistoryUrl({ kind: "app", view: initialView }, "replace");
  }

  if (!user.onboarding_done && user.role === "student") {
    openOnboardingModal();
  } else if (
    !isPreviewMode() &&
    user.role === "student" &&
    (openMoodAfter ||
      (user.mood_popup_enabled && !sessionStorage.getItem("mindspace_mood_seen")))
  ) {
    openMoodModal();
  }
  return data;
}

function switchView(view, { pushHistory = true, preserveScroll = false } = {}) {
  const user = state.data?.user;
  if (!VALID_APP_VIEWS.has(view)) view = getDefaultDashboardView();
  if (!state.data?.demo_explorer && isUserPendingApproval(user) && !PENDING_ALLOWED_VIEWS.has(view)) {
    view = "pending-approval";
  }
  if (view === "college-admin" && user?.role !== "college_admin") view = getDefaultDashboardView();
  if (view === "platform-admin" && user?.role !== "platform_admin") view = getDefaultDashboardView();

  const savedScrollY = window.scrollY;
  const isSameVisibleView = view === state.activeView && !$("app-shell")?.classList.contains("hidden");

  $("auth-view")?.classList.add("hidden");
  $("app-shell")?.classList.remove("hidden");

  if (pushHistory) {
    syncHistoryUrl({ kind: "app", view }, "push");
  }
  state.activeView = view;
  const shell = $("app-shell");
  if (shell) shell.dataset.activeView = view;
  document.querySelectorAll(".nav-item").forEach((b) => {
    b.classList.toggle("active", b.dataset.view === view);
  });
  document.querySelectorAll(".view").forEach((s) => s.classList.add("hidden"));
  $(`view-${view}`)?.classList.remove("hidden");
  $("topbar-title").textContent = VIEW_TITLES[view] || "MindSpace";
  $("sidebar")?.classList.remove("open");
  renderActiveView();
  if (preserveScroll || isSameVisibleView) {
    window.scrollTo(0, savedScrollY);
    requestAnimationFrame(() => window.scrollTo(0, savedScrollY));
  } else {
    window.scrollTo(0, 0);
  }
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
    announcements: renderAnnouncements,
    feedback: renderFeedback,
    settings: renderSettings,
    "pending-approval": renderPendingApproval,
    "college-admin": renderCollegeAdmin,
    "platform-admin": renderPlatformAdmin,
  };
  handlers[state.activeView]?.();
}

/* ---------------- HOME DASHBOARD ---------------- */
function renderHome() {
  if (state.guidedTimer) {
    clearInterval(state.guidedTimer);
    state.guidedTimer = null;
  }
  const { user, latest_mood, latest_note, recommendations, campus_posts, circles, challenges, campus_announcements, campus_events, campus_info } = state.data;
  const joinedCircles = circles.filter((c) => c.joined);
  const anns = campus_announcements || [];
  const evs = campus_events || [];
  const noteEcho = recommendations?.note_echo || latest_note || "";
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
      <div class="${tabCardTones[c.target_tab] || "card"} card-hover clickable-card" data-card-goto="${esc(c.target_tab)}" tabindex="0" role="link">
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

  const unreadCount = anns.filter((a) => !a.is_read).length;
  const topAnnouncementsHtml = `
    <section class="home-announcements-band" aria-label="College Announcements">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap;">
        <div style="display:flex; align-items:center; gap:8px; flex-wrap:wrap;">
          <span class="badge badge-blue">College Announcements</span>
          ${unreadCount > 0 ? `<span class="badge badge-warn">${unreadCount} Unread</span>` : `<span class="badge badge-sage">All Caught Up</span>`}
          <span class="tiny-note" style="margin:0;">${esc(campus_info?.name || user.campus_name)}</span>
        </div>
        <div class="action-group">
          ${unreadCount > 0 ? `<button id="home-mark-all-ann" class="btn btn-ghost btn-sm" type="button">Mark All Read</button>` : ""}
          <button class="btn btn-outline btn-sm" data-goto="announcements" type="button">See All Announcements (${anns.length})</button>
        </div>
      </div>
      ${
        anns.length
          ? `<div class="ann-strip-grid">
              ${anns
                .slice(0, 3)
                .map(
                  (a) => `
                  <article class="ann-card ${a.priority === "Urgent" ? "ann-urgent" : a.priority === "Important" ? "ann-important" : ""}" data-open-ann="${a.id}" tabindex="0" role="button">
                    <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap; margin-bottom:6px;">
                      <div class="action-group" style="gap:4px;">
                        ${!a.is_read ? `<span class="ann-unread-dot" title="Unread"></span>` : ""}
                        ${a.is_pinned ? `<span class="badge badge-terra">Pinned</span>` : ""}
                        ${a.priority && a.priority !== "Normal" ? `<span class="badge ${a.priority === "Urgent" ? "badge-warn" : "badge-honey"}">${esc(a.priority)}</span>` : ""}
                        ${a.is_platform_wide ? `<span class="badge badge-lavender">Platform</span>` : `<span class="badge">${esc(a.category || "Notice")}</span>`}
                      </div>
                      <span class="tiny-note" style="margin:0;">${esc(a.created_at)}</span>
                    </div>
                    <strong style="display:block; margin-bottom:4px; font-size:0.96rem;">${esc(a.title)}</strong>
                    <p class="muted" style="font-size:0.84rem; margin:0 0 6px;">${esc(a.body.length > 110 ? a.body.slice(0, 110) + "..." : a.body)}</p>
                    <span class="tiny-note" style="margin:0; font-weight:600;">${esc(a.campus_name || campus_info?.name || "Campus")} &bull; Open &rarr;</span>
                  </article>`
                )
                .join("")}
            </div>`
          : `<p class="muted" style="margin:8px 0 0; font-size:0.86rem;">No official announcements posted yet for ${esc(campus_info?.name || user.campus_name)}.</p>`
      }
    </section>
  `;

  $("view-home").innerHTML = `
    ${pendingMembershipBannerHtml()}
    ${topAnnouncementsHtml}
    <div class="page-hero-scene ${moodTone.heroCls}">
      <div class="scene-row" style="align-items:flex-start;">
        <div class="scene-copy">
          <span class="badge ${moodTone.badgeCls}">Current Mood: ${esc(recommendations.label || latest_mood)}</span>
          <h2 style="margin-top:8px;">Welcome back, ${esc(user.display_name)}.</h2>
          <p class="muted" style="margin-bottom:3px;"><strong>${esc(recommendations.headline)}</strong></p>
          <p class="muted" style="margin-bottom:0;">${esc(recommendations.summary)}</p>
          ${noteEcho ? `<div class="home-note-chip"><strong>Today's Note:</strong> &ldquo;${esc(noteEcho)}&rdquo; <span class="badge badge-lavender">Personalized</span></div>` : ""}
        </div>
        <div style="display:flex; align-items:center; gap:12px;">
          <div class="scene-svg-stage" style="width:82px; height:82px;" aria-hidden="true">${moodFaceSvg}</div>
          <button id="home-change-mood" class="btn btn-outline btn-sm" type="button">Change Mood</button>
        </div>
      </div>
      ${exerciseHtml}
    </div>

    <h3 style="margin-bottom:12px;">Suggested for You Right Now <span class="badge badge-lavender">${noteEcho ? "Tailored to your mood & note" : "Supportive, not diagnostic"}</span></h3>
    <div class="grid-3" style="margin-bottom:22px;">${recCards}</div>

    <div class="grid-2">
      <div class="card-rose card-hover clickable-card" data-card-goto="anonymous" tabindex="0" role="link">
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

      <div class="card-lavender card-hover clickable-card" data-card-goto="reflect" tabindex="0" role="link">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons.reflect}</span>
          <div>
            <span class="eyebrow eyebrow-lavender" style="margin-bottom:2px;">Private Journal</span>
            <h3 style="margin:0;">Private Reflection</h3>
          </div>
        </div>
        <p class="muted">${(state.data.reflections || []).length} private ${(state.data.reflections || []).length === 1 ? "entry" : "entries"} saved to your account—visible only to you.</p>
        <button class="btn btn-lavender btn-sm" data-goto="reflect" type="button">Open Private Reflection</button>
      </div>

      <div class="card-sage card-hover clickable-card" data-card-goto="campus" tabindex="0" role="link">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons.campus}</span>
          <h3 style="margin:0;">Latest in Campus Community</h3>
        </div>
        ${
          campus_posts.filter((p) => !p.deleted_by_admin).slice(0, 2).map((p) => `
            <div style="padding:7px 0; border-bottom:1px solid var(--sage-border);">
              <div style="font-weight:600; font-size:0.91rem;">${esc(p.title)}</div>
              <div class="muted" style="font-size:0.79rem;">${esc(p.circle)} &bull; by ${esc(p.author_display)}</div>
            </div>`).join("") || `<p class="muted">No campus posts yet.</p>`
        }
        <button class="btn btn-sage btn-sm" style="margin-top:12px;" data-goto="campus" type="button">View Campus Community</button>
      </div>

      <div class="card-honey card-hover clickable-card" data-card-goto="circles" tabindex="0" role="link">
        <div class="card-ico-head">
          <span class="card-ico-pill" aria-hidden="true">${recIcons.buddies}</span>
          <h3 style="margin:0;">Interest Circles &amp; Activities</h3>
        </div>
        <p class="muted" style="margin-bottom:6px;">Joined: ${joinedCircles.map((c) => esc(c.name)).join(", ") || "None yet"}.</p>
        <p class="muted">Next activity: <strong>${esc(challenges.find((c) => !c.deleted_by_admin)?.title || "Campus Photo Walk")}</strong> (${esc(challenges.find((c) => !c.deleted_by_admin)?.when_text || "This week")})</p>
        <div class="action-group">
          <button class="btn btn-honey btn-sm" data-goto="circles" type="button">Interest Circles</button>
          <button class="btn btn-outline btn-sm" data-goto="buddies" type="button">Find a Buddy</button>
          <button class="btn btn-terra-outline btn-sm" data-goto="support" type="button">Support</button>
        </div>
      </div>
    </div>

    ${
      campus_info || evs.length
        ? `<div class="split-main" style="margin-top:20px;">
            <div class="stack">
              ${
                campus_info && campus_info.status === "pending_verification"
                  ? `<div class="info-pill-box"><strong>Institution Status: Pending Verification</strong> — ${esc(campus_info.name)} is awaiting Platform Admin review. Your workspace stays isolated inside this college.</div>`
                  : `<div class="card-blue">
                      <span class="badge badge-blue">Campus Care Desk</span>
                      <h3 style="margin:8px 0 4px;">${esc(campus_info?.name || user.campus_name)}</h3>
                      <p class="muted" style="margin:0; font-size:0.86rem;">
                        ${esc(campus_info?.support_email || "Student Wellness Office")} &bull; ${esc(campus_info?.support_hours || "Mon-Fri 10 AM - 5 PM")}
                      </p>
                      <div class="action-group" style="margin-top:10px;">
                        <button class="btn btn-soft btn-sm" data-goto="feedback" type="button">Send Feedback</button>
                        <button class="btn btn-outline btn-sm" data-goto="support" type="button">Support Directory</button>
                      </div>
                    </div>`
              }
            </div>

            <div class="card-honey">
              <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; margin-bottom:10px;">
                <h3 style="margin:0;">Upcoming Campus Events</h3>
                <button class="btn btn-outline btn-sm" data-goto="buddies" type="button">All Activities</button>
              </div>
              <div class="stack">
                ${
                  evs.length
                    ? evs.slice(0, 3).map((ev) => `
                        <div class="event-card">
                          <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; margin-bottom:4px;">
                            <span class="badge badge-honey">${esc(ev.category)}</span>
                            <span class="tiny-note" style="margin:0;">${esc(ev.event_date)}</span>
                          </div>
                          <strong style="display:block; margin-bottom:2px;">${esc(ev.title)}</strong>
                          <div class="muted" style="font-size:0.82rem; margin-bottom:6px;">${esc(ev.location)}</div>
                          <p class="muted" style="font-size:0.85rem; margin-bottom:8px;">${esc(ev.description)}</p>
                          <button type="button" class="btn ${ev.my_rsvp ? "btn-primary" : "btn-soft"} btn-sm home-rsvp-btn" data-rsvp-event="${ev.id}">
                            ${ev.my_rsvp ? "Going &#10003;" : "RSVP Going"} (${ev.rsvp_count || 0})
                          </button>
                        </div>`).join("")
                    : `<p class="muted" style="margin:0;">No campus events scheduled yet.</p>`
                }
              </div>
            </div>
          </div>`
        : ""
    }
  `;

  $("home-change-mood").onclick = openMoodModal;
  $("home-mark-all-ann")?.addEventListener("click", async () => {
    await api("/api/announcements/read", "POST", { mark_all: true });
    showToast("All announcements marked as read.");
    await loadApp();
  });
  $("view-home").querySelectorAll("[data-open-ann]").forEach((card) => {
    card.onclick = () => {
      const aid = Number(card.dataset.openAnn);
      const ann = (state.data?.campus_announcements || []).find((x) => Number(x.id) === aid);
      openAnnouncementModal(ann);
    };
  });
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
  $("view-home").querySelectorAll("[data-card-goto]").forEach((card) => {
    card.onclick = (e) => {
      if (e.target instanceof Element && e.target.closest("button, a, input, select, textarea")) return;
      switchView(card.dataset.cardGoto);
    };
    card.onkeydown = (e) => {
      if ((e.key === "Enter" || e.key === " ") && !(e.target instanceof Element && e.target.closest("button, a"))) {
        e.preventDefault();
        switchView(card.dataset.cardGoto);
      }
    };
  });
  $("view-home").querySelectorAll("[data-rsvp-event]").forEach((btn) => {
    btn.onclick = async () => {
      if (isPreviewMode()) {
        showPreviewActionPrompt();
        return;
      }
      try {
        const res = await api("/api/events/rsvp", "POST", { event_id: Number(btn.dataset.rsvpEvent) });
        showToast(res.my_rsvp ? "RSVP saved for this campus event." : "RSVP removed.");
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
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
          const repliesHtml = (p.replies || [])
            .map((r) => {
              if (r.deleted_by_admin) return renderTombstoneReply("Comment", r);
              const rAdminBtns = isAdminUser()
                ? `<button type="button" class="btn btn-ghost btn-sm" style="padding:2px 7px; font-size:0.73rem;" data-admin-edit data-admin-type="campus_reply" data-admin-id="${r.id}" data-admin-label="Comment" data-has-title="0" data-body-label="Comment" data-admin-body="${esc(r.body)}">Edit</button>
                   <button type="button" class="btn btn-ghost btn-sm" style="padding:2px 7px; font-size:0.73rem; color:#9E3B33;" data-admin-del data-admin-type="campus_reply" data-admin-id="${r.id}" data-admin-label="Comment">Delete</button>`
                : "";
              return `
            <div class="reply-item">
              <div class="reply-content"><strong>${r.is_mine ? "You" : esc(r.author_display)}:</strong> ${esc(r.body)}${r.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</div>
              <div class="action-group" style="gap:4px;">
                ${rAdminBtns}
                ${r.is_mine ? `
                  <div class="more-wrap">
                    <button class="more-btn" data-more-btn type="button" aria-label="Comment options">&#8943;</button>
                    <div class="more-menu hidden">
                      <button type="button" data-edit-creply="${p.id}:${r.id}">Edit Comment</button>
                      <button type="button" class="danger" data-del-creply="${r.id}">Delete Comment</button>
                    </div>
                  </div>` : ""}
              </div>
            </div>`;
            })
            .join("");

          if (p.deleted_by_admin) {
            return `
              ${renderTombstoneCard("Post", p, p.circle)}
              ${repliesHtml ? `<div class="reply-list" style="margin-top:-6px; margin-bottom:10px;">${repliesHtml}</div>` : ""}`;
          }

          const isMine = Boolean(p.is_mine);
          const myReacts = new Set(p.my_reactions || []);
          const authorLabel = isMine ? `<span class="badge badge-you">You</span>` : `<span class="author-chip">${avatarCrest(p.author_display)}<strong>${esc(p.author_display)}</strong></span>`;
          const adminBtns = isAdminUser()
            ? `<button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="campus_post" data-admin-id="${p.id}" data-admin-label="Campus Post" data-has-title="1" data-title-label="Title" data-body-label="Details" data-admin-title="${esc(p.title)}" data-admin-body="${esc(p.body)}" type="button">Admin Edit</button>
               <button class="btn btn-terra-outline btn-sm" data-admin-del data-admin-type="campus_post" data-admin-id="${p.id}" data-admin-label="Post" type="button">Delete</button>`
            : "";
          const topRight = isMine
            ? `<div class="action-group">
                 ${adminBtns}
                 <div class="more-wrap">
                   <button class="more-btn" data-more-btn type="button" aria-label="Post options">&#8943;</button>
                   <div class="more-menu hidden">
                     <button type="button" data-edit-campus="${p.id}">Edit Post</button>
                     <button type="button" class="danger" data-del-campus="${p.id}">Delete Post</button>
                   </div>
                 </div>
               </div>`
            : `<div class="action-group">
                 ${adminBtns}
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
          <span><span class="badge">${esc(p.circle)}</span> &nbsp;${authorLabel} &bull; ${esc(p.created_at)}${p.edited_by_admin ? ` &bull; <em>Edited by Admin</em>` : ""}</span>
          ${topRight}
        </div>
        <div class="post-title">${esc(p.title)}</div>
        <div class="post-body">${esc(p.body)}</div>
        <div class="post-actions">${reactionsHtml}</div>
        <div class="reply-list">
          ${repliesHtml}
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
    ${pendingMembershipBannerHtml()}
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
    const title = $("cp-title").value;
    const body = $("cp-body").value;
    const pre = clientCheckModeration(`${title} ${body}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("cp-body") });
      return;
    }
    try {
      const res = await api("/api/campus-posts", "POST", {
        circle: $("cp-cat").value,
        title,
        body,
      });
      if (res.show_helpline_nudge) showHelplineNudge();
      showToast("Posted to Campus Community.");
      await loadApp();
    } catch (err) {
      handleActionError(err, $("cp-body"));
    }
  };

  wireThreeDotMenus($("view-campus"));
  wireAdminModerationButtons($("view-campus"));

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
      const pre = clientCheckModeration(input.value);
      if (pre) {
        openSafetyShieldModal({ ...pre, retryEl: input });
        return;
      }
      try {
        const res = await api("/api/campus-posts/reply", "POST", {
          post_id: Number(form.dataset.replyPost),
          body: input.value,
        });
        if (res.show_helpline_nudge) showHelplineNudge();
        await loadApp();
      } catch (err) {
        handleActionError(err, input);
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
        const repliesHtml = (m.replies || []).map((r) => {
          if (r.deleted_by_admin) return renderTombstoneReply("Anonymous reply", r);
          const isMyRep = Boolean(replyClaims[String(r.id)]);
          const repAuthor = isMyRep ? `<span class="badge badge-you">You</span> <span class="muted">(${esc(r.alias)})</span>` : `<strong>${esc(r.alias)}:</strong>`;
          const repAdminBtns = isAdminUser()
            ? `<button type="button" class="btn btn-ghost btn-sm" style="padding:2px 7px; font-size:0.73rem;" data-admin-edit data-admin-type="anonymous_reply" data-admin-id="${r.id}" data-admin-label="Anonymous Reply" data-has-title="0" data-body-label="Reply" data-admin-body="${esc(r.body)}">Edit</button>
               <button type="button" class="btn btn-ghost btn-sm" style="padding:2px 7px; font-size:0.73rem; color:#9E3B33;" data-admin-del data-admin-type="anonymous_reply" data-admin-id="${r.id}" data-admin-label="Anonymous reply">Delete</button>`
            : "";
          return `
            <div class="reply-item">
              <div class="reply-content">${repAuthor} ${esc(r.body)}${r.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</div>
              <div class="action-group" style="gap:4px;">
                ${repAdminBtns}
                ${isMyRep ? `
                  <div class="more-wrap">
                    <button class="more-btn" data-more-btn type="button" aria-label="Reply options">&#8943;</button>
                    <div class="more-menu hidden">
                      <button type="button" data-edit-anon-reply="${m.id}:${r.id}">Edit Reply</button>
                      <button type="button" class="danger" data-del-anon-reply="${r.id}">Delete Reply</button>
                    </div>
                  </div>` : ""}
              </div>
            </div>`;
        }).join("");

        if (m.deleted_by_admin) {
          return `
            ${renderTombstoneCard("Anonymous message", m, m.topic)}
            ${repliesHtml ? `<div class="reply-list" style="margin-top:-6px; margin-bottom:10px;">${repliesHtml}</div>` : ""}`;
        }

        const claimToken = claims[String(m.id)] || "";
        const isMine = Boolean(claimToken);
        const authorBadge = isMine
          ? `<span class="badge badge-you">You</span> <span class="muted" style="font-size:0.8rem;">(${esc(m.alias)})</span>`
          : `<strong>${esc(m.alias)}</strong>`;
        const adminBtns = isAdminUser()
          ? `<button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="anonymous_message" data-admin-id="${m.id}" data-admin-label="Anonymous Message" data-has-title="1" data-title-label="Topic" data-body-label="Message" data-admin-title="${esc(m.topic)}" data-admin-body="${esc(m.message)}" type="button">Admin Edit</button>
             <button class="btn btn-terra-outline btn-sm" data-admin-del data-admin-type="anonymous_message" data-admin-id="${m.id}" data-admin-label="Anonymous message" type="button">Delete</button>`
          : "";
        const topRight = isMine
          ? `<div class="action-group">
               ${adminBtns}
               <div class="more-wrap">
                 <button class="more-btn" data-more-btn type="button" aria-label="Anonymous post options">&#8943;</button>
                 <div class="more-menu hidden">
                   <button type="button" data-edit-anon="${m.id}">Edit Message</button>
                   <button type="button" class="danger" data-del-anon="${m.id}">Delete Message</button>
                 </div>
               </div>
             </div>`
          : `<div class="action-group">
               ${adminBtns}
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
          <span class="author-chip"><span class="badge badge-terra">${esc(m.topic)}</span> ${isMine ? authorBadge : `${avatarCrest(m.alias, true)}${authorBadge}`} &bull; ${esc(m.created_at)}${m.edited_by_admin ? ` &bull; <em>Edited by Admin</em>` : ""}</span>
          ${topRight}
        </div>
        <div class="post-body">${esc(m.message)}</div>
        <div class="post-actions">${supportArea}</div>
        <div class="reply-list">
          ${repliesHtml}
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
    ${pendingMembershipBannerHtml()}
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
    wireAdminModerationButtons(feedRoot);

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
        const pre = clientCheckModeration(input.value);
        if (pre) {
          openSafetyShieldModal({ ...pre, retryEl: input });
          return;
        }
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
          handleActionError(err, input);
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
    const box = $("anon-msg");
    const pre = clientCheckModeration(box.value);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: box });
      return;
    }
    try {
      const res = await api("/api/anonymous", "POST", {
        topic: $("anon-topic-sel").value,
        message: box.value,
      });
      saveAnonClaim(res.message_item.id, res.claim_token);
      if (res.show_helpline_nudge) showHelplineNudge();
      showToast(`Shared anonymously as ${res.message_item.alias}.`);
      await loadApp();
    } catch (err) {
      handleActionError(err, box);
    }
  };
}

/* ---------------- PRIVATE REFLECTION & AI SPACE ---------------- */
function renderReflect() {
  const { reflections, checkins, personal_patterns, ai_mode, ai_status } = state.data;
  const isLiveAi = Boolean(ai_status?.configured || (ai_mode && ai_mode !== "offline_adaptive" && ai_mode !== "local_demo"));
  const aiName = ai_status?.label || "Live AI";
  const aiLabel = isLiveAi
    ? `MindSpace Reflection Companion (${aiName} · Non-Diagnostic)`
    : "MindSpace Reflection Companion (Offline Adaptive Mode · Configure Gemini/Groq API Key for Live AI)";
  const companionHeading = isLiveAi
    ? `MindSpace AI Companion (${aiName})`
    : "MindSpace Reflection Companion (Offline Adaptive · Non-Diagnostic)";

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
          ${isLiveAi ? "" : `<p class="tiny-note" style="margin-top:0;">Offline adaptive companion active—configure <code>GEMINI_API_KEY</code> or <code>GROQ_API_KEY</code> for live generative AI.</p>`}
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
    <div class="card circle-card-item clickable-card ${CIRCLE_TONES[c.name] || "tone-blue"} ${c.joined ? "is-joined" : ""}" data-card-circle="${esc(c.name)}" tabindex="0" role="button">
      <div class="circle-head-row">
        <span class="circle-icon-badge" aria-hidden="true">${CIRCLE_ICONS[c.name] || CIRCLE_ICONS["Study Groups"]}</span>
        <div style="flex:1; min-width:0;">
          <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:6px;">
            <h4 style="font-size:0.98rem; margin-bottom:2px;">${esc(c.name)}</h4>
            <span class="badge">${c.members_count}</span>
          </div>
        </div>
      </div>
      <p class="muted" style="font-size:0.84rem; margin-bottom:12px;">${esc(c.desc)}${c.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</p>
      <div class="action-group">
        <button class="btn ${c.joined ? "btn-outline" : "btn-primary"} btn-sm" data-join-circle="${esc(c.name)}" type="button">
          ${c.joined ? "Joined ✓" : "Join Circle"}
        </button>
        <button class="btn btn-ghost btn-sm" data-filter-circle="${esc(c.name)}" type="button">Posts</button>
        ${isAdminUser() && c.id ? `
          <button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="circle_meta" data-admin-id="${c.id}" data-admin-label="Interest Circle" data-has-title="1" data-title-label="Circle Name" data-body-label="Description" data-admin-title="${esc(c.name)}" data-admin-body="${esc(c.desc)}" type="button">Admin Edit</button>
          <button class="btn btn-outline btn-sm" style="color:#9E3B33; border-color:#E5B7B2;" data-admin-del data-admin-type="circle_meta" data-admin-id="${c.id}" data-admin-label="Interest Circle" type="button">Delete</button>
        ` : ""}
      </div>
    </div>`
    )
    .join("");

  const postsHtml = visiblePosts.length
    ? visiblePosts
        .map((p) => {
          const repliesHtml = (p.replies || [])
            .map((r) => {
              if (r.deleted_by_admin) return renderTombstoneReply("Circle comment", r);
              const rAdminBtns = isAdminUser()
                ? `<button type="button" class="btn btn-ghost btn-sm" style="padding:2px 7px; font-size:0.73rem;" data-admin-edit data-admin-type="circle_reply" data-admin-id="${r.id}" data-admin-label="Circle Comment" data-has-title="0" data-body-label="Comment" data-admin-body="${esc(r.body)}">Edit</button>
                   <button type="button" class="btn btn-ghost btn-sm" style="padding:2px 7px; font-size:0.73rem; color:#9E3B33;" data-admin-del data-admin-type="circle_reply" data-admin-id="${r.id}" data-admin-label="Circle comment">Delete</button>`
                : "";
              return `
            <div class="reply-item">
              <div class="reply-content"><strong>${r.is_mine ? "You" : esc(r.author_display)}:</strong> ${esc(r.body)}${r.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</div>
              <div class="action-group" style="gap:4px;">
                ${rAdminBtns}
                ${r.is_mine ? `
                  <div class="more-wrap">
                    <button class="more-btn" data-more-btn type="button" aria-label="Comment options">&#8943;</button>
                    <div class="more-menu hidden">
                      <button type="button" data-edit-circ-reply="${p.id}:${r.id}">Edit Comment</button>
                      <button type="button" class="danger" data-del-circ-reply="${r.id}">Delete Comment</button>
                    </div>
                  </div>` : ""}
              </div>
            </div>`;
            })
            .join("");

          if (p.deleted_by_admin) {
            return `
              ${renderTombstoneCard("Circle discussion", p, p.circle_name)}
              ${repliesHtml ? `<div class="reply-list" style="margin-top:-6px; margin-bottom:10px;">${repliesHtml}</div>` : ""}`;
          }

          const isMine = Boolean(p.is_mine);
          const authorLabel = isMine ? `<span class="badge badge-you">You</span>` : `<span class="author-chip">${avatarCrest(p.author_display)}<strong>${esc(p.author_display)}</strong></span>`;
          const adminBtns = isAdminUser()
            ? `<button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="circle_post" data-admin-id="${p.id}" data-admin-label="Circle Discussion" data-has-title="1" data-title-label="Topic" data-body-label="Message" data-admin-title="${esc(p.title)}" data-admin-body="${esc(p.body)}" type="button">Admin Edit</button>
               <button class="btn btn-terra-outline btn-sm" data-admin-del data-admin-type="circle_post" data-admin-id="${p.id}" data-admin-label="Circle discussion" type="button">Delete</button>`
            : "";
          const topRight = isMine
            ? `<div class="action-group">
                 ${adminBtns}
                 <div class="more-wrap">
                   <button class="more-btn" data-more-btn type="button" aria-label="Circle post options">&#8943;</button>
                   <div class="more-menu hidden">
                     <button type="button" data-edit-circle="${p.id}">Edit Post</button>
                     <button type="button" class="danger" data-del-circle="${p.id}">Delete Post</button>
                   </div>
                 </div>
               </div>`
            : `<div class="action-group">${adminBtns}<button class="btn btn-ghost btn-sm" data-creport="${p.id}" type="button">Report</button></div>`;
          const reactArea = isMine
            ? `<div class="own-stats"><span>Helpful: <strong>${p.support_count}</strong></span></div>`
            : `<button class="btn btn-soft btn-sm btn-react ${p.my_supported ? "reacted" : ""}" data-creact="${p.id}" type="button">
                 Helpful ${p.my_supported ? "&#10003;" : ""} (${p.support_count})
               </button>`;
          return `
      <article class="post-card ${isMine ? "is-mine" : ""}">
        <div class="post-meta">
          <span><span class="badge badge-terra">${esc(p.circle_name)}</span> &nbsp;${authorLabel} &bull; ${esc(p.created_at)}${p.edited_by_admin ? ` &bull; <em>Edited by Admin</em>` : ""}</span>
          ${topRight}
        </div>
        <div class="post-title">${esc(p.title)}</div>
        <div class="post-body">${esc(p.body)}</div>
        ${reactArea}
        <div class="reply-list">
          ${repliesHtml}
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
    ${pendingMembershipBannerHtml()}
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
  wireAdminModerationButtons($("view-circles"));

  $("view-circles").querySelectorAll("[data-card-circle]").forEach((card) => {
    const openCircle = () => {
      const cName = card.dataset.cardCircle;
      state.circleFilter = cName;
      renderCircles();
      $("view-circles")?.querySelector(".feed-list")?.scrollIntoView({ behavior: "smooth", block: "start" });
    };
    card.onclick = (e) => {
      if (e.target instanceof Element && e.target.closest("button, a, input, select")) return;
      openCircle();
    };
    card.onkeydown = (e) => {
      if ((e.key === "Enter" || e.key === " ") && !(e.target instanceof Element && e.target.closest("button, a"))) {
        e.preventDefault();
        openCircle();
      }
    };
  });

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
      try {
        const res = await api("/api/circles/toggle", "POST", { circle_name: circleName });
        showToast(res.joined ? `Joined ${res.circle_name}.` : `Left ${res.circle_name}.`);
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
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
    const title = $("circ-title").value;
    const body = $("circ-body").value;
    const pre = clientCheckModeration(`${title} ${body}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("circ-body") });
      return;
    }
    try {
      await api("/api/circles/posts", "POST", {
        circle_name: $("circ-sel").value,
        title,
        body,
      });
      showToast("Discussion posted.");
      await loadApp();
    } catch (err) {
      handleActionError(err, $("circ-body"));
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
      const pre = clientCheckModeration(input.value);
      if (pre) {
        openSafetyShieldModal({ ...pre, retryEl: input });
        return;
      }
      try {
        await api("/api/circles/reply", "POST", { post_id: Number(f.dataset.creply), body: input.value });
        await loadApp();
      } catch (err) {
        handleActionError(err, input);
      }
    };
  });

  $("view-circles").querySelectorAll("[data-creport]").forEach((b) => {
    b.onclick = async () => {
      try {
        const res = await api("/api/circles/report", "POST", { post_id: Number(b.dataset.creport) });
        showToast(res.message);
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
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
    .map((b) => {
      if (b.deleted_by_admin) return renderTombstoneCard("Buddy listing", b, "Buddy Space");
      const adminBtns = isAdminUser()
        ? `<div class="action-group" style="margin-top:8px;">
             <button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="buddy" data-admin-id="${b.id}" data-admin-label="Buddy Listing" data-has-title="1" data-title-label="Activity" data-has-extra="1" data-extra-label="When / Availability" data-body-label="Short Note" data-admin-title="${esc(b.activity)}" data-admin-extra="${esc(b.availability)}" data-admin-body="${esc(b.bio)}" type="button">Admin Edit</button>
             <button class="btn btn-terra-outline btn-sm" data-admin-del data-admin-type="buddy" data-admin-id="${b.id}" data-admin-label="Buddy listing" type="button">Delete</button>
           </div>`
        : "";
      return `
    <div class="card card-hover" style="border-top: 3px solid var(--honey);">
      <div class="post-meta">
        <span class="badge badge-honey">${esc(b.activity)}</span>
        <span>${esc(b.availability)}</span>
      </div>
      <div style="font-weight:700; font-size:1rem; margin-bottom:4px;">${b.is_mine ? '<span class="badge badge-you">You</span> ' : ""}${esc(b.alias)} ${b.is_mine ? '<span class="badge">Your Listing</span>' : ""}${b.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</div>
      <p class="muted" style="font-size:0.88rem;">${esc(b.bio)}</p>
      ${
        b.is_mine
          ? `<span class="tiny-note">Manage incoming requests in the right panel.</span>`
          : b.my_request_status
          ? `<button class="btn btn-outline btn-sm" style="background:var(--cocoa-deep); color:var(--ivory); border-color:var(--cocoa-deep);" data-withdraw-buddy="${b.id}" data-bact="${esc(b.activity)}" type="button">Request: ${esc(b.my_request_status)} &bull; Withdraw &#9662;</button>`
          : `<button class="btn btn-honey btn-sm" data-req-buddy="${b.id}" type="button">Send In-App Buddy Request</button>`
      }
      ${adminBtns}
    </div>`;
    })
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
    .map((ch) => {
      if (ch.deleted_by_admin) return renderTombstoneCard("Activity", ch, "Campus Activity");
      const adminBtns = isAdminUser()
        ? `<div class="action-group" style="margin-top:8px;">
             <button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="challenge" data-admin-id="${ch.id}" data-admin-label="Activity" data-has-title="1" data-title-label="Activity Title" data-has-extra="1" data-extra-label="Day & Time" data-body-label="Description" data-admin-title="${esc(ch.title)}" data-admin-extra="${esc(ch.when_text)}" data-admin-body="${esc(ch.description)}" type="button">Admin Edit</button>
             <button class="btn btn-terra-outline btn-sm" data-admin-del data-admin-type="challenge" data-admin-id="${ch.id}" data-admin-label="Activity" type="button">Delete</button>
           </div>`
        : "";
      return `
    <div class="card-linen">
      <div class="post-meta">
        <span class="badge">No Streaks • Optional</span>
        <span>${esc(ch.when_text)}</span>
      </div>
      <h4 style="margin-bottom:6px;">${esc(ch.title)}${ch.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</h4>
      <p class="muted" style="font-size:0.88rem;">${esc(ch.description)}</p>
      <div style="display:flex; justify-content:space-between; align-items:center;">
        <span class="muted" style="font-size:0.82rem;">${ch.participants_count} students interested</span>
        <button class="btn ${ch.joined ? "btn-outline" : "btn-primary"} btn-sm" data-join-ch="${ch.id}" type="button">
          ${ch.joined ? "Joined ✓" : "Join Activity"}
        </button>
      </div>
      ${adminBtns}
    </div>`;
    })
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

  const { campus_events } = state.data;
  const evCards = (campus_events || []).length
    ? (campus_events || [])
        .map(
          (ev) => `
      <div class="event-card">
        <div class="post-meta">
          <span class="badge badge-honey">${esc(ev.category)}</span>
          <span class="tiny-note" style="margin:0;">${esc(ev.event_date)}</span>
        </div>
        <h4 style="margin:6px 0 4px;">${esc(ev.title)}</h4>
        <div class="muted" style="font-size:0.81rem; margin-bottom:4px;">${esc(ev.location)}</div>
        <p class="muted" style="font-size:0.86rem;">${esc(ev.description)}</p>
        <button class="btn ${ev.my_rsvp ? "btn-primary" : "btn-soft"} btn-sm" data-rsvp-ev="${ev.id}" type="button">
          ${ev.my_rsvp ? "Going &#10003;" : "RSVP Going"} (${ev.rsvp_count || 0})
        </button>
      </div>`
        )
        .join("")
    : `<p class="muted">No official college events scheduled yet.</p>`;

  $("view-buddies").innerHTML = `
    ${pendingMembershipBannerHtml()}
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

        <h3 style="margin:26px 0 12px;">Official Campus Events</h3>
        <div class="grid-2">${evCards}</div>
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
      const topicEl = $("study-topic-input");
      const pre = clientCheckModeration(topicEl?.value || "");
      if (pre) {
        openSafetyShieldModal({ ...pre, retryEl: topicEl });
        return;
      }
      try {
        const mins = Number($("study-duration-sel").value || 25);
        await api("/api/study-room/join", "POST", {
          focus_topic: topicEl.value || "Quiet study / reading",
          duration_mins: mins,
        });
        state.studySeconds = mins * 60;
        showToast("You joined the Campus Quiet Study Room.");
        await loadApp();
      } catch (err) {
        handleActionError(err, topicEl);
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

  wireAdminModerationButtons($("view-buddies"));

  $("view-buddies").querySelectorAll("[data-bfilter]").forEach((b) => {
    b.onclick = () => {
      state.buddyFilter = b.dataset.bfilter;
      renderBuddies();
    };
  });

  $("view-buddies").querySelectorAll("[data-req-buddy]").forEach((b) => {
    b.onclick = async () => {
      try {
        await api("/api/buddies/request", "POST", { buddy_id: Number(b.dataset.reqBuddy) });
        showToast("In-app buddy request sent.");
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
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
      try {
        await api("/api/buddies/respond", "POST", {
          request_id: Number(b.dataset.respond),
          decision: b.dataset.dec,
        });
        showToast(`Request ${b.dataset.dec === "accept" ? "accepted" : "declined"}.`);
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("view-buddies").querySelectorAll("[data-join-ch]").forEach((b) => {
    b.onclick = async () => {
      try {
        await api("/api/challenges/toggle", "POST", { id: Number(b.dataset.joinCh) });
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("view-buddies").querySelectorAll("[data-rsvp-ev]").forEach((b) => {
    b.onclick = async () => {
      try {
        const res = await api("/api/events/rsvp", "POST", { event_id: Number(b.dataset.rsvpEv) });
        showToast(res.my_rsvp ? "RSVP saved for event." : "RSVP removed.");
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  $("buddy-create-form").onsubmit = async (e) => {
    e.preventDefault();
    const pre = clientCheckModeration(`${$("bd-avail").value} ${$("bd-bio").value}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("bd-bio") });
      return;
    }
    try {
      await api("/api/buddies/create", "POST", {
        activity: $("bd-act").value,
        availability: $("bd-avail").value,
        bio: $("bd-bio").value,
      });
      showToast("Buddy availability posted.");
      await loadApp();
    } catch (err) {
      handleActionError(err, $("bd-bio"));
    }
  };

  $("ch-create-form").onsubmit = async (e) => {
    e.preventDefault();
    const pre = clientCheckModeration(`${$("ch-title").value} ${$("ch-when").value} ${$("ch-desc").value}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("ch-desc") });
      return;
    }
    try {
      await api("/api/challenges/create", "POST", {
        title: $("ch-title").value,
        when_text: $("ch-when").value,
        description: $("ch-desc").value,
      });
      showToast("Campus activity added.");
      await loadApp();
    } catch (err) {
      handleActionError(err, $("ch-desc"));
    }
  };
}

/* ---------------- COUNSELLORS & URGENT SUPPORT ---------------- */
function renderSupport() {
  const { helplines, counsellors, bookings, campus_info } = state.data;

  const campusCareCard = campus_info
    ? `<div class="card-blue" style="margin-bottom:18px;">
         <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
           <div>
             <span class="badge badge-blue">Institution Care Desk</span>
             <h3 style="margin:6px 0 4px;">${esc(campus_info.name)} — On-Campus Support</h3>
             <p class="muted" style="margin:0; font-size:0.88rem;">
               <strong>Email:</strong> ${esc(campus_info.support_email || "Configured by college administration")} &bull;
               <strong>Hours:</strong> ${esc(campus_info.support_hours || "Mon-Fri 10:00 AM - 5:00 PM")} &bull;
               <strong>Office:</strong> ${esc(campus_info.support_location || "Student Wellness Office")}
             </p>
           </div>
           <span class="status-pill status-${esc(campus_info.status || "approved")}">${esc(String(campus_info.status || "approved").replaceAll("_", " "))}</span>
         </div>
       </div>`
    : "";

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
      <p class="muted" style="font-size:0.86rem; margin-bottom:${isAdminUser() && h.id ? "10px" : "0"};">${esc(h.note)}${h.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</p>
      ${isAdminUser() && h.id ? `
        <div class="action-group">
          <button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="helpline" data-admin-id="${h.id}" data-admin-label="Helpline" data-has-title="1" data-title-label="Helpline Name" data-has-extra="1" data-extra-label="Contact / Number" data-body-label="Note" data-admin-title="${esc(h.name)}" data-admin-extra="${esc(h.contact)}" data-admin-body="${esc(h.note)}" type="button">Admin Edit</button>
          <button class="btn btn-outline btn-sm" style="color:#9E3B33; border-color:#E5B7B2;" data-admin-del data-admin-type="helpline" data-admin-id="${h.id}" data-admin-label="Helpline" type="button">Delete</button>
        </div>
      ` : ""}
    </div>`
    )
    .join("");

  const counsellorCards = counsellors
    .map(
      (c) => `
    <div class="card card-hover">
      <span class="badge ${c.is_placeholder ? "badge-honey" : "badge-sage"}">${c.is_placeholder ? "Demo Placeholder — Not Real Staff" : "Campus Counsellor"}</span>
      <h4 style="margin-top:8px;">${esc(c.name)}</h4>
      <p class="muted" style="font-size:0.86rem; margin-bottom:6px;">${esc(c.role)}</p>
      <p class="muted" style="font-size:0.86rem;"><strong>Focus:</strong> ${esc(c.focus)}${c.edited_by_admin ? ` <span class="tiny-note">(Edited by Admin)</span>` : ""}</p>
      <form class="stack" data-book-counsellor="${esc(c.name)}">
        <select required>${(c.slots || []).map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("")}</select>
        <input type="text" placeholder="Optional note (demo only)" maxlength="240" />
        <button class="btn btn-soft btn-sm" type="submit">Save Demo Appointment Request</button>
      </form>
      ${isAdminUser() && c.id ? `
        <div class="action-group" style="margin-top:10px;">
          <button class="btn btn-outline btn-sm" data-admin-edit data-admin-type="counsellor" data-admin-id="${c.id}" data-admin-label="Counsellor Slot" data-has-title="1" data-title-label="Counsellor Name" data-has-extra="1" data-extra-label="Slots (comma-separated)" data-body-label="Focus Areas" data-admin-title="${esc(c.name)}" data-admin-extra="${esc((c.slots || []).join(", "))}" data-admin-body="${esc(c.focus)}" type="button">Admin Edit</button>
          <button class="btn btn-outline btn-sm" style="color:#9E3B33; border-color:#E5B7B2;" data-admin-del data-admin-type="counsellor" data-admin-id="${c.id}" data-admin-label="Counsellor Slot" type="button">Delete</button>
        </div>
      ` : ""}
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
    ${campusCareCard}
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
  wireAdminModerationButtons($("view-support"));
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

/* ---------------- ANNOUNCEMENTS PAGE ---------------- */
function renderAnnouncements() {
  const { campus_announcements, campus_info, user } = state.data;
  const anns = campus_announcements || [];
  const filter = state.annFilter || "all";
  const filtered = anns.filter((a) => {
    if (filter === "unread") return !a.is_read;
    if (filter === "pinned") return Boolean(a.is_pinned);
    if (filter === "priority") return a.priority === "Urgent" || a.priority === "Important";
    return true;
  });

  $("view-announcements").innerHTML = `
    <div class="page-hero-scene tone-blue">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;">
        <div>
          <span class="eyebrow eyebrow-sage">Official Notices</span>
          <h2 style="margin-bottom:4px;">College &amp; Platform Announcements</h2>
          <p class="muted" style="margin:0;">Scoped to <strong>${esc(campus_info?.name || user.campus_name)}</strong> plus official platform-wide notices.</p>
        </div>
        <button id="ann-page-mark-all" class="btn btn-outline btn-sm" type="button">Mark All as Read</button>
      </div>
    </div>

    <div class="chip-select" style="margin-bottom:16px;">
      ${[
        ["all", `All (${anns.length})`],
        ["unread", `Unread (${anns.filter((a) => !a.is_read).length})`],
        ["pinned", `Pinned (${anns.filter((a) => a.is_pinned).length})`],
        ["priority", "Urgent & Important"],
      ]
        .map(([k, lbl]) => `<button type="button" class="chip-toggle ${filter === k ? "selected" : ""}" data-ann-filter="${k}">${lbl}</button>`)
        .join("")}
    </div>

    <div class="stack">
      ${
        filtered.length
          ? filtered
              .map(
                (a) => `
              <article class="ann-card ${a.priority === "Urgent" ? "ann-urgent" : a.priority === "Important" ? "ann-important" : ""}" data-open-ann="${a.id}" tabindex="0" role="button">
                <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:6px;">
                  <div class="action-group" style="gap:5px;">
                    ${!a.is_read ? `<span class="ann-unread-dot" title="Unread"></span><span class="badge badge-terra">Unread</span>` : `<span class="badge">Read</span>`}
                    ${a.is_pinned ? `<span class="badge badge-terra">Pinned</span>` : ""}
                    ${a.priority && a.priority !== "Normal" ? `<span class="badge ${a.priority === "Urgent" ? "badge-warn" : "badge-honey"}">${esc(a.priority)}</span>` : ""}
                    ${a.is_platform_wide ? `<span class="badge badge-lavender">Platform-Wide</span>` : ""}
                    <span class="badge badge-blue">${esc(a.category || "Announcement")}</span>
                  </div>
                  <span class="tiny-note" style="margin:0;">${esc(a.campus_name || "Campus")} &bull; ${esc(a.created_at)}</span>
                </div>
                <h4 style="margin:0 0 4px;">${esc(a.title)}</h4>
                <p class="muted" style="margin:0; font-size:0.88rem;">${esc(a.body)}</p>
              </article>`
              )
              .join("")
          : `<div class="card"><p class="muted" style="margin:0;">No announcements match this filter.</p></div>`
      }
    </div>
  `;

  $("view-announcements").querySelectorAll("[data-ann-filter]").forEach((b) => {
    b.onclick = () => {
      state.annFilter = b.dataset.annFilter;
      renderAnnouncements();
    };
  });
  $("view-announcements").querySelectorAll("[data-open-ann]").forEach((card) => {
    card.onclick = () => {
      const aid = Number(card.dataset.openAnn);
      const ann = anns.find((x) => Number(x.id) === aid);
      openAnnouncementModal(ann);
    };
  });
  $("ann-page-mark-all").onclick = async () => {
    await api("/api/announcements/read", "POST", { mark_all: true });
    showToast("All announcements marked as read.");
    await loadApp();
  };
}

/* ---------------- FEEDBACK & SUGGESTIONS ---------------- */
const FEEDBACK_CATEGORIES = [
  "Bug Report",
  "Feature Request",
  "General Feedback",
  "UI/UX Improvement",
  "Privacy & Security Concern",
  "Complaint",
  "Suggestion",
  "Other",
];

function renderFeedback() {
  const { user, feedback_items, campus_info } = state.data;
  const items = feedback_items || [];
  const isPlatformAdmin = user.role === "platform_admin";
  const isCollegeAdmin = user.role === "college_admin";

  const recipientOptions = isCollegeAdmin
    ? `<option value="platform_admin">Platform Administrator (MindSpace Governance)</option>`
    : `<option value="college_admin">College Administrator (${esc(campus_info?.name || user.campus_name || "My Campus")})</option>
       <option value="platform_admin">Platform Administrator (MindSpace Governance)</option>`;

  let fbAttachmentName = "";
  let fbAttachmentData = "";

  $("view-feedback").innerHTML = `
    <div class="page-hero-scene tone-lavender">
      <span class="eyebrow eyebrow-lavender">Direct Governance &amp; Support</span>
      <h2 style="margin-bottom:4px;">Feedback &amp; Suggestions</h2>
      <p class="muted" style="margin:0;">Send bug reports, feature ideas, or concerns directly to ${isCollegeAdmin ? "the Platform Administrator" : "your College Administrator or Platform Administrator"} and track their progress.</p>
    </div>

    <div class="split-main">
      <div class="card">
        <h3>${isPlatformAdmin ? "Platform Feedback Overview" : "Submit Feedback or Suggestion"}</h3>
        ${
          isPlatformAdmin
            ? `<p class="muted">As Platform Administrator, review incoming feedback from College Administrators and students in the <button class="text-link-btn" data-goto="platform-admin" type="button">Platform Admin Console &rarr;</button></p>`
            : `<form id="feedback-form" class="stack">
                <div class="field">
                  <label for="fb-recipient">Send To (Role-Scoped Destination)</label>
                  <select id="fb-recipient" required>${recipientOptions}</select>
                </div>
                <div class="field">
                  <label>Categories (select one or more)</label>
                  <div id="fb-categories" class="chip-select">
                    ${FEEDBACK_CATEGORIES.map((c, idx) => `<button type="button" class="chip-toggle ${idx === 2 ? "selected" : ""}" data-fb-cat="${esc(c)}">${esc(c)}</button>`).join("")}
                  </div>
                </div>
                <div class="row-2">
                  <div class="field">
                    <label for="fb-priority">Priority</label>
                    <select id="fb-priority">
                      <option value="Low">Low</option>
                      <option value="Normal" selected>Normal</option>
                      <option value="High">High</option>
                      <option value="Urgent">Urgent</option>
                    </select>
                  </div>
                  <div class="field">
                    <label for="fb-attachment">Optional Attachment (PNG/JPG/TXT &lt; 100 KB)</label>
                    <input id="fb-attachment" type="file" accept="image/png,image/jpeg,image/webp,text/plain" />
                  </div>
                </div>
                <div class="field">
                  <label for="fb-subject">Short Subject</label>
                  <input id="fb-subject" type="text" maxlength="140" placeholder="e.g., Add dark mode shortcut or report display bug" required />
                </div>
                <div class="field">
                  <label for="fb-desc">Detailed Description</label>
                  <textarea id="fb-desc" rows="4" maxlength="2000" placeholder="Describe what happened, what you suggest, or how we can help..." required></textarea>
                </div>
                <button id="fb-submit-btn" class="btn btn-primary" type="submit">Submit Feedback</button>
              </form>`
        }
      </div>

      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:12px;">
          <h3 style="margin:0;">My Submitted Feedback</h3>
          <span class="badge">${items.length}</span>
        </div>
        <div class="stack">
          ${
            items.length
              ? items
                  .map(
                    (f) => `
                  <div class="timeline-item" style="flex-direction:column; align-items:stretch; gap:6px;">
                    <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
                      <strong>${esc(f.feedback_uid)} &bull; ${esc(f.subject)}</strong>
                      <span class="fb-status-pill ${f.status === "Resolved" ? "resolved" : f.status === "Rejected" ? "rejected" : ""}">${esc(f.status)}</span>
                    </div>
                    <div class="action-group" style="gap:4px;">
                      <span class="badge badge-blue">To: ${f.recipient_type === "platform_admin" ? "Platform Admin" : "College Admin"}</span>
                      <span class="badge ${f.priority === "Urgent" ? "badge-warn" : f.priority === "High" ? "badge-honey" : ""}">${esc(f.priority)}</span>
                      ${(f.categories || []).map((c) => `<span class="badge">${esc(c)}</span>`).join("")}
                    </div>
                    <p class="muted" style="margin:0; font-size:0.86rem;">${esc(f.description)}</p>
                    ${
                      f.admin_response
                        ? `<div class="info-pill-box" style="margin-top:4px;"><strong>Admin Response (${esc(f.responded_by_name || "Admin")}):</strong> ${esc(f.admin_response)}</div>`
                        : ""
                    }
                    <span class="tiny-note" style="margin:0;">Submitted: ${esc(f.created_at)} &bull; Last updated: ${esc(f.updated_at)}</span>
                  </div>`
                  )
                  .join("")
              : `<p class="muted" style="margin:0;">You have not submitted any feedback yet.</p>`
          }
        </div>
      </div>
    </div>
  `;

  $("fb-categories")?.querySelectorAll(".chip-toggle").forEach((b) => {
    b.onclick = () => b.classList.toggle("selected");
  });
  $("fb-attachment")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) {
      fbAttachmentName = "";
      fbAttachmentData = "";
      return;
    }
    if (file.size > 100 * 1024) {
      showToast("Attachment must be under 100 KB.");
      e.target.value = "";
      return;
    }
    fbAttachmentName = file.name;
    const reader = new FileReader();
    reader.onload = () => {
      fbAttachmentData = String(reader.result || "");
    };
    reader.readAsDataURL(file);
  });

  $("feedback-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const cats = [...$("fb-categories").querySelectorAll(".chip-toggle.selected")].map((b) => b.dataset.fbCat);
    const subject = $("fb-subject").value.trim();
    const description = $("fb-desc").value.trim();
    const pre = clientCheckModeration(`${subject} ${description}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("fb-desc") });
      return;
    }
    try {
      const res = await api("/api/feedback", "POST", {
        recipient_type: $("fb-recipient").value,
        categories: cats.length ? cats : ["General Feedback"],
        priority: $("fb-priority").value,
        subject,
        description,
        attachment_name: fbAttachmentName,
        attachment_data: fbAttachmentData,
      });
      showToast(`Feedback ${res.feedback.feedback_uid} submitted!`);
      await loadApp();
    } catch (err) {
      handleActionError(err, $("fb-desc"));
    }
  });
}

/* ---------------- PRIVACY & SETTINGS (INSTAGRAM-INSPIRED) ---------------- */
function renderSettings() {
  const { user, user_preferences, active_sessions, login_activity, blocked_authors, circles, campuses } = state.data;
  const prefs = user_preferences || {};
  const sec = state.settingsSection || "account";
  const userInterests = new Set(
    (user.interests || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean)
  );

  const navItems = [
    ["account", "Account Centre", "Personal info, email, data & deletion"],
    ["appearance", "Appearance", "Themes, accents, font size & density"],
    ["privacy", "Privacy Controls", "Visibility, interactions & blocked list"],
    ["security", "Security", "Password, sessions & login activity"],
    ["notifications", "Notifications", "Email, announcements & alerts"],
    ["additional", "Additional Settings", "Language, accessibility & About"],
  ];

  const renderToggleRow = (id, title, desc, checked, disabled = false) => `
    <div class="settings-row">
      <div class="settings-row-copy">
        <strong>${title}</strong>
        <span>${desc}</span>
      </div>
      <label class="toggle-switch">
        <input id="${id}" type="checkbox" ${checked ? "checked" : ""} ${disabled ? "disabled" : ""} />
        <span class="toggle-slider"></span>
      </label>
    </div>`;

  let panelHtml = "";
  if (sec === "account") {
    panelHtml = `
      <h3 style="margin-bottom:4px;">Account Centre</h3>
      <p class="muted" style="margin-bottom:16px;">Manage your personal profile, verified email, campus membership, and personal data controls.</p>
      <div class="timeline-item" style="margin-bottom:14px; flex-wrap:wrap; gap:8px;">
        <div>
          <strong>@${esc(user.username)}</strong> &bull; <span class="muted">${esc(user.email || "Demo session")}</span>
        </div>
        <div class="action-group">
          <span class="badge ${user.email_verified ? "badge-sage" : "badge-warn"}">${user.email_verified ? "Email Verified" : "Unverified"}</span>
          <span class="status-pill status-${esc(user.verification_status || "verified")}">${esc(String(user.verification_status || "verified").replaceAll("_", " "))}</span>
        </div>
      </div>
      <form id="settings-form" class="stack">
        <div class="row-2">
          <div class="field">
            <label for="set-fullname">Full Name</label>
            <input id="set-fullname" type="text" value="${esc(user.full_name || user.display_name || "")}" maxlength="60" placeholder="Your full name" />
          </div>
          <div class="field">
            <label for="set-display">Display Nickname</label>
            <input id="set-display" type="text" value="${esc(user.display_name)}" required maxlength="32" />
          </div>
        </div>
        <div class="row-2">
          <div class="field">
            <label for="set-phone">Phone Number (optional)</label>
            <input id="set-phone" type="tel" value="${esc(user.phone || "")}" maxlength="24" placeholder="+91 ..." />
          </div>
          <div class="field">
            <label for="set-campus">Active Campus Space</label>
            <select id="set-campus" ${user.role === "college_admin" ? "disabled" : ""}>
              ${(campuses || []).map((c) => `<option value="${c.id}" ${Number(c.id) === Number(user.campus_id) ? "selected" : ""}>${esc(c.name)}${c.city ? ` (${esc(c.city)})` : ""}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="field">
          <label for="set-bio">Short Bio</label>
          <textarea id="set-bio" rows="2" maxlength="240" placeholder="Share your year, major, or calm campus interests...">${esc(user.bio || "")}</textarea>
        </div>
        <div class="field">
          <label>Interests</label>
          <div id="set-interests" class="chip-select">
            ${circles.map((c) => `<button type="button" class="chip-toggle ${userInterests.has(c.name) ? "selected" : ""}" data-int="${esc(c.name)}">${esc(c.name)}</button>`).join("")}
          </div>
        </div>
        ${renderToggleRow("set-nick", "Use nickname publicly in Campus Community", "Hide your handle and show your chosen nickname.", user.use_nickname)}
        ${renderToggleRow("set-priv", "Keep reflections & mood check-ins private", "Private entries never appear in campus feeds or admin consoles.", user.private_reflections)}
        ${renderToggleRow("set-popup", "Show mood check-in prompt on open", "Gentle daily mood check-in when opening MindSpace.", user.mood_popup_enabled)}
        <button class="btn btn-primary" type="submit">Save Personal Information</button>
      </form>
      <hr style="margin:20px 0; border:0; border-top:1px solid var(--border);" />
      <h4 style="margin-bottom:10px;">Data &amp; Account Management</h4>
      <div class="action-group">
        <button id="export-data-btn" class="btn btn-outline" type="button">Download My Personal Data (Password Required)</button>
        <button id="clear-history-btn" class="btn btn-terra-outline" type="button">Clear Mood &amp; Reflection History</button>
        <button id="delete-account-btn" class="btn btn-danger" type="button">Delete Account (Password Required)</button>
      </div>`;
  } else if (sec === "appearance") {
    const accents = [
      ["terracotta", "#94442C", "Terracotta"],
      ["sage", "#536E4D", "Sage"],
      ["lavender", "#6A5187", "Lavender"],
      ["ocean", "#38688C", "Ocean"],
      ["amber", "#A86A1F", "Amber"],
    ];
    panelHtml = `
      <h3 style="margin-bottom:4px;">Appearance &amp; Personalization</h3>
      <p class="muted" style="margin-bottom:16px;">Choose your theme, accent colour, typography size, and layout density. Changes save to your account.</p>
      <form id="pref-appearance-form" class="stack">
        <div class="row-2">
          <div class="field">
            <label for="pref-theme">Theme Mode</label>
            <select id="pref-theme">
              <option value="light" ${prefs.theme === "light" ? "selected" : ""}>Light Theme</option>
              <option value="dark" ${prefs.theme === "dark" ? "selected" : ""}>Dark Theme</option>
              <option value="system" ${prefs.theme === "system" ? "selected" : ""}>System Default</option>
            </select>
          </div>
          <div class="field">
            <label for="pref-font">Font Size</label>
            <select id="pref-font">
              <option value="small" ${prefs.font_size === "small" ? "selected" : ""}>Small (Compact)</option>
              <option value="medium" ${prefs.font_size === "medium" ? "selected" : ""}>Medium (Default)</option>
              <option value="large" ${prefs.font_size === "large" ? "selected" : ""}>Large (Comfortable Reading)</option>
            </select>
          </div>
        </div>
        <div class="row-2">
          <div class="field">
            <label for="pref-density">Layout Density</label>
            <select id="pref-density">
              <option value="comfortable" ${prefs.layout_density === "comfortable" ? "selected" : ""}>Comfortable</option>
              <option value="compact" ${prefs.layout_density === "compact" ? "selected" : ""}>Compact</option>
            </select>
          </div>
          <div class="field">
            <label>Custom Accent Colour</label>
            <div id="pref-accents" class="accent-swatches" style="margin-top:4px;">
              ${accents.map(([k, hex, lbl]) => `<button type="button" class="accent-swatch ${(prefs.accent_color || "terracotta") === k ? "active" : ""}" data-accent-pick="${k}" title="${lbl}" style="background:${hex};"></button>`).join("")}
            </div>
          </div>
        </div>
        <div class="theme-preview-box">
          <span class="badge badge-terra">Live Theme Preview</span>
          <p class="muted" style="margin:8px 0 0; font-size:0.86rem;">This preview updates immediately as you pick a theme, accent colour, font size, or density.</p>
        </div>
        <button class="btn btn-primary" type="submit">Save Appearance Preferences</button>
      </form>`;
  } else if (sec === "privacy") {
    panelHtml = `
      <h3 style="margin-bottom:4px;">Privacy Controls</h3>
      <p class="muted" style="margin-bottom:16px;">Control who can see your profile, buddy listings, online status, and interact with you.</p>
      <form id="pref-privacy-form" class="stack">
        <div class="row-2">
          <div class="field">
            <label for="pref-acc-vis">Account Visibility</label>
            <select id="pref-acc-vis">
              <option value="campus" ${prefs.account_visibility === "campus" ? "selected" : ""}>My Verified Campus</option>
              <option value="connections" ${prefs.account_visibility === "connections" ? "selected" : ""}>Buddy Connections Only</option>
              <option value="private" ${prefs.account_visibility === "private" ? "selected" : ""}>Private (Hidden from Buddy Directory)</option>
            </select>
          </div>
          <div class="field">
            <label for="pref-inter">Who Can Send Buddy Requests</label>
            <select id="pref-inter">
              <option value="campus" ${prefs.allow_interactions_from === "campus" ? "selected" : ""}>Everyone in My Campus</option>
              <option value="buddies" ${prefs.allow_interactions_from === "buddies" ? "selected" : ""}>Existing Connections Only</option>
              <option value="nobody" ${prefs.allow_interactions_from === "nobody" ? "selected" : ""}>Nobody (Block New Requests)</option>
            </select>
          </div>
        </div>
        ${renderToggleRow("pref-online", "Online Status Visibility", "Show when you are active in Quiet Study Rooms.", prefs.online_status_visible)}
        ${renderToggleRow("pref-act-vis", "Activity Visibility", "Allow campus peers to see your joined circles & challenges.", prefs.activity_visibility)}
        ${renderToggleRow("pref-notif-priv", "Notification Privacy", "Hide message previews inside notification popovers.", prefs.notification_privacy)}
        ${renderToggleRow("pref-prof-share", "Profile Information Sharing", "Allow campus directory cards to display your interests.", prefs.profile_sharing_enabled)}
        <button class="btn btn-primary" type="submit">Save Privacy Controls</button>
      </form>
      <hr style="margin:20px 0; border:0; border-top:1px solid var(--border);" />
      <h4 style="margin-bottom:8px;">Blocked Display Names</h4>
      ${
        blocked_authors.length
          ? blocked_authors.map((ba) => `<div class="timeline-item" style="margin-bottom:8px;"><span>${esc(ba)}</span><button class="btn btn-outline btn-sm" data-unblock="${esc(ba)}" type="button">Unblock</button></div>`).join("")
          : `<p class="muted" style="margin:0;">You have not blocked any users.</p>`
      }`;
  } else if (sec === "security") {
    panelHtml = `
      <h3 style="margin-bottom:4px;">Password &amp; Security</h3>
      <p class="muted" style="margin-bottom:16px;">Manage your password, inspect active sessions, and review recent login activity.</p>
      <div class="settings-row">
        <div class="settings-row-copy">
          <strong>Email Verification Status</strong>
          <span>${esc(user.email || "Demo Account")}</span>
        </div>
        <span class="badge ${user.email_verified ? "badge-sage" : "badge-warn"}">${user.email_verified ? "Verified" : "Unverified"}</span>
      </div>
      <form id="change-pwd-form" class="card-blue stack" style="margin:14px 0;">
        <h4 style="margin:0;">Change Password</h4>
        <div class="field"><label for="cp-current">Current Password</label><input id="cp-current" type="password" required /></div>
        <div class="row-2">
          <div class="field">
            <label for="cp-new">New Password (4+ chars)</label>
            <input id="cp-new" type="password" minlength="4" required />
            <div class="pwd-strength-wrap"><div class="pwd-strength-bar"><span id="cp-pwd-fill"></span></div><span id="cp-pwd-label" class="tiny-note" style="margin:0;"></span></div>
          </div>
          <div class="field"><label for="cp-confirm">Confirm New Password</label><input id="cp-confirm" type="password" minlength="4" required /></div>
        </div>
        <label class="check-row"><input id="cp-logout-others" type="checkbox" checked /><span>Sign out of all other active devices after changing password</span></label>
        <button class="btn btn-primary btn-sm" type="submit">Update Password</button>
      </form>
      <div class="card-sage stack" style="margin:14px 0;">
        <h4 style="margin:0;">Change Email Address</h4>
        <p class="tiny-note" style="margin:0;">Requires your current password and OTP verification sent to your new email. Current email stays active until verified.</p>
        <form id="change-email-req-form" class="stack">
          <div class="row-2">
            <div class="field"><label for="ce-pwd">Current Password</label><input id="ce-pwd" type="password" required /></div>
            <div class="field"><label for="ce-new-email">New Email Address</label><input id="ce-new-email" type="email" required placeholder="new@email.com" /></div>
          </div>
          <button class="btn btn-outline btn-sm" type="submit">Send Verification Code to New Email</button>
        </form>
        <form id="change-email-verify-form" class="stack hidden">
          <div class="field"><label for="ce-otp">6-Digit Code Sent to New Email</label><input id="ce-otp" type="text" inputmode="numeric" maxlength="6" required placeholder="Enter 6-digit code" /></div>
          <button class="btn btn-primary btn-sm" type="submit">Verify &amp; Update Email</button>
        </form>
      </div>
      <div style="display:flex; justify-content:space-between; align-items:center; margin:16px 0 8px;">
        <h4 style="margin:0;">Active Sessions (${(active_sessions || []).length})</h4>
        <button id="logout-others-btn" class="btn btn-outline btn-sm" type="button">Log Out Other Devices</button>
      </div>
      <div class="stack" style="margin-bottom:16px;">
        ${(active_sessions || []).map((s) => `<div class="timeline-item"><span><strong>${esc(s.device_label || "Web Browser")}</strong> ${s.is_current ? `<span class="badge badge-sage">This Device</span>` : ""}</span><span class="tiny-note" style="margin:0;">${esc(s.created_at)}</span></div>`).join("") || `<p class="muted">No active sessions.</p>`}
      </div>
      <h4 style="margin-bottom:8px;">Recent Security &amp; Login Activity</h4>
      <div class="stack">
        ${(login_activity || []).map((a) => `<div class="timeline-item"><span><strong>${esc(a.event_type.replaceAll("_", " "))}</strong> &bull; ${esc(a.device_label)}</span><span class="tiny-note" style="margin:0;">${esc(a.created_at)}</span></div>`).join("") || `<p class="muted" style="margin:0;">No recent security events recorded.</p>`}
      </div>`;
  } else if (sec === "notifications") {
    panelHtml = `
      <h3 style="margin-bottom:4px;">Notification Preferences</h3>
      <p class="muted" style="margin-bottom:16px;">Choose which updates you want to receive. Critical security alerts remain enabled to protect your account.</p>
      <form id="pref-notif-form" class="stack">
        ${renderToggleRow("pn-email", "Email Notifications", "Receive account & important update emails.", prefs.notif_email)}
        ${renderToggleRow("pn-inapp", "In-App Notifications", "Show notification bell updates inside MindSpace.", prefs.notif_in_app)}
        ${renderToggleRow("pn-college-ann", "College Announcements", "Alerts when your College Admin posts notices.", prefs.notif_college_announcements)}
        ${renderToggleRow("pn-plat-ann", "Platform Announcements", "Platform-wide governance & maintenance notices.", prefs.notif_platform_announcements)}
        ${renderToggleRow("pn-feedback", "Feedback Responses", "Updates when an admin responds to your feedback.", prefs.notif_feedback_responses)}
        ${renderToggleRow("pn-community", "Community Activity", "Replies on your campus posts and buddy requests.", prefs.notif_community_activity)}
        ${renderToggleRow("pn-security", "Security Alerts (Required)", "Login and password change alerts cannot be disabled.", true, true)}
        <button class="btn btn-primary" type="submit">Save Notification Preferences</button>
      </form>`;
  } else {
    panelHtml = `
      <h3 style="margin-bottom:4px;">Additional Settings</h3>
      <p class="muted" style="margin-bottom:16px;">Accessibility, language, bandwidth, and platform information.</p>
      <form id="pref-add-form" class="stack">
        <div class="field">
          <label for="pa-lang">Language Preference</label>
          <select id="pa-lang">
            ${["English", "Hindi", "Marathi", "Tamil", "Bengali"].map((l) => `<option value="${l}" ${prefs.language === l ? "selected" : ""}>${l}</option>`).join("")}
          </select>
        </div>
        ${renderToggleRow("pa-motion", "Reduced Motion", "Minimize transitions and animated visual effects.", prefs.reduced_motion)}
        ${renderToggleRow("pa-contrast", "High Contrast Text", "Increase border and muted text contrast for readability.", prefs.high_contrast)}
        ${renderToggleRow("pa-datasaver", "Data & Storage Saver", "Low-bandwidth mode with lighter sound and animations.", prefs.data_saver)}
        <button class="btn btn-primary" type="submit">Save Accessibility &amp; Language</button>
      </form>
      <div class="card-sage" style="margin-top:16px;">
        <h4>About MindSpace</h4>
        <p class="muted" style="margin:0; font-size:0.86rem;">Built by <strong>THE QUIET COLLECTIVE (Abhijeet Raj)</strong> &bull; Campus-isolated student wellbeing, peer support, and transparent governance.</p>
      </div>`;
  }

  $("view-settings").innerHTML = `
    <div class="settings-search-wrap">
      <div class="settings-search-bar">
        <input id="settings-search-input" type="search" placeholder="Search settings (e.g., dark theme, password, privacy, notifications, delete account)..." value="${esc(state.settingsSearch || "")}" autocomplete="off" aria-label="Search Privacy and Settings" />
        <button id="settings-search-clear" class="btn btn-outline btn-sm ${state.settingsSearch ? "" : "hidden"}" type="button">Clear</button>
      </div>
      <div id="settings-search-results" class="settings-search-results hidden"></div>
    </div>
    <div class="settings-shell">
      <nav class="settings-nav-rail" aria-label="Settings Categories">
        ${navItems.map(([k, title, sub]) => `<button type="button" class="settings-nav-item ${sec === k ? "active" : ""}" data-set-sec="${k}"><div><div style="font-size:0.92rem;">${title}</div><div class="tiny-note" style="margin:0;">${sub}</div></div></button>`).join("")}
      </nav>
      <div class="settings-panel">${panelHtml}</div>
    </div>
  `;

  const SETTINGS_INDEX = [
    { sec: "account", target: "set-display", label: "Display Name / Nickname", cat: "Account Centre", kw: "name profile nickname identity" },
    { sec: "account", target: "set-campus", label: "Active Campus Space", cat: "Account Centre", kw: "college university campus switch" },
    { sec: "account", target: "set-interests", label: "Interests", cat: "Account Centre", kw: "circles hobbies topics" },
    { sec: "account", target: "export-data-btn", label: "Download My Personal Data (JSON)", cat: "Account Centre", kw: "export download json privacy data" },
    { sec: "account", target: "delete-account-btn", label: "Delete Account", cat: "Account Centre", kw: "remove delete close account permanently" },
    { sec: "appearance", target: "pref-theme", label: "Theme Mode (Light / Dark / System)", cat: "Appearance", kw: "dark mode light theme system appearance" },
    { sec: "appearance", target: "pref-accents", label: "Custom Accent Colour", cat: "Appearance", kw: "color accent terracotta sage lavender ocean amber" },
    { sec: "appearance", target: "pref-font", label: "Font Size", cat: "Appearance", kw: "text size small medium large" },
    { sec: "appearance", target: "pref-density", label: "Layout Density", cat: "Appearance", kw: "comfortable compact spacing" },
    { sec: "privacy", target: "pref-acc-vis", label: "Account & Profile Visibility", cat: "Privacy Controls", kw: "public private campus connections buddy visibility" },
    { sec: "privacy", target: "pref-inter", label: "Who Can Send Buddy Requests", cat: "Privacy Controls", kw: "interactions requests block allow" },
    { sec: "privacy", target: "pref-online", label: "Online Status Visibility", cat: "Privacy Controls", kw: "active online study room status" },
    { sec: "privacy", target: "pref-act-vis", label: "Activity Visibility", cat: "Privacy Controls", kw: "circles challenges activity" },
    { sec: "privacy", target: "pref-notif-priv", label: "Notification Privacy", cat: "Privacy Controls", kw: "hide preview lock screen" },
    { sec: "security", target: "cp-current", label: "Change Password", cat: "Security", kw: "password update reset security" },
    { sec: "security", target: "logout-others-btn", label: "Active Sessions & Log Out Other Devices", cat: "Security", kw: "sessions devices sign out logout" },
    { sec: "notifications", target: "pn-email", label: "Email & In-App Notifications", cat: "Notifications", kw: "email bell alerts announcements feedback" },
    { sec: "notifications", target: "pn-college-ann", label: "College & Platform Announcements", cat: "Notifications", kw: "notices campus updates" },
    { sec: "notifications", target: "pn-security", label: "Security Alerts", cat: "Notifications", kw: "security alerts login" },
    { sec: "additional", target: "pa-lang", label: "Language Preference", cat: "Additional Settings", kw: "language english hindi" },
    { sec: "additional", target: "pa-motion", label: "Reduced Motion & High Contrast", cat: "Additional Settings", kw: "accessibility animations contrast" },
    { sec: "additional", target: "pa-datasaver", label: "Data & Storage Saver", cat: "Additional Settings", kw: "low bandwidth wifi data" },
  ];

  const renderSearchResults = (query) => {
    const q = String(query || "").trim().toLowerCase();
    state.settingsSearch = query;
    const resBox = $("settings-search-results");
    $("settings-search-clear")?.classList.toggle("hidden", !q);
    if (!q) {
      resBox?.classList.add("hidden");
      return;
    }
    const tokens = q.split(/\s+/).filter(Boolean);
    const matches = SETTINGS_INDEX.filter((item) => {
      const hay = `${item.label} ${item.cat} ${item.kw}`.toLowerCase();
      return tokens.every((t) => hay.includes(t));
    });
    resBox.classList.remove("hidden");
    resBox.innerHTML = matches.length
      ? matches
          .map(
            (m) => `
            <button type="button" class="settings-search-hit" data-hit-sec="${m.sec}" data-hit-target="${m.target}">
              <strong>${esc(m.label)}</strong>
              <span class="badge">${esc(m.cat)}</span>
            </button>`
          )
          .join("")
      : `<div class="muted" style="padding:10px 12px; font-size:0.86rem;">No matching settings found for &ldquo;${esc(query)}&rdquo;. Try &ldquo;dark theme&rdquo;, &ldquo;password&rdquo;, &ldquo;privacy&rdquo;, or &ldquo;delete&rdquo;.</div>`;

    resBox.querySelectorAll("[data-hit-sec]").forEach((btn) => {
      btn.onclick = () => {
        state.settingsSection = btn.dataset.hitSec;
        const targetId = btn.dataset.hitTarget;
        state.settingsSearch = "";
        renderSettings();
        requestAnimationFrame(() => {
          const el = $(targetId);
          if (el) {
            el.scrollIntoView({ behavior: "smooth", block: "center" });
            el.closest(".settings-row, .field, form")?.classList.add("setting-highlight");
            setTimeout(() => el.closest(".settings-row, .field, form")?.classList.remove("setting-highlight"), 1800);
            if (typeof el.focus === "function") el.focus({ preventScroll: true });
          }
        });
      };
    });
  };

  $("settings-search-input")?.addEventListener("input", (e) => renderSearchResults(e.target.value));
  $("settings-search-clear")?.addEventListener("click", () => {
    if ($("settings-search-input")) $("settings-search-input").value = "";
    renderSearchResults("");
    $("settings-search-input")?.focus();
  });

  $("view-settings").querySelectorAll("[data-set-sec]").forEach((b) => {
    b.onclick = () => {
      state.settingsSection = b.dataset.setSec;
      renderSettings();
    };
  });

  $("set-interests")?.querySelectorAll(".chip-toggle").forEach((b) => {
    b.onclick = () => b.classList.toggle("selected");
  });

  $("settings-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const ints = [...$("set-interests").querySelectorAll(".chip-toggle.selected")].map((b) => b.dataset.int).join(",");
    const pre = clientCheckModeration(`${$("set-display").value} ${ints}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("set-display") });
      return;
    }
    try {
      await api("/api/settings", "POST", {
        full_name: $("set-fullname")?.value || "",
        display_name: $("set-display").value,
        phone: $("set-phone")?.value || "",
        bio: $("set-bio")?.value || "",
        campus_id: Number($("set-campus").value || user.campus_id || 1),
        interests: ints,
        use_nickname: $("set-nick").checked,
        private_reflections: $("set-priv").checked,
        mood_popup_enabled: $("set-popup").checked,
        gentle_notifications: user.gentle_notifications,
        low_bandwidth: user.low_bandwidth,
      });
      showToast("Personal information saved.");
      await loadApp();
    } catch (err) {
      handleActionError(err, $("set-display"));
    }
  });

  let pickedAccent = prefs.accent_color || "terracotta";
  $("pref-accents")?.querySelectorAll("[data-accent-pick]").forEach((sw) => {
    sw.onclick = () => {
      pickedAccent = sw.dataset.accentPick;
      $("pref-accents").querySelectorAll(".accent-swatch").forEach((x) => x.classList.remove("active"));
      sw.classList.add("active");
      applyUserPreferences({ ...prefs, theme: $("pref-theme").value, accent_color: pickedAccent, font_size: $("pref-font").value, layout_density: $("pref-density").value });
    };
  });
  ["pref-theme", "pref-font", "pref-density"].forEach((id) => {
    $(id)?.addEventListener("change", () => {
      applyUserPreferences({ ...prefs, theme: $("pref-theme").value, accent_color: pickedAccent, font_size: $("pref-font").value, layout_density: $("pref-density").value });
    });
  });

  $("pref-appearance-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const nextPrefs = {
      ...(state.data.user_preferences || {}),
      theme: $("pref-theme").value,
      accent_color: pickedAccent,
      font_size: $("pref-font").value,
      layout_density: $("pref-density").value,
    };
    applyUserPreferences(nextPrefs);
    state.data.user_preferences = nextPrefs;
    await api("/api/settings/preferences", "POST", {
      theme: nextPrefs.theme,
      accent_color: nextPrefs.accent_color,
      font_size: nextPrefs.font_size,
      layout_density: nextPrefs.layout_density,
    });
    showToast("Appearance preferences saved.");
  });

  $("pref-privacy-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/settings/preferences", "POST", {
      account_visibility: $("pref-acc-vis").value,
      profile_visibility: $("pref-acc-vis").value,
      allow_interactions_from: $("pref-inter").value,
      online_status_visible: $("pref-online").checked,
      activity_visibility: $("pref-act-vis").checked,
      notification_privacy: $("pref-notif-priv").checked,
      profile_sharing_enabled: $("pref-prof-share").checked,
    });
    showToast("Privacy controls updated.");
    await loadApp();
  });

  $("pref-notif-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/settings/preferences", "POST", {
      notif_email: $("pn-email").checked,
      notif_in_app: $("pn-inapp").checked,
      notif_college_announcements: $("pn-college-ann").checked,
      notif_platform_announcements: $("pn-plat-ann").checked,
      notif_feedback_responses: $("pn-feedback").checked,
      notif_community_activity: $("pn-community").checked,
    });
    showToast("Notification preferences saved.");
    await loadApp();
  });

  $("pref-add-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/settings/preferences", "POST", {
      language: $("pa-lang").value,
      reduced_motion: $("pa-motion").checked,
      high_contrast: $("pa-contrast").checked,
      data_saver: $("pa-datasaver").checked,
    });
    showToast("Accessibility & language preferences saved.");
    await loadApp();
  });

  $("cp-new")?.addEventListener("input", (e) => {
    updatePasswordStrength(e.target.value, $("cp-pwd-fill"), $("cp-pwd-label"));
  });

  $("change-pwd-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if ($("cp-new").value !== $("cp-confirm").value) {
      showToast("New password and confirm password do not match.");
      return;
    }
    try {
      const res = await api("/api/settings/change-password", "POST", {
        current_password: $("cp-current").value,
        new_password: $("cp-new").value,
        confirm_password: $("cp-confirm").value,
        logout_other_devices: $("cp-logout-others").checked,
      });
      showToast(res.message);
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  });

  $("change-email-req-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/account/email/request", "POST", {
        current_password: $("ce-pwd").value,
        new_email: $("ce-new-email").value.trim(),
      });
      $("change-email-verify-form")?.classList.remove("hidden");
      $("ce-otp")?.focus();
      showToast(res.message || "Verification code sent to your new email.");
    } catch (err) {
      showToast(err.message);
    }
  });

  $("change-email-verify-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/account/email/verify", "POST", {
        otp: $("ce-otp").value.trim(),
      });
      showToast(res.message || "Email updated!");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  });

  $("logout-others-btn")?.addEventListener("click", async () => {
    const res = await api("/api/settings/logout-others", "POST", {});
    showToast(res.message);
    await loadApp();
  });

  $("view-settings").querySelectorAll("[data-unblock]").forEach((b) => {
    b.onclick = async () => {
      await api("/api/unblock-author", "POST", { author_display: b.dataset.unblock });
      showToast(`Unblocked ${b.dataset.unblock}.`);
      await loadApp();
    };
  });

  $("export-data-btn")?.addEventListener("click", () => {
    openPasswordConfirmModal({
      eyebrow: "Personal Data Export",
      title: "Verify password to download your data",
      descHtml: "For your privacy, MindSpace requires your current password before generating a private JSON export of your personal records.",
      submitLabel: "Verify & Download JSON",
      isDemo: Boolean(user.is_demo),
      onVerify: async (password) => {
        const res = await api("/api/account/export", "POST", { password });
        const blob = new Blob([JSON.stringify(res.export, null, 2)], { type: "application/json" });
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `mindspace-personal-data-${user.username || "export"}.json`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        showToast("Your personal data export has been downloaded.");
      },
    });
  });

  $("clear-history-btn")?.addEventListener("click", async () => {
    const res = await api("/api/privacy/clear", "POST", {});
    showToast(res.message);
    await loadApp();
  });

  $("delete-account-btn")?.addEventListener("click", () => {
    openPasswordConfirmModal({
      eyebrow: "Permanent Account Deletion",
      title: "Delete your MindSpace account",
      descHtml:
        "<strong>Warning:</strong> Deleting your account permanently removes your profile, mood check-ins, private reflections, posts, and active sessions. This action cannot be undone.",
      submitLabel: "Permanently Delete Account",
      requireFinalCheck: true,
      isDemo: Boolean(user.is_demo),
      danger: true,
      onVerify: async (password) => {
        const uid = state.data?.user?.id;
        const res = await api("/api/account/delete", "POST", {
          password,
          confirm_delete: true,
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
        await loadApp({ forceLanding: true });
      },
    });
  });
}

function renderAdminFeedbackInboxHtml(inbox, prefix) {
  const list = inbox || [];
  const colleges = [...new Set(list.map((f) => f.campus_name).filter(Boolean))];
  return `
    <div class="card" style="margin-top:20px;">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:12px;">
        <h3 style="margin:0;">Feedback &amp; Suggestions Inbox (${list.length})</h3>
        <div class="action-group" style="gap:6px; flex-wrap:wrap;">
          <input id="${prefix}-fb-search" type="search" placeholder="Search ID or subject..." style="padding:6px 10px; font-size:0.84rem; width:170px;" />
          ${prefix === "pa" ? `
            <select id="${prefix}-fb-src" style="padding:6px 8px; font-size:0.84rem;">
              <option value="All">All Sources</option>
              <option value="student">Students</option>
              <option value="college_admin">College Admins</option>
            </select>
            <select id="${prefix}-fb-col" style="padding:6px 8px; font-size:0.84rem;">
              <option value="All">All Colleges</option>
              ${colleges.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}
            </select>
          ` : ""}
          <select id="${prefix}-fb-status-filter" style="padding:6px 8px; font-size:0.84rem;">
            <option value="All">All Statuses</option>
            <option value="Submitted">Submitted</option>
            <option value="Under Review">Under Review</option>
            <option value="In Progress">In Progress</option>
            <option value="Resolved">Resolved</option>
            <option value="Rejected">Rejected</option>
          </select>
          <select id="${prefix}-fb-cat" style="padding:6px 8px; font-size:0.84rem;">
            <option value="All">All Categories</option>
            ${FEEDBACK_CATEGORIES.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("")}
          </select>
          <select id="${prefix}-fb-prio" style="padding:6px 8px; font-size:0.84rem;">
            <option value="All">All Priorities</option>
            <option value="Urgent">Urgent</option>
            <option value="High">High</option>
            <option value="Normal">Normal</option>
            <option value="Low">Low</option>
          </select>
        </div>
      </div>
      <div id="${prefix}-fb-list" class="stack">
        ${
          list.length
            ? list
                .map(
                  (f) => `
                <div class="timeline-item fb-inbox-row" data-fb-search="${esc((f.feedback_uid + " " + f.subject + " " + f.description).toLowerCase())}" data-fb-src="${esc(f.sender_role)}" data-fb-col="${esc(f.campus_name || "")}" data-fb-st="${esc(f.status)}" data-fb-cats="${esc((f.categories || []).join("|"))}" data-fb-prio="${esc(f.priority)}" style="flex-direction:column; align-items:stretch; gap:8px;">
                  <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap;">
                    <strong>${esc(f.feedback_uid)} &bull; ${esc(f.subject)}</strong>
                    <span class="fb-status-pill ${f.status === "Resolved" ? "resolved" : f.status === "Rejected" ? "rejected" : ""}">${esc(f.status)}</span>
                  </div>
                  <div class="action-group" style="gap:4px;">
                    <span class="badge badge-blue">From: ${esc(f.sender_name || f.sender_username)} (${esc(f.sender_role)})</span>
                    <span class="badge">${esc(f.campus_name || "Campus")}</span>
                    <span class="badge ${f.priority === "Urgent" ? "badge-warn" : f.priority === "High" ? "badge-honey" : ""}">${esc(f.priority)}</span>
                    ${(f.categories || []).map((c) => `<span class="badge">${esc(c)}</span>`).join("")}
                  </div>
                  <p class="muted" style="margin:0; font-size:0.86rem;">${esc(f.description)}</p>
                  <div class="row-2" style="gap:8px; align-items:end;">
                    <div class="field" style="margin:0;">
                      <label>Update Status</label>
                      <select data-fb-status="${f.id}">
                        ${["Submitted", "Under Review", "In Progress", "Resolved", "Rejected"].map((st) => `<option value="${st}" ${f.status === st ? "selected" : ""}>${st}</option>`).join("")}
                      </select>
                    </div>
                    <div class="field" style="margin:0;">
                      <label>Admin Response</label>
                      <input type="text" data-fb-resp="${f.id}" value="${esc(f.admin_response || "")}" placeholder="Write a response to the user..." maxlength="1200" />
                    </div>
                  </div>
                  <div style="display:flex; justify-content:space-between; align-items:center; gap:8px;">
                    <span class="tiny-note" style="margin:0;">Submitted: ${esc(f.created_at)} &bull; Updated: ${esc(f.updated_at)}</span>
                    <button class="btn btn-primary btn-sm" type="button" data-fb-save="${f.id}">Save Update &amp; Reply</button>
                  </div>
                </div>`
                )
                .join("")
            : `<p class="muted" style="margin:0;">No feedback items in this inbox yet.</p>`
        }
      </div>
    </div>`;
}

function wireAdminFeedbackInbox(root, prefix) {
  const filterFn = () => {
    const q = ($(`${prefix}-fb-search`)?.value || "").trim().toLowerCase();
    const src = $(`${prefix}-fb-src`)?.value || "All";
    const col = $(`${prefix}-fb-col`)?.value || "All";
    const st = $(`${prefix}-fb-status-filter`)?.value || "All";
    const cat = $(`${prefix}-fb-cat`)?.value || "All";
    const prio = $(`${prefix}-fb-prio`)?.value || "All";
    root.querySelectorAll(".fb-inbox-row").forEach((row) => {
      const okQ = !q || (row.dataset.fbSearch || "").includes(q);
      const okSrc = src === "All" || row.dataset.fbSrc === src;
      const okCol = col === "All" || row.dataset.fbCol === col;
      const okSt = st === "All" || row.dataset.fbSt === st;
      const okCat = cat === "All" || (row.dataset.fbCats || "").split("|").includes(cat);
      const okPrio = prio === "All" || row.dataset.fbPrio === prio;
      row.classList.toggle("hidden", !(okQ && okSrc && okCol && okSt && okCat && okPrio));
    });
  };
  $(`${prefix}-fb-search`)?.addEventListener("input", filterFn);
  $(`${prefix}-fb-src`)?.addEventListener("change", filterFn);
  $(`${prefix}-fb-col`)?.addEventListener("change", filterFn);
  $(`${prefix}-fb-status-filter`)?.addEventListener("change", filterFn);
  $(`${prefix}-fb-cat`)?.addEventListener("change", filterFn);
  $(`${prefix}-fb-prio`)?.addEventListener("change", filterFn);

  root.querySelectorAll("[data-fb-save]").forEach((btn) => {
    btn.onclick = async () => {
      const fid = Number(btn.dataset.fbSave);
      const status = root.querySelector(`[data-fb-status="${fid}"]`)?.value || "Under Review";
      const admin_response = root.querySelector(`[data-fb-resp="${fid}"]`)?.value || "";
      try {
        await api("/api/feedback/respond", "POST", { feedback_id: fid, status, admin_response });
        showToast("Feedback status & response saved.");
        await loadApp();
      } catch (err) {
        handleActionError(err);
      }
    };
  });
}

/* ---------------- PENDING APPROVAL SANCTUARY & REAL-TIME SYNC ---------------- */
function renderPendingApproval() {
  const { user, campus_info } = state.data;
  const el = $("view-pending-approval");
  if (!el) return;

  const isAdmin = user.role === "college_admin";
  const st = isAdmin ? (user.real_campus_status || user.campus_status) : (user.real_verification_status || user.verification_status);
  const isRejected = st === "rejected" || st === "suspended";
  const campusName = user.real_campus_name || campus_info?.name || user.campus_name || "Your College";

  // If approved while viewing Pending Approval, show immediate ready state
  if (!isUserPendingApproval(user)) {
    el.innerHTML = `
      <div class="pending-sanctuary-wrap">
        <div class="pending-sanctuary-card" style="text-align:center;">
          <span class="badge badge-sage">Approved</span>
          <h2 style="margin:12px 0 8px;">${isAdmin ? "Your campus is approved!" : "You're officially in!"}</h2>
          <p class="muted" style="max-width:520px; margin:0 auto 18px;">
            ${isAdmin ? "Your institution verification is complete. Your College Admin Console is ready." : `Your request to join ${esc(campusName)} has been approved. Welcome to your campus community!`}
          </p>
          <button id="pending-enter-real-btn" class="btn btn-primary" type="button">${isAdmin ? "Enter College Dashboard" : "Enter My College"} &rarr;</button>
        </div>
      </div>`;
    $("pending-enter-real-btn").onclick = async () => {
      await api("/api/approval-welcome/ack", "POST", { exit_demo: true }).catch(() => {});
      await loadApp({ resetView: true, pushRoute: true });
    };
    return;
  }

  const heading = isRejected
    ? (isAdmin ? "Campus Verification Update" : "Campus Join Request Declined")
    : (isAdmin ? "Your campus is almost ready!" : "You're almost there!");

  const desc = isRejected
    ? (isAdmin
        ? `Your institution application for ${esc(campusName)} was not approved at this time. Contact Platform Support via Feedback & Help for details.`
        : `Your request to join ${esc(campusName)} was declined by the College Administrator. You can switch your college in Privacy & Settings or contact your campus office.`)
    : (isAdmin
        ? "Your college registration is awaiting verification and approval. Once approved, you'll be able to manage your campus community and access your college dashboard."
        : "Your request to join your college has been submitted successfully. Your college administrator needs to approve your request before you can access your campus community.");

  el.innerHTML = `
    <div class="pending-sanctuary-wrap">
      <div class="pending-sanctuary-card">
        <div class="pending-hero-row">
          <div style="flex:1; min-width:260px;">
            <span class="pending-pulse-badge ${isRejected ? "rejected" : ""}">
              ${isRejected ? "" : `<span class="pending-pulse-dot" aria-hidden="true"></span>`}
              ${isRejected ? (isAdmin ? "Verification Declined" : "Request Declined") : (isAdmin ? "Verification in Progress" : "Pending College Admin Approval")}
            </span>
            <h2 style="margin:14px 0 8px; font-size:1.7rem;">${heading}</h2>
            <p class="muted" style="line-height:1.65; margin:0;">${desc}</p>
          </div>
          <div class="scene-svg-stage" style="width:120px; height:120px;" aria-hidden="true">
            <svg viewBox="0 0 120 120" fill="none">
              <circle cx="60" cy="60" r="52" fill="#FAEBE4" stroke="#E5C2B2" stroke-width="2"/>
              <path d="M60 32C47 32 37 42.5 37 56C37 70 49 81 60 84C71 81 83 70 83 56C83 42.5 73 32 60 32Z" fill="#D98B70" fill-opacity="0.22" stroke="#94442C" stroke-width="2.2"/>
              <path d="M60 44V62L70 68" stroke="#3D302A" stroke-width="2.4" stroke-linecap="round"/>
            </svg>
          </div>
        </div>

        <div class="pending-detail-grid">
          <div class="pending-detail-item">
            <span>${isAdmin ? "Registered Institution" : "Requested College"}</span>
            <strong>${esc(campusName)}</strong>
          </div>
          <div class="pending-detail-item">
            <span>Account</span>
            <strong>${esc(user.display_name)} (@${esc(user.username)})</strong>
          </div>
          <div class="pending-detail-item">
            <span>Submitted</span>
            <strong>${esc(user.created_at || "Recently")}</strong>
          </div>
          <div class="pending-detail-item">
            <span>Real-Time Updates</span>
            <strong>${isRejected ? "Action required" : "Auto-updates when approved"}</strong>
          </div>
        </div>

        <div class="info-pill-box" style="margin-bottom:18px;">
          ${isRejected
            ? `<strong>Next steps:</strong> Open <strong>Privacy &amp; Settings</strong> to choose another college, or message an administrator via <strong>Feedback &amp; Help</strong>.`
            : `<strong>You don't have to wait on an empty screen:</strong> Explore our realistic <strong>Demo College</strong> right now, or use <strong>Private Reflection</strong> anytime. We'll notify you automatically the moment you're approved.`}
        </div>

        <div class="action-group" style="flex-wrap:wrap; gap:10px;">
          <button id="pending-explore-demo-btn" class="btn btn-primary" type="button">Explore Demo College &rarr;</button>
          ${!isAdmin ? `<button class="btn btn-soft" data-goto="reflect" type="button">Open Private Reflection</button>` : ""}
          <button class="btn btn-outline" data-goto="settings" type="button">Privacy &amp; Settings</button>
          <button class="btn btn-ghost" data-goto="feedback" type="button">Feedback &amp; Help</button>
        </div>
      </div>
    </div>
  `;

  $("pending-explore-demo-btn").onclick = async () => {
    const btn = $("pending-explore-demo-btn");
    setButtonLoading(btn, true, "Entering Demo College...");
    try {
      await api("/api/demo-explore/enter", "POST", {});
      await loadApp({ resetView: true, targetView: "home", pushRoute: true });
    } catch (err) {
      showToast(err.message);
    } finally {
      setButtonLoading(btn, false);
    }
  };
}

function checkApprovalWelcome(data) {
  if (!data?.approval_welcome_pending || !data?.user) return;
  if (state.welcomeShownThisSession) return;
  // If user is browsing Demo College, show non-intrusive toast/banner instead of interrupting modal
  if (data.demo_explorer) {
    if (!state.demoApprovalNotified) {
      state.demoApprovalNotified = true;
      showToast("🎉 Your college request was approved! Click 'Enter My College' in the top banner whenever you're ready.");
    }
    return;
  }
  state.welcomeShownThisSession = true;
  const isAdmin = data.user.role === "college_admin";
  $("welcome-modal-eyebrow").textContent = isAdmin ? "Institution Verified" : "Campus Access Approved";
  $("welcome-modal-title").textContent = isAdmin ? "Your campus is approved!" : "You're officially in!";
  $("welcome-modal-desc").textContent = isAdmin
    ? `Platform verification for ${data.user.real_campus_name || "your college"} is complete. Welcome to your College Admin Console!`
    : "Your college has approved your request. Welcome to your campus community!";
  $("welcome-modal-enter").textContent = isAdmin ? "Enter College Dashboard →" : "Enter My College →";
  $("approval-welcome-modal")?.classList.remove("hidden");
}

let realtimeSource = null;
let realtimePollTimer = null;
let realtimeReconnectTimer = null;
let realtimeSyncBusy = false;
let syncChannel = typeof BroadcastChannel !== "undefined" ? new BroadcastChannel("mindspace_sync") : null;

if (syncChannel) {
  syncChannel.onmessage = (ev) => {
    if (ev?.data?.type === "sync" && state.data?.authenticated) {
      silentSyncApp("cross-tab");
    }
  };
}

function stopRealtimeSync() {
  if (realtimeSource) {
    realtimeSource.close();
    realtimeSource = null;
  }
  if (realtimePollTimer) {
    clearInterval(realtimePollTimer);
    realtimePollTimer = null;
  }
  if (realtimeReconnectTimer) {
    clearTimeout(realtimeReconnectTimer);
    realtimeReconnectTimer = null;
  }
}

function isUserInteractingOrModalOpen() {
  const active = document.activeElement;
  if (active && /^(INPUT|TEXTAREA|SELECT)$/.test(active.tagName) && active.id !== "settings-search-input") {
    return true;
  }
  return Boolean(document.querySelector(".modal-backdrop:not(.hidden)"));
}

async function silentSyncApp(reason = "sync") {
  if (realtimeSyncBusy || !state.data?.authenticated) return;
  realtimeSyncBusy = true;
  try {
    const prevSig = state.lastSyncSig;
    const prevUserStatus = state.data?.user?.real_verification_status || state.data?.user?.verification_status;
    const prevCampusStatus = state.data?.user?.real_campus_status || state.data?.user?.campus_status;
    const newData = await api("/api/bootstrap");
    if (!newData?.authenticated) return;
    state.lastSyncSig = newData.sync_sig || prevSig;
    state.data = newData;

    const newUser = newData.user;
    const newUserStatus = newUser.real_verification_status || newUser.verification_status;
    const newCampusStatus = newUser.real_campus_status || newUser.campus_status;

    // Update lightweight header/badges immediately without disturbing scroll/inputs
    const unreadAnn = Number(newData.unread_announcements_count || 0);
    if ($("nav-ann-badge")) {
      $("nav-ann-badge").textContent = String(unreadAnn);
      $("nav-ann-badge").classList.toggle("hidden", unreadAnn <= 0);
    }
    $("nav-college-admin")?.classList.toggle("hidden", newUser.role !== "college_admin" || Boolean(newData.demo_explorer) || isPendingCollegeAdmin(newUser));
    updateNotificationsUI();

    if ($("demo-explorer-banner") && newData.demo_explorer) {
      const isNowApproved = !isUserPendingApproval(newUser);
      $("demo-explorer-title").textContent = isNowApproved
        ? `🎉 ${newUser.real_campus_name || "Your campus"} approved your access!`
        : "Exploring Demo College (Read-Only Sample)";
      $("demo-explorer-enter-real")?.classList.toggle("hidden", !isNowApproved);
      $("demo-explorer-exit")?.classList.toggle("hidden", isNowApproved);
    }

    // Notify on approval/rejection transitions
    if (prevUserStatus === "pending_approval" && newUserStatus === "verified") {
      checkApprovalWelcome(newData);
    } else if (prevCampusStatus === "pending_verification" && newCampusStatus === "approved") {
      checkApprovalWelcome(newData);
    } else if ((prevUserStatus === "pending_approval" && newUserStatus === "rejected") || (prevCampusStatus === "pending_verification" && newCampusStatus === "rejected")) {
      showToast("Your request status was updated. Check your Pending Approval screen for details.");
    }

    // Re-render current view non-destructively (preserving scroll) ONLY if user isn't typing/in a modal
    if (!isUserInteractingOrModalOpen()) {
      const savedScroll = window.scrollY;
      renderActiveView();
      window.scrollTo(0, savedScroll);
      requestAnimationFrame(() => window.scrollTo(0, savedScroll));
    } else {
      state.pendingUiRefresh = true;
    }
  } catch {
    // Silent background sync error; retry on next event/poll
  } finally {
    realtimeSyncBusy = false;
  }
}

function startPollingFallback() {
  if (realtimePollTimer) return;
  realtimePollTimer = setInterval(async () => {
    if (!state.data?.authenticated || document.hidden) return;
    try {
      const st = await api("/api/sync-state");
      if (st?.sync_sig && st.sync_sig !== state.lastSyncSig) {
        await silentSyncApp("poll");
      }
    } catch {
      // ignore transient network error
    }
  }, 5000);
}

function initRealtimeSync(initialSig = "") {
  if (initialSig) state.lastSyncSig = initialSig;
  if (!state.data?.authenticated) return;
  if (realtimeSource || typeof EventSource === "undefined") {
    if (typeof EventSource === "undefined") startPollingFallback();
    return;
  }
  try {
    realtimeSource = new EventSource("/api/events");
    realtimeSource.addEventListener("connected", (ev) => {
      if (realtimePollTimer) {
        clearInterval(realtimePollTimer);
        realtimePollTimer = null;
      }
      try {
        const d = JSON.parse(ev.data || "{}");
        if (d.sync_sig && state.lastSyncSig && d.sync_sig !== state.lastSyncSig) {
          silentSyncApp("sse-reconnect");
        }
      } catch {
        // ignore
      }
    });
    realtimeSource.addEventListener("sync", (ev) => {
      try {
        const d = JSON.parse(ev.data || "{}");
        silentSyncApp(d.reason || "sse");
      } catch {
        silentSyncApp("sse");
      }
    });
    realtimeSource.onerror = () => {
      if (realtimeSource) {
        realtimeSource.close();
        realtimeSource = null;
      }
      startPollingFallback();
      if (!realtimeReconnectTimer) {
        realtimeReconnectTimer = setTimeout(() => {
          realtimeReconnectTimer = null;
          if (state.data?.authenticated) initRealtimeSync();
        }, 12000);
      }
    };
  } catch {
    startPollingFallback();
  }
}

/* ---------------- COLLEGE ADMIN CONSOLE ---------------- */
function renderCollegeAdmin() {
  const { user, campus_info, college_admin_data, campus_announcements, campus_events } = state.data;
  const el = $("view-college-admin");
  if (!el) return;
  if (user.role !== "college_admin" || !college_admin_data) {
    el.innerHTML = `<div class="card"><p class="muted">College Administrator privileges required for this view.</p></div>`;
    return;
  }
  const c = college_admin_data.campus || campus_info || {};
  const stats = college_admin_data.stats || {};
  const reports = college_admin_data.reports || [];
  const members = college_admin_data.members || [];
  const pendingReqs = college_admin_data.pending_requests || [];
  const anns = campus_announcements || [];
  const evs = campus_events || [];
  const isApproved = c.status === "approved";

  el.innerHTML = `
    <div class="page-hero-scene tone-blue" style="margin-bottom:16px;">
      <div class="scene-row">
        <div class="scene-copy">
          <div style="display:flex; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:6px;">
            ${c.logo_url ? `<img src="${esc(c.logo_url)}" alt="${esc(c.name)} crest" class="campus-crest-img" />` : ""}
            <span class="eyebrow eyebrow-blue" style="margin:0;">College Administration Console</span>
            <span class="status-pill status-${esc(c.status || "approved")}">${esc(String(c.status || "approved").replaceAll("_", " "))}</span>
          </div>
          <h2 style="margin-bottom:4px;">${esc(c.name || user.campus_name)}</h2>
          <p class="muted" style="margin:0;">${esc(c.city || "India")} &bull; Domain: <strong>@${esc(c.domain || "not-set")}</strong> &bull; Privacy Firewall Active (Private Reflections &amp; Mood Histories remain completely inaccessible).</p>
        </div>
      </div>
    </div>

    ${
      !isApproved
        ? `<div class="info-pill-box" style="margin-bottom:16px;">
             <strong>Institution Verification ${esc(String(c.status).replaceAll("_", " "))}:</strong>
             Official campus announcements &amp; events publish once a Platform Admin approves your campus profile (${esc(c.verification_note || "Awaiting verification")}).
             <strong>Meanwhile, you can already approve student join requests and moderate or edit/delete content in your college.</strong>
           </div>`
        : ""
    }

    <div class="card ${pendingReqs.length ? "join-req-highlight" : ""}" style="margin-bottom:16px;">
      <div style="display:flex; justify-content:space-between; align-items:center; gap:10px; flex-wrap:wrap; margin-bottom:8px;">
        <div>
          <h3 style="margin:0;">Student Campus Join Requests</h3>
          <p class="tiny-note" style="margin:2px 0 0;">Approve students joining <strong>${esc(c.name || "this college")}</strong> so they can post, comment, and join campus circles.</p>
        </div>
        <span class="badge ${pendingReqs.length ? "badge-terra" : "badge-sage"}">${pendingReqs.length} Pending</span>
      </div>
      <div class="stack">
        ${
          pendingReqs.length
            ? pendingReqs.map((m) => `
                <div class="member-row-card" style="display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap;">
                  <div>
                    <strong>${esc(m.display_name)}</strong> <span class="muted">@${esc(m.username)}</span>
                    <div class="muted" style="font-size:0.81rem;">
                      ${m.email ? `${esc(m.email)} &bull; ` : ""}Requested: ${esc(m.created_at || "")}${m.requested_role ? ` &bull; Also requested ${esc(m.requested_role)}` : ""}
                    </div>
                  </div>
                  <div class="action-group">
                    <button type="button" class="btn btn-primary btn-sm" data-ca-mem="${m.id}" data-mem-act="verify">Approve Student</button>
                    ${m.requested_role ? `<button type="button" class="btn btn-outline btn-sm" data-ca-mem="${m.id}" data-mem-act="approve_coordinator">Approve ${esc(m.requested_role)}</button>` : ""}
                    <button type="button" class="btn btn-terra-outline btn-sm" data-ca-mem="${m.id}" data-mem-act="decline">Decline</button>
                  </div>
                </div>`).join("")
            : `<p class="muted" style="margin:0;">No pending student join requests right now.</p>`
        }
      </div>
    </div>

    <div class="admin-kpi-grid">
      <div class="admin-kpi-card"><strong>${stats.members_count || 0}</strong><span>Campus Accounts</span></div>
      <div class="admin-kpi-card"><strong>${stats.pending_join_requests || 0}</strong><span>Pending Join Requests</span></div>
      <div class="admin-kpi-card"><strong>${stats.posts_count || 0}</strong><span>Community Posts</span></div>
      <div class="admin-kpi-card"><strong>${stats.pending_reports || 0}</strong><span>Pending Moderation</span></div>
    </div>

    <div class="split-main">
      <div class="stack">
        <div class="card">
          <h3>Publish Official Campus Announcement</h3>
          <form id="ca-ann-form" class="stack" style="margin-top:8px;">
            <div class="row-2">
              <div class="field">
                <label for="ca-ann-title">Headline</label>
                <input id="ca-ann-title" type="text" placeholder="e.g., Mid-sem quiet study hours extended" required maxlength="120" />
              </div>
              <div class="field">
                <label for="ca-ann-cat">Category</label>
                <select id="ca-ann-cat">
                  <option value="Announcement">Announcement</option>
                  <option value="Wellbeing Update">Wellbeing Update</option>
                  <option value="Workshop">Workshop</option>
                  <option value="Support Notice">Support Notice</option>
                </select>
              </div>
            </div>
            <div class="row-2">
              <div class="field">
                <label for="ca-ann-prio">Priority</label>
                <select id="ca-ann-prio">
                  <option value="Normal">Normal</option>
                  <option value="Important">Important</option>
                  <option value="Urgent">Urgent</option>
                </select>
              </div>
              <div class="field" style="justify-content:flex-end;">
                <label class="toggle-row" style="margin:0;"><input id="ca-ann-pin" type="checkbox" /><span>Pin to top</span></label>
              </div>
            </div>
            <div class="field">
              <label for="ca-ann-body">Details</label>
              <textarea id="ca-ann-body" rows="2" required maxlength="800" placeholder="Share official timings, room numbers, or calm wellbeing updates..."></textarea>
            </div>
            <button class="btn btn-primary btn-sm" type="submit" ${isApproved ? "" : "disabled"}>Publish Announcement</button>
          </form>

          <div class="stack" style="margin-top:14px;">
            ${
              anns.length
                ? anns.map((a) => `
                    <div class="announcement-strip" style="display:flex; justify-content:space-between; align-items:flex-start; gap:10px;">
                      <div>
                        <span class="badge">${esc(a.category)}</span> ${a.is_pinned ? `<span class="badge badge-terra">Pinned</span>` : ""}
                        <strong style="display:block; margin-top:4px;">${esc(a.title)}</strong>
                        <p class="muted" style="font-size:0.84rem; margin:2px 0 0;">${esc(a.body)}</p>
                      </div>
                      <button type="button" class="btn btn-ghost btn-sm" data-del-ca-ann="${a.id}">Delete</button>
                    </div>`).join("")
                : `<p class="muted">No announcements published yet.</p>`
            }
          </div>
        </div>

        <div class="card">
          <h3>Create Campus Event or Activity</h3>
          <form id="ca-ev-form" class="stack" style="margin-top:8px;">
            <div class="row-2">
              <div class="field">
                <label for="ca-ev-title">Event Title</label>
                <input id="ca-ev-title" type="text" placeholder="e.g., Courtyard Sunset Sketch" required maxlength="120" />
              </div>
              <div class="field">
                <label for="ca-ev-cat">Category</label>
                <select id="ca-ev-cat">
                  <option value="Student Event">Student Event</option>
                  <option value="Mindfulness Session">Mindfulness Session</option>
                  <option value="Peer Circle">Peer Circle</option>
                  <option value="Campus Walk">Campus Walk</option>
                  <option value="Creative Break">Creative Break</option>
                </select>
              </div>
            </div>
            <div class="row-2">
              <div class="field">
                <label for="ca-ev-when">Date &amp; Time</label>
                <input id="ca-ev-when" type="text" placeholder="e.g., Friday • 5:30 PM" required maxlength="60" />
              </div>
              <div class="field">
                <label for="ca-ev-loc">Location on Campus</label>
                <input id="ca-ev-loc" type="text" placeholder="e.g., Central Courtyard" required maxlength="80" />
              </div>
            </div>
            <div class="field">
              <label for="ca-ev-desc">Short Description</label>
              <textarea id="ca-ev-desc" rows="2" required maxlength="400" placeholder="Welcoming details—no pressure to speak or perform."></textarea>
            </div>
            <button class="btn btn-primary btn-sm" type="submit" ${isApproved ? "" : "disabled"}>Publish Campus Event</button>
          </form>

          <div class="stack" style="margin-top:14px;">
            ${
              evs.length
                ? evs.map((ev) => `
                    <div class="event-card" style="display:flex; justify-content:space-between; align-items:flex-start; gap:10px;">
                      <div>
                        <span class="badge badge-honey">${esc(ev.category)}</span> &bull; <span class="tiny-note" style="margin:0;">${esc(ev.event_date)} &bull; ${esc(ev.location)}</span>
                        <strong style="display:block; margin-top:4px;">${esc(ev.title)}</strong>
                        <p class="muted" style="font-size:0.83rem; margin:2px 0;">${esc(ev.description)}</p>
                        <span class="tiny-note" style="margin:0;">${ev.rsvp_count || 0} student RSVPs</span>
                      </div>
                      <button type="button" class="btn btn-ghost btn-sm" data-del-ca-ev="${ev.id}">Remove</button>
                    </div>`).join("")
                : `<p class="muted">No campus events scheduled yet.</p>`
            }
          </div>
        </div>

        <div class="card">
          <h3>Campus Moderation Queue (Scoped to ${esc(c.name)})</h3>
          <p class="tiny-note" style="margin-top:0;">Review reported posts or anonymous threads inside your institution only. Student private reflections are never accessible here.</p>
          <div class="stack" style="margin-top:10px;">
            ${
              reports.length
                ? reports.map((r) => `
                    <div class="report-item-card">
                      <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:6px;">
                        <span><span class="badge">${esc(r.content_type)}</span> &bull; <span class="status-pill status-${esc(r.status)}">${esc(r.status.replaceAll("_", " "))}</span></span>
                        <span class="tiny-note" style="margin:0;">${esc(r.created_at)}</span>
                      </div>
                      <strong style="display:block; font-size:0.93rem;">${esc(r.snippet_title || "Reported entry")}</strong>
                      <p class="muted" style="font-size:0.84rem; margin:3px 0;">Reason: ${esc(r.reason)}${r.snippet_body ? ` &bull; "${esc(r.snippet_body)}..."` : ""}</p>
                      ${
                        r.status === "pending"
                          ? `<div class="action-group" style="margin-top:8px;">
                               <button type="button" class="btn btn-terra-outline btn-sm" data-ca-mod="${r.id}" data-mod-act="hide">Hide Content</button>
                               <button type="button" class="btn btn-outline btn-sm" data-ca-mod="${r.id}" data-mod-act="dismiss">Dismiss Report</button>
                             </div>`
                          : `<span class="tiny-note" style="margin:0;">Handled: ${esc(r.resolution_note || r.status)}</span>`
                      }
                    </div>`).join("")
                : `<p class="muted">Zero moderation reports in your campus space right now.</p>`
            }
          </div>
        </div>
      </div>

      <div class="stack">
        <div class="card-blue">
          <h3>Campus Profile, Logo &amp; Care Details</h3>
          <form id="ca-profile-form" class="stack" style="margin-top:8px;">
            <div class="field">
              <label for="ca-city">City</label>
              <input id="ca-city" type="text" value="${esc(c.city || "")}" maxlength="50" />
            </div>
            <div class="field">
              <label for="ca-website">Official Website</label>
              <input id="ca-website" type="text" value="${esc(c.website || "")}" maxlength="180" />
            </div>
            <div class="field">
              <label for="ca-logo-url">Logo Image URL or Upload</label>
              <input id="ca-logo-url" type="text" value="${esc(c.logo_url || "")}" placeholder="/assets/pw_logo.jpg or https://..." />
              <input id="ca-logo-file" type="file" accept="image/png,image/jpeg,image/webp,image/svg+xml" style="font-size:0.78rem; margin-top:4px;" />
            </div>
            <div class="field">
              <label for="ca-desc">Institution Overview</label>
              <textarea id="ca-desc" rows="2" maxlength="380">${esc(c.description || "")}</textarea>
            </div>
            <div class="field">
              <label for="ca-sup-email">Campus Support Email</label>
              <input id="ca-sup-email" type="email" value="${esc(c.support_email || "")}" maxlength="120" />
            </div>
            <div class="field">
              <label for="ca-sup-hours">Counselling / Care Desk Hours</label>
              <input id="ca-sup-hours" type="text" value="${esc(c.support_hours || "")}" maxlength="80" />
            </div>
            <div class="field">
              <label for="ca-sup-loc">Wellbeing Office Location</label>
              <input id="ca-sup-loc" type="text" value="${esc(c.support_location || "")}" maxlength="100" />
            </div>
            <button class="btn btn-primary btn-sm" type="submit">Update Institution Profile</button>
          </form>
        </div>

        <div class="card">
          <h3>Campus Members &amp; Role Approvals</h3>
          <div class="stack" style="margin-top:8px;">
            ${
              members.length
                ? members.map((m) => `
                    <div class="member-row-card">
                      <div style="display:flex; justify-content:space-between; align-items:center; gap:6px; flex-wrap:wrap;">
                        <strong>${esc(m.display_name)} <span class="muted" style="font-weight:400;">@${esc(m.username)}</span></strong>
                        <span class="status-pill status-${esc(m.verification_status || "verified")}">${esc(String(m.verification_status || "verified").replaceAll("_", " "))}</span>
                      </div>
                      <div class="muted" style="font-size:0.8rem; margin:4px 0;">
                        Role: <strong>${esc(m.role)}</strong>${m.requested_role ? ` (Requested: ${esc(m.requested_role)})` : ""}
                      </div>
                      <div class="action-group" style="margin-top:6px;">
                        ${m.verification_status !== "verified" ? `<button type="button" class="btn btn-soft btn-sm" data-ca-mem="${m.id}" data-mem-act="verify">${m.verification_status === "rejected" ? "Re-Approve Student" : "Approve Student"}</button>` : ""}
                        ${m.requested_role ? `<button type="button" class="btn btn-outline btn-sm" data-ca-mem="${m.id}" data-mem-act="approve_coordinator">Approve ${esc(m.requested_role)}</button>` : ""}
                        ${m.role === "student" && m.verification_status !== "rejected" ? `<button type="button" class="btn btn-ghost btn-sm" data-ca-mem="${m.id}" data-mem-act="decline">Decline</button>` : ""}
                        ${m.role === "student" ? `<button type="button" class="btn btn-ghost btn-sm" data-ca-mem="${m.id}" data-mem-act="set_wellness">Grant Wellness Role</button>` : ""}
                      </div>
                    </div>`).join("")
                : `<p class="muted">No members registered in this college yet.</p>`
            }
          </div>
        </div>
      </div>
    </div>
    ${renderAdminFeedbackInboxHtml(state.data.admin_feedback_inbox, "ca")}
  `;

  uploadedCaLogoDataUrl = "";
  $("ca-logo-file")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 200 * 1024) {
      showToast("Please pick an image smaller than 200 KB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      uploadedCaLogoDataUrl = String(reader.result || "");
      $("ca-logo-url").value = "[Uploaded Image Selected]";
    };
    reader.readAsDataURL(file);
  });

  $("ca-ann-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const pre = clientCheckModeration(`${$("ca-ann-title").value} ${$("ca-ann-body").value}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("ca-ann-body") });
      return;
    }
    try {
      await api("/api/college-admin/announcement", "POST", {
        title: $("ca-ann-title").value,
        category: $("ca-ann-cat").value,
        priority: $("ca-ann-prio")?.value || "Normal",
        body: $("ca-ann-body").value,
        is_pinned: $("ca-ann-pin").checked,
      });
      showToast("Official announcement published.");
      await loadApp();
    } catch (err) {
      handleActionError(err, $("ca-ann-body"));
    }
  });

  el.querySelectorAll("[data-del-ca-ann]").forEach((btn) => {
    btn.onclick = async () => {
      await api("/api/college-admin/announcement/delete", "POST", { id: Number(btn.dataset.delCaAnn) });
      showToast("Announcement removed.");
      await loadApp();
    };
  });

  $("ca-ev-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    const pre = clientCheckModeration(`${$("ca-ev-title").value} ${$("ca-ev-desc").value}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("ca-ev-desc") });
      return;
    }
    try {
      await api("/api/college-admin/event", "POST", {
        title: $("ca-ev-title").value,
        category: $("ca-ev-cat").value,
        event_date: $("ca-ev-when").value,
        location: $("ca-ev-loc").value,
        description: $("ca-ev-desc").value,
      });
      showToast("Campus event published.");
      await loadApp();
    } catch (err) {
      handleActionError(err, $("ca-ev-desc"));
    }
  });

  el.querySelectorAll("[data-del-ca-ev]").forEach((btn) => {
    btn.onclick = async () => {
      await api("/api/college-admin/event/delete", "POST", { id: Number(btn.dataset.delCaEv) });
      showToast("Campus event deleted.");
      await loadApp();
    };
  });

  $("ca-profile-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const urlFieldVal = $("ca-logo-url").value.trim();
      const logoPayload = uploadedCaLogoDataUrl || (urlFieldVal === "[Uploaded Image Selected]" ? c.logo_url : urlFieldVal);
      await api("/api/college-admin/profile", "POST", {
        city: $("ca-city").value,
        website: $("ca-website").value,
        logo_url: logoPayload,
        description: $("ca-desc").value,
        support_email: $("ca-sup-email").value,
        support_hours: $("ca-sup-hours").value,
        support_location: $("ca-sup-loc").value,
      });
      showToast("Institution profile saved.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  });

  el.querySelectorAll("[data-ca-mod]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api("/api/college-admin/moderate", "POST", {
          report_id: Number(btn.dataset.caMod),
          action: btn.dataset.modAct,
          note: btn.dataset.modAct === "hide" ? "Hidden by College Admin" : "Reviewed & dismissed",
        });
        showToast("Moderation decision recorded.");
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  el.querySelectorAll("[data-ca-mem]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api("/api/college-admin/member-status", "POST", {
          user_id: Number(btn.dataset.caMem),
          action: btn.dataset.memAct,
        });
        showToast("Member status updated.");
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });
  wireAdminFeedbackInbox(el, "ca");
}

/* ---------------- PLATFORM ADMIN CONSOLE ---------------- */
function renderPlatformAdmin() {
  const { user, platform_admin_data } = state.data;
  const el = $("view-platform-admin");
  if (!el) return;
  if (user.role !== "platform_admin" || !platform_admin_data) {
    el.innerHTML = `<div class="card"><p class="muted">Platform Administrator privileges required for this view.</p></div>`;
    return;
  }
  const stats = platform_admin_data.stats || {};
  const campuses = platform_admin_data.campuses || [];
  const reports = platform_admin_data.reports || [];
  const pset = platform_admin_data.settings || {};

  el.innerHTML = `
    <div class="page-hero-scene tone-lavender" style="margin-bottom:16px;">
      <div class="scene-row">
        <div class="scene-copy">
          <span class="eyebrow eyebrow-lavender">MindSpace Platform Governance</span>
          <h2 style="margin-bottom:4px;">Multi-College Verification &amp; Safety Console</h2>
          <p class="muted" style="margin:0;">Approve or suspend institutions cleanly without touching private student journals or mood histories.</p>
        </div>
      </div>
    </div>

    <div class="admin-kpi-grid">
      <div class="admin-kpi-card"><strong>${stats.total_colleges || 0}</strong><span>Registered Institutions</span></div>
      <div class="admin-kpi-card"><strong>${stats.approved_colleges || 0}</strong><span>Approved Active Spaces</span></div>
      <div class="admin-kpi-card"><strong>${stats.pending_colleges || 0}</strong><span>Pending Verification</span></div>
      <div class="admin-kpi-card"><strong>${stats.total_accounts || 0}</strong><span>Total Accounts</span></div>
    </div>

    <div class="split-main">
      <div class="stack">
        <div class="card">
          <h3>College Onboarding &amp; Verification Queue</h3>
          <div class="stack" style="margin-top:10px;">
            ${campuses
              .map(
                (cm) => `
              <div class="college-app-card">
                <div style="display:flex; justify-content:space-between; align-items:flex-start; gap:10px; flex-wrap:wrap; margin-bottom:6px;">
                  <div>
                    <strong style="font-size:1.02rem; color:var(--cocoa-deep);">${esc(cm.name)}</strong>
                    <div class="muted" style="font-size:0.82rem;">${esc(cm.city || "India")} &bull; Domain: <strong>@${esc(cm.domain || "not-set")}</strong> &bull; ${cm.members_count || 0} accounts</div>
                  </div>
                  <span class="status-pill status-${esc(cm.status)}">${esc(String(cm.status).replaceAll("_", " "))}</span>
                </div>
                <p class="muted" style="font-size:0.84rem; margin:4px 0;">
                  Admin Contact: <strong>${esc(cm.admin_contact_name || "Pending")}</strong> (${esc(cm.admin_contact_email || "—")}) &bull; ${esc(cm.admin_contact_designation || "")}
                </p>
                ${cm.verification_note ? `<p class="tiny-note" style="margin:0 0 8px;">${esc(cm.verification_note)}</p>` : ""}
                <div class="action-group">
                  ${cm.status !== "approved" ? `<button type="button" class="btn btn-primary btn-sm" data-pa-col="${cm.id}" data-pa-dec="approved">Approve Campus</button>` : ""}
                  ${cm.status !== "suspended" ? `<button type="button" class="btn btn-terra-outline btn-sm" data-pa-col="${cm.id}" data-pa-dec="suspended">Suspend</button>` : ""}
                  ${cm.status === "pending_verification" ? `<button type="button" class="btn btn-outline btn-sm" data-pa-col="${cm.id}" data-pa-dec="rejected">Reject</button>` : ""}
                </div>
              </div>`
              )
              .join("")}
          </div>
        </div>

        <div class="card">
          <h3>Platform-Wide Moderation Reports</h3>
          <div class="stack" style="margin-top:10px;">
            ${
              reports.length
                ? reports.map((r) => `
                    <div class="report-item-card">
                      <div style="display:flex; justify-content:space-between; gap:8px; flex-wrap:wrap; margin-bottom:4px;">
                        <span><span class="badge">${esc(r.campus_name)}</span> &bull; <span class="badge">${esc(r.content_type)}</span></span>
                        <span class="status-pill status-${esc(r.status)}">${esc(r.status.replaceAll("_", " "))}</span>
                      </div>
                      <strong style="display:block;">${esc(r.snippet_title || "Flagged item")}</strong>
                      <p class="muted" style="font-size:0.84rem; margin:3px 0;">Reason: ${esc(r.reason)}</p>
                      ${
                        r.status === "pending"
                          ? `<div class="action-group" style="margin-top:6px;">
                               <button type="button" class="btn btn-terra-outline btn-sm" data-pa-mod="${r.id}" data-mod-act="hide">Hide Content</button>
                               <button type="button" class="btn btn-outline btn-sm" data-pa-mod="${r.id}" data-mod-act="dismiss">Dismiss</button>
                             </div>`
                          : ""
                      }
                    </div>`).join("")
                : `<p class="muted">Zero unresolved moderation escalations across MindSpace.</p>`
            }
          </div>
        </div>
      </div>

      <div class="stack" style="align-self:start;">
        <div class="card-lavender">
          <h3>Platform Settings &amp; Safeguards</h3>
          <form id="pa-settings-form" class="stack" style="margin-top:10px;">
            <label class="toggle-row">
              <input id="pa-req-approval" type="checkbox" ${pset.require_college_approval !== "false" ? "checked" : ""} />
              <span>Require Platform Admin approval before newly onboarded colleges go public</span>
            </label>
            <label class="toggle-row">
              <input id="pa-open-signup" type="checkbox" ${pset.allow_open_student_signup !== "false" ? "checked" : ""} />
              <span>Allow students to join approved colleges when off-domain email needs verification</span>
            </label>
            <div class="field">
              <label for="pa-banner-txt">Verified Global Crisis Helpline Banner</label>
              <input id="pa-banner-txt" type="text" value="${esc(pset.crisis_helpline_banner || "Tele-MANAS 14416 (24x7) • Kiran 1800-599-0019")}" maxlength="180" />
            </div>
            <button class="btn btn-primary btn-sm" type="submit">Save Platform Settings</button>
          </form>
        </div>

        <div class="card-blue">
          <div style="display:flex; justify-content:space-between; align-items:center; gap:8px; flex-wrap:wrap; margin-bottom:6px;">
            <h3 style="margin:0;">Live AI Reflection Engine</h3>
            <span class="status-pill ${state.data.ai_status?.configured ? "status-approved" : "status-pending"}">${esc(state.data.ai_status?.label || "Offline Adaptive")}</span>
          </div>
          <p class="tiny-note" style="margin-top:0;">
            Connect a free <strong>Google Gemini</strong> (<code>aistudio.google.com</code>), <strong>Groq</strong> (<code>console.groq.com</code>), <strong>OpenAI</strong> key, or local <strong>Ollama</strong> model so Private Reflection talks naturally like a real conversational AI. Saved only to gitignored <code>.env</code> locally.
          </p>
          <form id="pa-ai-form" class="stack" style="margin-top:8px;">
            <div class="field">
              <label for="pa-ai-prov">AI Provider</label>
              <select id="pa-ai-prov">
                <option value="gemini" ${state.data.ai_status?.provider === "gemini" ? "selected" : ""}>Google Gemini (gemini-2.5-flash)</option>
                <option value="groq" ${state.data.ai_status?.provider === "groq" ? "selected" : ""}>Groq Llama 3.3 70B (Free Fast API)</option>
                <option value="openai" ${state.data.ai_status?.provider === "openai" ? "selected" : ""}>OpenAI / OpenRouter</option>
                <option value="ollama" ${state.data.ai_status?.provider === "ollama" ? "selected" : ""}>Local Ollama (Private On-Device)</option>
              </select>
            </div>
            <div class="field">
              <label for="pa-ai-key">API Key (or Ollama Model Name)</label>
              <input id="pa-ai-key" type="password" placeholder="${state.data.ai_status?.masked_key ? `Current key: ${esc(state.data.ai_status.masked_key)}` : "Paste API key here..."}" autocomplete="off" />
            </div>
            <div class="field">
              <label for="pa-ai-model">Model Override (optional)</label>
              <input id="pa-ai-model" type="text" placeholder="e.g., gemini-2.5-flash or llama-3.3-70b-versatile" value="${esc(state.data.ai_status?.configured ? state.data.ai_status.model : "")}" />
            </div>
            <div class="action-group">
              <button class="btn btn-primary btn-sm" type="submit">Save AI Config</button>
              <button id="pa-ai-test-btn" class="btn btn-soft btn-sm" type="button">Test Live AI Connection</button>
            </div>
            <div id="pa-ai-test-out" class="tiny-note hidden" style="margin-top:4px;"></div>
          </form>
        </div>
      </div>
    </div>
    ${renderAdminFeedbackInboxHtml(state.data.admin_feedback_inbox, "pa")}
  `;

  el.querySelectorAll("[data-pa-col]").forEach((btn) => {
    btn.onclick = async () => {
      try {
        await api("/api/platform-admin/college-decision", "POST", {
          campus_id: Number(btn.dataset.paCol),
          decision: btn.dataset.paDec,
        });
        showToast(`Institution marked ${btn.dataset.paDec}.`);
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    };
  });

  el.querySelectorAll("[data-pa-mod]").forEach((btn) => {
    btn.onclick = async () => {
      await api("/api/platform-admin/moderate", "POST", {
        report_id: Number(btn.dataset.paMod),
        action: btn.dataset.modAct,
      });
      showToast("Platform moderation updated.");
      await loadApp();
    };
  });

  $("pa-settings-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    await api("/api/platform-admin/settings", "POST", {
      require_college_approval: $("pa-req-approval").checked ? "true" : "false",
      allow_open_student_signup: $("pa-open-signup").checked ? "true" : "false",
      crisis_helpline_banner: $("pa-banner-txt").value,
    });
    showToast("Platform settings updated.");
    await loadApp();
  });

  $("pa-ai-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/platform-admin/ai-config", "POST", {
        provider: $("pa-ai-prov").value,
        api_key: $("pa-ai-key").value.trim(),
        model: $("pa-ai-model").value.trim(),
      });
      showToast(res.message || "AI provider updated.");
      await loadApp();
    } catch (err) {
      showToast(err.message);
    }
  });

  $("pa-ai-test-btn")?.addEventListener("click", async () => {
    const out = $("pa-ai-test-out");
    if (out) {
      out.textContent = "Testing live AI connection...";
      out.classList.remove("hidden");
    }
    try {
      const res = await api("/api/platform-admin/ai-test", "POST", {});
      if (out) {
        out.innerHTML = `<strong style="color:var(--sage-dark);">Connected (${esc(res.source)}):</strong> ${esc(res.sample_reply)}`;
      }
    } catch (err) {
      if (out) {
        out.innerHTML = `<strong style="color:var(--danger);">Not connected:</strong> ${esc(err.message)}`;
      }
    }
  });
  wireAdminFeedbackInbox(el, "pa");
}

/* ---------------- MODALS ---------------- */
function openOnboardingModal() {
  const { user, circles } = state.data;
  $("onb-display").value = user.display_name || "QuietCedar_01";
  const current = new Set((user.interests || "").split(",").map((s) => s.trim()));
  $("onb-interests").innerHTML = circles
    .map(
      (c) =>
        `<button type="button" class="chip-toggle ${current.has(c.name) ? "selected" : ""}" data-int="${esc(c.name)}"><span class="onb-chip-ico" aria-hidden="true">${CIRCLE_ICONS[c.name] || ""}</span><span>${esc(c.name)}</span></button>`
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
}

/* ---------------- GLOBAL EVENTS ---------------- */
function bindEvents() {
  $("tab-signin").onclick = () => openAuthPortal("signin");
  $("tab-register").onclick = () => openAuthPortal("register");
  if ($("tab-onboard")) $("tab-onboard").onclick = () => openAuthPortal("onboard");

  $("reg-campus-trigger")?.addEventListener("click", (e) => {
    e.stopPropagation();
    const panel = $("reg-campus-panel");
    if (!panel) return;
    const opening = panel.classList.contains("hidden");
    panel.classList.toggle("hidden", !opening);
    $("reg-campus-trigger").setAttribute("aria-expanded", String(opening));
    if (opening) {
      if (state.data?.campuses) renderRegCampusDropdownList(state.data.campuses);
      setTimeout(() => $("reg-campus-search")?.focus(), 20);
    }
  });

  $("reg-campus-panel")?.addEventListener("click", (e) => e.stopPropagation());

  $("reg-campus-search")?.addEventListener("input", () => {
    if (state.data?.campuses) renderRegCampusDropdownList(state.data.campuses);
  });

  $("reg-campus")?.addEventListener("change", () => {
    updateRegCampusLabel();
  });

  $("landing-campus-filter")?.addEventListener("input", renderLandingCampuses);

  $("co-logo-file")?.addEventListener("change", (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 200 * 1024) {
      showToast("Logo image should be smaller than 200 KB.");
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      uploadedCoLogoDataUrl = String(reader.result || "");
      const thumb = $("co-logo-preview");
      if (thumb) {
        thumb.src = uploadedCoLogoDataUrl;
        thumb.classList.remove("hidden");
      }
    };
    reader.readAsDataURL(file);
  });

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
  bindPasswordEye("toggle-signin-pwd", "signin-password");
  bindPasswordEye("toggle-reg-pwd", "reg-password");
  bindPasswordEye("toggle-reg-pwd2", "reg-confirm-password");
  bindPasswordEye("toggle-forgot-pwd1", "forgot-new-pwd");
  bindPasswordEye("toggle-forgot-pwd2", "forgot-confirm-pwd");

  $("reg-password")?.addEventListener("input", (e) => {
    const wrap = $("reg-pwd-strength");
    if (wrap) wrap.classList.toggle("hidden", !e.target.value);
    updatePasswordStrength(e.target.value, $("reg-pwd-strength-fill"), $("reg-pwd-strength-label"));
  });

  // Global [data-goto] delegation so buttons like "Platform Admin Console ->" work on every view
  document.addEventListener("click", (e) => {
    const gotoBtn = e.target instanceof Element ? e.target.closest("[data-goto]") : null;
    if (gotoBtn && state.data?.authenticated) {
      const dest = gotoBtn.dataset.goto;
      if (dest) switchView(dest);
    }
  });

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
    $("forgot-identifier").value = ($("signin-identifier")?.value || "").trim();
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
      $("forgot-demo-otp-box").classList.add("hidden");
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
      await loadApp({ resetView: true, pushRoute: true });
    } catch (err) {
      $("forgot-error").textContent = err.message;
      $("forgot-error").classList.remove("hidden");
    } finally {
      state.authBusy = false;
      setButtonLoading(resetBtn, false);
    }
  };

  // Sign In Form Handler (Bug #1 Fix: isolated inputs + case-insensitive email match)
  $("signin-form").onsubmit = async (e) => {
    e.preventDefault();
    if (state.authBusy) return;
    $("signin-error").classList.add("hidden");
    const submitBtn = $("signin-submit-btn");
    const ident = $("signin-identifier").value.trim();
    const pwd = $("signin-password").value;
    if (ident.length < 3 || pwd.length < 4) {
      $("signin-error").textContent = "Enter your email/username and password (4+ characters).";
      $("signin-error").classList.remove("hidden");
      return;
    }
    state.authBusy = true;
    setButtonLoading(submitBtn, true, "Signing in...");
    try {
      const authRes = await api("/api/auth/login", "POST", {
        identifier: ident,
        password: pwd,
        remember_me: Boolean($("signin-remember")?.checked ?? true),
      });
      if (!authRes?.authenticated) throw new Error("Could not establish session.");
      state.leftAnonIds.clear();
      state.readNotifIds.clear();
      showToast("Signed in successfully.");
      await loadApp({ openMoodAfter: true, resetView: true, targetView: authRes.landing_view || "home", pushRoute: true });
    } catch (err) {
      if (err.code === "account_not_found") {
        $("signin-error").innerHTML = `${esc(err.message)} <button id="go-create-from-err" type="button" style="background:none;border:none;color:var(--terra-dark);font-weight:700;text-decoration:underline;cursor:pointer;padding:0 2px;">Create an account</button>`;
        $("go-create-from-err").onclick = () => {
          openAuthPortal("register");
          if (ident.includes("@")) $("reg-email").value = ident;
          else $("reg-username").value = ident;
        };
      } else {
        $("signin-error").textContent = err.message;
      }
      $("signin-error").classList.remove("hidden");
    } finally {
      state.authBusy = false;
      setButtonLoading(submitBtn, false);
    }
  };

  const startOtpCountdown = (sec = 45) => {
    if (state.otpTimer) clearInterval(state.otpTimer);
    let left = Math.max(0, Number(sec) || 45);
    const btn = $("verify-otp-resend-btn");
    if (!btn) return;
    const tick = () => {
      if (left <= 0) {
        clearInterval(state.otpTimer);
        state.otpTimer = null;
        btn.disabled = false;
        btn.textContent = "Resend OTP";
      } else {
        btn.disabled = true;
        btn.textContent = `Resend OTP (${left}s)`;
        left -= 1;
      }
    };
    tick();
    state.otpTimer = setInterval(tick, 1000);
  };

  const showPendingOtpPanel = (res, rawEmail) => {
    state.pendingReg = {
      token: res.verification_token,
      email: res.email || rawEmail,
      maskedEmail: res.masked_email || rawEmail,
    };
    $("register-form").classList.add("hidden");
    $("verify-otp-panel").classList.remove("hidden");
    $("verify-otp-email").textContent = res.masked_email || rawEmail;
    $("verify-otp-input").value = "";
    $("verify-otp-error").classList.add("hidden");
    $("verify-otp-demo-box").classList.add("hidden");
    startOtpCountdown(res.cooldown_seconds || 45);
    $("verify-otp-input")?.focus();
  };

  // Student Registration Form Handler (EMAIL -> OTP VERIFICATION -> ACCOUNT CREATION -> LOGIN)
  $("register-form").onsubmit = async (e) => {
    e.preventDefault();
    if (state.authBusy) return;
    $("register-error").classList.add("hidden");
    const submitBtn = $("register-submit-btn");
    const fullName = ($("reg-fullname")?.value || "").trim();
    const email = $("reg-email").value.trim();
    const username = $("reg-username").value.trim();
    const pwd = $("reg-password").value;
    const confirmPwd = $("reg-confirm-password")?.value ?? pwd;
    if (!email.includes("@")) {
      $("register-error").textContent = "Please enter a valid email address.";
      $("register-error").classList.remove("hidden");
      return;
    }
    if (pwd.length < 4) {
      $("register-error").textContent = "Password must be at least 4 characters.";
      $("register-error").classList.remove("hidden");
      return;
    }
    if (pwd !== confirmPwd) {
      $("register-error").textContent = "Password and Confirm Password do not match.";
      $("register-error").classList.remove("hidden");
      return;
    }
    state.authBusy = true;
    setButtonLoading(submitBtn, true, "Sending verification code...");
    try {
      const campusVal = $("reg-campus")?.value;
      const payload = {
        full_name: fullName,
        email,
        username,
        password: pwd,
        confirm_password: confirmPwd,
        display_name: $("reg-display").value.trim() || fullName,
        role: $("reg-role")?.value || "student",
        ...(campusVal === "__new__"
          ? {
              new_campus_name: $("reg-new-campus-name").value.trim(),
              new_campus_city: $("reg-new-campus-city").value.trim(),
            }
          : { campus_id: Number(campusVal || 1) }),
      };
      const regRes = await api("/api/auth/register", "POST", payload);
      if (!regRes?.verification_token) throw new Error("Could not initiate email verification.");
      showPendingOtpPanel(regRes, email);
      showToast(`Verification code sent to ${regRes.masked_email || email}.`);
    } catch (err) {
      if (err?.code === "moderation_blocked") {
        openSafetyShieldModal({ category: err.flaggedCategory, message: err.message, retryEl: $("reg-display") });
      }
      $("register-error").textContent = err.message;
      $("register-error").classList.remove("hidden");
    } finally {
      state.authBusy = false;
      setButtonLoading(submitBtn, false);
    }
  };

  $("verify-otp-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (state.authBusy || !state.pendingReg?.token) return;
    $("verify-otp-error").classList.add("hidden");
    const btn = $("verify-otp-submit-btn");
    state.authBusy = true;
    setButtonLoading(btn, true, "Verifying...");
    try {
      const res = await api("/api/auth/register/verify", "POST", {
        verification_token: state.pendingReg.token,
        otp: $("verify-otp-input").value.trim(),
      });
      if (!res?.account_created) throw new Error("Email verification failed.");
      if (state.otpTimer) {
        clearInterval(state.otpTimer);
        state.otpTimer = null;
      }
      const verifiedEmail = res.email || state.pendingReg.email;
      state.pendingReg = null;
      setAuthTab("signin");
      if ($("signin-identifier")) $("signin-identifier").value = verifiedEmail;
      if ($("signin-password")) $("signin-password").value = "";
      $("signin-password")?.focus();
      showToast(res.message || "Email verified and account created! Please sign in.");
    } catch (err) {
      $("verify-otp-error").textContent = err.message;
      $("verify-otp-error").classList.remove("hidden");
    } finally {
      state.authBusy = false;
      setButtonLoading(btn, false);
    }
  });

  $("verify-otp-resend-btn")?.addEventListener("click", async () => {
    if (!state.pendingReg?.token) return;
    $("verify-otp-error").classList.add("hidden");
    try {
      const res = await api("/api/auth/register/resend", "POST", {
        verification_token: state.pendingReg.token,
      });
      showPendingOtpPanel({ ...res, verification_token: state.pendingReg.token, email: state.pendingReg.email }, state.pendingReg.email);
      showToast("A fresh 6-digit verification code has been sent.");
    } catch (err) {
      $("verify-otp-error").textContent = err.message;
      $("verify-otp-error").classList.remove("hidden");
    }
  });

  $("verify-otp-back-btn")?.addEventListener("click", () => {
    if (state.otpTimer) {
      clearInterval(state.otpTimer);
      state.otpTimer = null;
    }
    $("verify-otp-panel").classList.add("hidden");
    $("register-form").classList.remove("hidden");
  });

  // Institutional College Onboarding Handler
  $("college-onboard-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (state.authBusy) return;
    $("co-error").classList.add("hidden");
    const submitBtn = $("co-submit-btn");
    state.authBusy = true;
    setButtonLoading(submitBtn, true, "Submitting application...");
    try {
      const payload = {
        college_name: $("co-name").value.trim(),
        city: $("co-city").value.trim(),
        kind: $("co-kind").value.trim() || "College / University",
        domain: $("co-domain").value.trim(),
        website: $("co-website").value.trim(),
        logo_url: uploadedCoLogoDataUrl || $("co-logo-url").value.trim(),
        description: $("co-desc").value.trim(),
        admin_name: $("co-admin-name").value.trim(),
        admin_designation: $("co-admin-desig").value.trim() || "Dean / Coordinator",
        admin_email: $("co-admin-email").value.trim(),
        support_email: $("co-admin-email").value.trim(),
        admin_password: $("co-admin-pwd").value,
      };
      const res = await api("/api/institutions/register-request", "POST", payload);
      if (!res?.authenticated) throw new Error("Could not submit institution request.");
      uploadedCoLogoDataUrl = "";
      showToast("College onboarding request submitted (Pending Verification).");
      await loadApp({ resetView: true, targetView: "college-admin", pushRoute: true });
    } catch (err) {
      $("co-error").textContent = err.message;
      $("co-error").classList.remove("hidden");
    } finally {
      state.authBusy = false;
      setButtonLoading(submitBtn, false);
    }
  });

  // Reviewer Quick Multi-Campus & Admin Access Pills
  document.querySelectorAll(".quick-role-login").forEach((btn) => {
    btn.onclick = async () => {
      if (state.authBusy) return;
      state.authBusy = true;
      const roleLabel = btn.textContent.trim();
      setButtonLoading(btn, true, "Signing in...");
      try {
        const res = await api("/api/auth/login", "POST", { identifier: btn.dataset.u, password: btn.dataset.p });
        if (!res?.authenticated) throw new Error("Quick sign-in failed.");
        state.leftAnonIds.clear();
        state.readNotifIds.clear();
        showToast(`Signed in as ${roleLabel}.`);
        await loadApp({ resetView: true, targetView: res.landing_view || "home", pushRoute: true });
      } catch (err) {
        showToast(err.message);
      } finally {
        state.authBusy = false;
        setButtonLoading(btn, false);
      }
    };
  });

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
      await loadApp({ openMoodAfter: true, resetView: true, targetView: "home", pushRoute: true });
      showToast("Demo account ready—valid for 24 hours, then auto-deleted.");
    } catch (err) {
      if ($("signin-error") && !$("auth-portal")?.classList.contains("hidden")) {
        $("signin-error").textContent = err.message;
        $("signin-error").classList.remove("hidden");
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
      await loadApp({ resetView: true, targetView, pushRoute: true });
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
  if ($("landing-onboard-top")) $("landing-onboard-top").onclick = () => openAuthPortal("onboard");
  if ($("hero-onboard-btn")) $("hero-onboard-btn").onclick = () => openAuthPortal("onboard");
  if ($("landing-onboard-college-btn")) $("landing-onboard-college-btn").onclick = () => openAuthPortal("onboard");
  if ($("landing-bottom-onboard")) $("landing-bottom-onboard").onclick = () => openAuthPortal("onboard");
  if ($("landing-bottom-join")) $("landing-bottom-join").onclick = () => openAuthPortal("register");
  if ($("auth-back-landing")) $("auth-back-landing").onclick = () => openLandingShowcase({ pushHistory: true });
  if ($("landing-brand-btn")) $("landing-brand-btn").onclick = () => openLandingShowcase({ pushHistory: true });

  const doSignOut = async () => {
    sessionStorage.removeItem("mindspace_mood_seen");
    state.leftAnonIds.clear();
    state.readNotifIds.clear();
    state.anonSearch = "";
    await api("/api/auth/logout", "POST", {});
    await loadApp({ forceLanding: true });
    showToast("Signed out cleanly.");
  };

  if ($("landing-goto-dashboard")) {
    $("landing-goto-dashboard").onclick = () => switchView(getDefaultDashboardView(), { pushHistory: true });
  }
  if ($("landing-member-logout")) $("landing-member-logout").onclick = doSignOut;
  if ($("sidebar-landing-btn")) $("sidebar-landing-btn").onclick = () => openLandingShowcase({ pushHistory: true });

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
    await loadApp({ forceLanding: true });
    openAuthPortal("register");
  };

  $("logout-btn").onclick = doSignOut;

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

  $("brand-home-btn").onclick = () => switchView(getDefaultDashboardView());
  document.addEventListener("click", () => {
    document.querySelectorAll(".more-menu").forEach((m) => m.classList.add("hidden"));
    $("notif-popover")?.classList.add("hidden");
    $("reg-campus-panel")?.classList.add("hidden");
    $("reg-campus-trigger")?.setAttribute("aria-expanded", "false");
  });

  $("edit-close-x").onclick = () => $("edit-post-modal").classList.add("hidden");
  $("edit-cancel-btn").onclick = () => $("edit-post-modal").classList.add("hidden");
  $("edit-post-form").onsubmit = async (e) => {
    e.preventDefault();
    if (!editContext) return;
    const pre = clientCheckModeration(`${$("edit-title-input").value} ${$("edit-extra-input").value} ${$("edit-body-input").value}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("edit-body-input") });
      return;
    }
    try {
      if (editContext.kind === "admin_edit") {
        await api("/api/admin/content/edit", "POST", {
          content_type: editContext.contentType,
          content_id: editContext.contentId,
          title: $("edit-title-input").value,
          extra: $("edit-extra-input").value,
          body: $("edit-body-input").value,
        });
      } else if (editContext.kind === "campus") {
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
        editContext.kind === "admin_edit"
          ? `${editContext.itemLabel || "Content"} updated by Admin.`
          : editContext.kind.endsWith("_reply")
          ? "Comment updated."
          : "Post updated."
      );
      await loadApp();
    } catch (err) {
      handleActionError(err, $("edit-body-input"));
    }
  };

  const closeShieldModal = () => $("shield-modal")?.classList.add("hidden");
  $("shield-close-x") && ($("shield-close-x").onclick = closeShieldModal);
  $("shield-edit-btn") && ($("shield-edit-btn").onclick = () => {
    closeShieldModal();
    if (shieldRetryEl && typeof shieldRetryEl.focus === "function") {
      shieldRetryEl.focus();
    }
  });
  $("shield-reflect-btn") && ($("shield-reflect-btn").onclick = () => {
    const draft = shieldRetryEl && "value" in shieldRetryEl ? String(shieldRetryEl.value || "").trim() : "";
    closeShieldModal();
    if ($("edit-post-modal") && !$("edit-post-modal").classList.contains("hidden")) {
      $("edit-post-modal").classList.add("hidden");
    }
    switchView("reflect");
    setTimeout(() => {
      const box = $("ref-text");
      if (box) {
        if (draft && !box.value.trim()) box.value = draft;
        box.focus();
      }
    }, 60);
  });
  $("shield-modal")?.addEventListener("click", (e) => {
    if (e.target === $("shield-modal")) closeShieldModal();
  });

  const closeAdminDeleteModal = () => $("admin-delete-modal")?.classList.add("hidden");
  $("admin-delete-close-x") && ($("admin-delete-close-x").onclick = closeAdminDeleteModal);
  $("admin-delete-cancel-btn") && ($("admin-delete-cancel-btn").onclick = closeAdminDeleteModal);
  $("admin-delete-confirm-btn") && ($("admin-delete-confirm-btn").onclick = async () => {
    if (!adminDeleteContext) return;
    const reason = ($("admin-delete-reason")?.value || "").trim();
    if (reason.length < 3) {
      $("admin-delete-error").textContent = "Please select a violation preset or type a reason (minimum 3 characters).";
      $("admin-delete-error").classList.remove("hidden");
      $("admin-delete-reason")?.focus();
      return;
    }
    const btn = $("admin-delete-confirm-btn");
    setButtonLoading(btn, true, "Deleting...");
    try {
      await api("/api/admin/content/delete", "POST", {
        content_type: adminDeleteContext.contentType,
        content_id: adminDeleteContext.contentId,
        reason,
      });
      closeAdminDeleteModal();
      showToast(`${adminDeleteContext.itemLabel || "Item"} deleted by Admin & reason posted.`);
      adminDeleteContext = null;
      await loadApp();
    } catch (err) {
      $("admin-delete-error").textContent = err.message;
      $("admin-delete-error").classList.remove("hidden");
    } finally {
      setButtonLoading(btn, false);
    }
  });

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

  const closePwdConfirm = () => $("password-confirm-modal")?.classList.add("hidden");
  $("pwd-confirm-close-x")?.addEventListener("click", closePwdConfirm);
  $("pwd-confirm-cancel-btn")?.addEventListener("click", closePwdConfirm);
  bindPasswordEye("toggle-pwd-confirm", "pwd-confirm-input");
  $("pwd-confirm-form")?.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!pwdConfirmCallback) return;
    $("pwd-confirm-error").classList.add("hidden");
    if (!$("pwd-confirm-final-wrap").classList.contains("hidden") && !$("pwd-confirm-final-check").checked) {
      $("pwd-confirm-error").textContent = "Please check the final confirmation box to proceed.";
      $("pwd-confirm-error").classList.remove("hidden");
      return;
    }
    const btn = $("pwd-confirm-submit-btn");
    setButtonLoading(btn, true, "Verifying...");
    try {
      await pwdConfirmCallback($("pwd-confirm-input").value);
      closePwdConfirm();
    } catch (err) {
      $("pwd-confirm-error").textContent = err.message;
      $("pwd-confirm-error").classList.remove("hidden");
    } finally {
      setButtonLoading(btn, false);
    }
  });

  const closeAnnModal = () => $("announcement-detail-modal")?.classList.add("hidden");
  $("ann-modal-close-x")?.addEventListener("click", closeAnnModal);
  $("ann-modal-close-btn")?.addEventListener("click", closeAnnModal);

  $("demo-explorer-exit")?.addEventListener("click", async () => {
    await api("/api/demo-explore/exit", "POST", {});
    await loadApp({ resetView: true, targetView: "pending-approval", pushRoute: true });
  });
  $("demo-explorer-enter-real")?.addEventListener("click", async () => {
    await api("/api/approval-welcome/ack", "POST", { exit_demo: true }).catch(() => {});
    await loadApp({ resetView: true, pushRoute: true });
  });
  $("welcome-modal-dismiss")?.addEventListener("click", async () => {
    $("approval-welcome-modal")?.classList.add("hidden");
    await api("/api/approval-welcome/ack", "POST", { exit_demo: false }).catch(() => {});
  });
  $("welcome-modal-enter")?.addEventListener("click", async () => {
    $("approval-welcome-modal")?.classList.add("hidden");
    await api("/api/approval-welcome/ack", "POST", { exit_demo: true }).catch(() => {});
    await loadApp({ resetView: true, pushRoute: true });
  });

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

  const previewNavigationSelector = ".nav-item, #brand-home-btn, #sidebar-landing-btn, #landing-goto-dashboard, #landing-member-logout, #open-mobile-nav, #close-mobile-nav, #urgent-help-btn, #logout-btn, #nudge-open-support, #nudge-dismiss, #preview-action-close-x, #preview-action-keep-browsing, #preview-action-signin, #preview-banner-signin, #notif-bell-btn, #notif-mark-read, .notif-pop-item, #anon-search-input, #anon-clear-filters, [data-goto], [data-cat], [data-atopic], [data-filter-circle], [data-bfilter]";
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
  };
  $("exit-quick-hide").onclick = () => {
    $("quick-hide-screen").classList.add("hidden");
  };

  // Clean History API popstate routing across /, /login, /register, /onboard-college, and authenticated views
  window.addEventListener("popstate", () => {
    if (!$("quick-hide-screen").classList.contains("hidden")) {
      $("quick-hide-screen").classList.add("hidden");
    }
    if (!$("mood-modal").classList.contains("hidden")) {
      $("mood-modal").classList.add("hidden");
    }
    const route = parseCurrentRoute();
    const isAuth = Boolean(state.data?.authenticated && state.data?.user);
    if (!isAuth) {
      if (route.kind === "auth") {
        openAuthPortal(route.mode || "signin", { pushHistory: false });
      } else {
        openLandingShowcase({ pushHistory: false });
      }
      return;
    }
    if (route.kind === "landing") {
      openLandingShowcase({ pushHistory: false });
    } else if (route.kind === "app" && VALID_APP_VIEWS.has(route.view)) {
      switchView(route.view, { pushHistory: false });
    } else {
      switchView(getDefaultDashboardView(), { pushHistory: false });
    }
  });

  $("onboarding-form").onsubmit = async (e) => {
    e.preventDefault();
    const ints = [...$("onb-interests").querySelectorAll(".chip-toggle.selected")].map((b) => b.dataset.int).join(",");
    const pre = clientCheckModeration(`${$("onb-display").value} ${ints}`);
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: $("onb-display") });
      return;
    }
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
      handleActionError(err, $("onb-display"));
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
  };
  $("mood-skip-btn").onclick = skipMood;
  $("mood-skip-x").onclick = skipMood;

  $("mood-save-btn").onclick = async () => {
    if (!state.selectedMood) return;
    const noteEl = $("mood-note");
    const pre = clientCheckModeration(noteEl?.value || "");
    if (pre) {
      openSafetyShieldModal({ ...pre, retryEl: noteEl });
      return;
    }
    try {
      const res = await api("/api/checkin", "POST", {
        mood: state.selectedMood,
        note: noteEl.value,
      });
      sessionStorage.setItem("mindspace_mood_seen", "1");
      $("mood-modal").classList.add("hidden");
      if (res.show_helpline_nudge) showHelplineNudge();
      showToast("Homepage personalized for how you feel today.");
      await loadApp();
    } catch (err) {
      handleActionError(err, noteEl);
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

function updateDeviceClass() {
  const w = window.innerWidth || document.documentElement.clientWidth || 1280;
  document.body.classList.remove("device-mobile", "device-tablet", "device-desktop");
  if (w < 640) {
    document.body.classList.add("device-mobile");
  } else if (w <= 1024) {
    document.body.classList.add("device-tablet");
  } else {
    document.body.classList.add("device-desktop");
    $("sidebar")?.classList.remove("open");
  }
}

document.addEventListener("DOMContentLoaded", () => {
  updateDeviceClass();
  window.addEventListener("resize", updateDeviceClass);
  window.addEventListener("orientationchange", updateDeviceClass);
  document.addEventListener("click", async (e) => {
    const verifyBtn = e.target.closest("[data-verify-email-btn]");
    if (verifyBtn) {
      const otpInput = verifyBtn.closest(".pending-member-banner")?.querySelector("#banner-email-otp");
      const otp = (otpInput?.value || "").trim();
      try {
        await api("/api/auth/verify-email", "POST", { otp });
        state.pendingEmailOtp = "";
        showToast("Email verified!");
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
      return;
    }
    const resendBtn = e.target.closest("[data-resend-email-btn]");
    if (resendBtn) {
      try {
        const res = await api("/api/auth/resend-verify-email", "POST", {});
        state.pendingEmailOtp = res.demo_otp || "";
        showToast(
          res.demo_otp
            ? `New verification code: ${res.demo_otp} (local preview)`
            : "A new verification code was sent to your email."
        );
        await loadApp();
      } catch (err) {
        showToast(err.message);
      }
    }
  });
  bindEvents();
  initLandingReveal();
  loadApp().catch((err) => showToast(err.message));
});
