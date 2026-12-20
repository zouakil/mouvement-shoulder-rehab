/* Clinical Rehab Studio Frontend (Lucide Icons + Chart.js + Live Synced Willy) */
const I18N = {
  en: {
    authHelloTitle: "Hi, I'm Willy!",
    authHelloSub: "I'll guide you through today's session. Type your code, or tap First time here.",
    signupHelloTitle: "Nice to meet you!",
    signupHelloSub: "Just a few questions so I can set things up for you.",
    watchChip: "Watch first",
    exerciseWord: "Exercise",
    of: "of",
    exAbdTitle: "Arm out to the side",
    exFlxTitle: "Arm forward",
    anyHeight: "Any comfortable height counts.",
    ex1DonePrefix: "First exercise done:",
    peakWord: "highest",
    skippedWord: "Skipped",
    painWord: "Pain",
    qualityGood: "Well done",
    qualityFix: "Can be smoother",
    qualityUnknown: "Recorded",
    restSaved: "Saved for your physio",
    stepsAbduction: ["Face the camera, with your shoulder and elbow in view.", "Lift your arm out to the side, only as high as is comfortable.", "Pause a second at the top, then lower slowly."],
    stepsFlexionLast: ["Lift your arm forward, only as high as is comfortable.", "Pause a second at the top, then lower slowly."],
    stepPain: "Check-in",
    stepEx1: "Arm to the side",
    stepEx2: "Arm forward",
    stepSummary: "Done",
    switchUser: "Sign out",
    existingUserTab: "I have a code",
    newUserTab: "First time here",
    enterCodeLabel: "Your 6-digit code",
    signInBtn: "Let's go",
    quickDemoLabel: "Demo accounts",
    fullName: "Your name",
    age: "Age",
    sexLabel: "Your body guide",
    sexMale: "Man",
    sexFemale: "Woman",
    armLabel: "Which shoulder are we working on?",
    armRight: "Right",
    armLeft: "Left",
    postureLabel: "You usually exercise",
    seatedYes: "Seated",
    seatedNo: "Standing",
    reasonLabel: "What happened to your shoulder? (optional)",
    createProfileBtn: "Create my profile",
    accountReadyTitle: "Welcome aboard!",
    accountReadySub: "This is your personal code. Write it down: you'll use it to come back.",
    continueToPain: "Continue",
    sessionPostureTitle: "Today you're",
    painLow: "0–3 · Mild",
    painMid: "4–6 · Moderate",
    painHigh: "7–10 · Strong",
    highPainTitle: "That's quite a lot of pain",
    highPainBody: "Resting today is usually the better choice. If you'd still like to move, we'll go extra gently.",
    stopToday: "Rest today",
    continueGently: "Go gently",
    confirmPainBtn: "Continue",
    confirmPostPainBtn: "See my results",
    painBeforeTitle: "How much does your shoulder hurt right now?",
    painBeforeSub: "0 means no pain at all, 10 the worst you can imagine.",
    painAfterTitle: "And now, after the exercises?",
    painAfterSub: "Same scale: 0 is no pain, 10 the worst you can imagine.",
    redoCheckinBtn: "Answer again",
    finishLogoutBtn: "Finish",
    startExerciseBtn: "I'm ready",
    redoEx1Btn: "Redo the first exercise",
    gentleBadge: "Gentle pace",
    mirrorBtn: "Mirror",
    calDoneToast: "Calibrated! Lift when ready",
    recordedToast: "Peak Recorded! Lower slowly",
    notCountedToast: "Not counted: pause at the top",
    notCountedSmall: "Not counted: lift a little more",
    phaseRest: "Rest",
    phaseLift: "Lift",
    phaseHold: "Pause",
    phaseLower: "Lower",
    cameraWarning: "Camera problem",
    pauseBtn: "Pause",
    resumeBtn: "Resume",
    recalBtn: "Recalibrate",
    nextBtn: "Skip",
    hurtBtn: "Feel Pain",
    summaryEyebrow: "TODAY'S SESSION",
    patientNoteTitle: "A word from Willy",
    exportPdfBtn: "Download the report for my physio",
    physioRowTitle: "For your physiotherapist",
    physioRowSub: "Your measures, the trend and the points to check, in one PDF.",
    reportLoadingTitle: "Willy is writing your report…",
    reportLoadingSub: "A few seconds: he compares today with your earlier sessions.",
    newSessionBtn: "New session",
    chartTitle: "Your progress",
    chartSub: "How high your arm went, session after session",
    ex1Name: "Arm to the side",
    ex2Name: "Arm forward",
    repWord: "Rep",
    repsWord: "reps",
    noPriorRecord: "First time: go as high as is comfortable. That becomes your starting point.",
    priorRecordPrefix: "Last time:",
    manLabel: "Man",
    womanLabel: "Woman",
    rightShort: "Right arm",
    leftShort: "Left arm",
    exportDone: "Report saved in:",
  },
  fr: {
    authHelloTitle: "Bonjour, je suis Willy !",
    authHelloSub: "Je vous accompagne pendant la séance. Entrez votre code, ou touchez Première fois.",
    signupHelloTitle: "Ravi de vous rencontrer !",
    signupHelloSub: "Quelques questions pour que je prépare tout pour vous.",
    watchChip: "Regardez d'abord",
    exerciseWord: "Exercice",
    of: "sur",
    exAbdTitle: "Bras sur le côté",
    exFlxTitle: "Bras devant",
    anyHeight: "Toute hauteur confortable compte.",
    ex1DonePrefix: "Premier exercice terminé :",
    peakWord: "maximum",
    skippedWord: "Passé",
    painWord: "Douleur",
    qualityGood: "Bien fait",
    qualityFix: "Peut être plus fluide",
    qualityUnknown: "Enregistré",
    restSaved: "Enregistré pour votre kiné",
    stepsAbduction: ["Placez-vous face à la caméra, épaule et coude visibles.", "Levez le bras sur le côté, seulement jusqu'où c'est confortable.", "Marquez une seconde de pause en haut, puis redescendez doucement."],
    stepsFlexionLast: ["Levez le bras devant vous, seulement jusqu'où c'est confortable.", "Marquez une seconde de pause en haut, puis redescendez doucement."],
    stepPain: "Accueil",
    stepEx1: "Bras sur le côté",
    stepEx2: "Bras devant",
    stepSummary: "Bilan",
    switchUser: "Se déconnecter",
    existingUserTab: "J'ai un code",
    newUserTab: "Première fois",
    enterCodeLabel: "Votre code à 6 chiffres",
    signInBtn: "C'est parti",
    quickDemoLabel: "Comptes de démonstration",
    fullName: "Votre nom",
    age: "Âge",
    sexLabel: "Votre silhouette guide",
    sexMale: "Homme",
    sexFemale: "Femme",
    armLabel: "Quelle épaule travaillons-nous ?",
    armRight: "Droite",
    armLeft: "Gauche",
    postureLabel: "Vous faites vos exercices",
    seatedYes: "Assis",
    seatedNo: "Debout",
    reasonLabel: "Que s'est-il passé à votre épaule ? (facultatif)",
    createProfileBtn: "Créer mon profil",
    accountReadyTitle: "Bienvenue !",
    accountReadySub: "Voici votre code personnel. Notez-le : il vous servira à revenir.",
    continueToPain: "Continuer",
    sessionPostureTitle: "Aujourd'hui, vous êtes",
    painLow: "0–3 · Légère",
    painMid: "4–6 · Modérée",
    painHigh: "7–10 · Forte",
    highPainTitle: "C'est une douleur assez forte",
    highPainBody: "Se reposer aujourd'hui est souvent le meilleur choix. Si vous voulez bouger quand même, on ira tout doucement.",
    stopToday: "Me reposer aujourd'hui",
    continueGently: "Y aller doucement",
    confirmPainBtn: "Continuer",
    confirmPostPainBtn: "Voir mon bilan",
    painBeforeTitle: "Quelle est votre douleur à l'épaule en ce moment ?",
    painBeforeSub: "0 : aucune douleur, 10 : la pire douleur imaginable.",
    painAfterTitle: "Et maintenant, après les exercices ?",
    painAfterSub: "Même échelle : 0 aucune douleur, 10 la pire imaginable.",
    redoCheckinBtn: "Répondre à nouveau",
    finishLogoutBtn: "Terminer",
    startExerciseBtn: "C'est parti",
    redoEx1Btn: "Refaire le premier exercice",
    gentleBadge: "Rythme doux",
    mirrorBtn: "Miroir",
    calDoneToast: "Calibrage prêt ! Levez quand vous voulez",
    recordedToast: "Maximum enregistré ! Redescendez",
    notCountedToast: "Non compté : marquez une pause en haut",
    notCountedSmall: "Non compté : levez un peu plus",
    phaseRest: "Repos",
    phaseLift: "Levez",
    phaseHold: "Pause",
    phaseLower: "Baissez",
    cameraWarning: "Problème de caméra",
    pauseBtn: "Pause",
    resumeBtn: "Reprendre",
    recalBtn: "Recalibrer",
    nextBtn: "Passer",
    hurtBtn: "J'ai mal",
    summaryEyebrow: "SÉANCE DU JOUR",
    patientNoteTitle: "Le mot de Willy",
    exportPdfBtn: "Télécharger le bilan pour mon kiné",
    physioRowTitle: "Pour votre kinésithérapeute",
    physioRowSub: "Vos mesures, l'évolution et les points à vérifier, dans un PDF.",
    reportLoadingTitle: "Willy rédige votre bilan…",
    reportLoadingSub: "Quelques secondes : il compare aujourd'hui avec vos séances précédentes.",
    newSessionBtn: "Nouvelle séance",
    chartTitle: "Votre progression",
    chartSub: "La hauteur atteinte par votre bras, séance après séance",
    ex1Name: "Bras sur le côté",
    ex2Name: "Bras devant",
    repWord: "Rép.",
    repsWord: "rép.",
    noPriorRecord: "Première fois : montez jusqu'où c'est confortable. Ce sera votre point de départ.",
    priorRecordPrefix: "La dernière fois :",
    manLabel: "Homme",
    womanLabel: "Femme",
    rightShort: "Bras droit",
    leftShort: "Bras gauche",
    exportDone: "Bilan enregistré dans :",
  },
};

let state = null;
let selectedPain = null;  // nothing picked for the patient: their own answer each time
let sessionSeated = true;
let signupFormState = { sex: "male", arm: "right", seated: true };
let ws = null;
let chartInstance = null;
let lastChartSignature = "";
let lastIconKey = "";
let lastRepsKey = "";
let lastCameraKey = "";
let lastPreviewKey = "";
let lastSummaryKey = "";
let lastPainPostureSyncedStage = "";
let lastLang = "";
let lastBannerKind = "";
let willyDecodeSeq = 0;
let willyShownUri = "";

/* Set text only when it really changed; optionally fade the new text in (no per-frame flicker). */
function setText(el, text, animate = false) {
  if (!el) return;
  const next = text == null ? "" : String(text);
  if (el.textContent === next) return;
  el.textContent = next;
  if (animate) {
    el.classList.remove("swap-in");
    void el.offsetWidth; // restart the animation
    el.classList.add("swap-in");
  }
}

function setHidden(el, hidden) {
  if (el && el.classList.contains("hidden") !== Boolean(hidden)) el.classList.toggle("hidden", Boolean(hidden));
}

function refreshIcons() {
  if (window.lucide && typeof window.lucide.createIcons === "function") {
    window.lucide.createIcons();
  }
}

async function post(url, body = {}) {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Request failed");
  return data;
}

function t(key) {
  const lang = state?.language === "fr" ? "fr" : "en";
  return I18N[lang][key] ?? I18N.en[key] ?? key;
}

function applyStaticTranslations() {
  const lang = state?.language || "en";
  if (lang === lastLang) return; // only when the language changes, not 12 times a second
  lastLang = lang;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const key = el.dataset.i18n;
    el.textContent = t(key);
  });
  document.getElementById("langLabel").textContent = state?.language === "fr" ? "EN" : "FR";
}

/* Decode Willy's next frame off-screen, then swap: the visible sprite never blanks between frames. */
function updateWillySprites(b64) {
  if (!b64) return;
  const uri = `data:image/png;base64,${b64}`;
  if (uri === willyShownUri) return;
  const seq = ++willyDecodeSeq;
  const probe = new Image();
  probe.src = uri;
  const apply = () => {
    if (seq !== willyDecodeSeq) return; // a newer frame arrived meanwhile
    willyShownUri = uri;
    document.querySelectorAll("[data-willy-img]").forEach((img) => {
      if (img.src !== uri) img.src = uri;
    });
  };
  if (probe.decode) probe.decode().then(apply, apply);
  else probe.onload = apply;
}

function buildPainButtons() {
  const grid = document.getElementById("painScaleGrid");
  if (grid.children.length === 11) return;
  grid.innerHTML = "";
  for (let i = 0; i <= 10; i++) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.dataset.val = String(i);
    const cls = i <= 3 ? "low" : i <= 6 ? "mid" : "high";
    btn.className = `pain-btn ${cls}`;
    btn.textContent = String(i);
    btn.onclick = () => {
      selectedPain = i;
      syncPainButtonsSelection();
    };
    grid.appendChild(btn);
  }
}

function syncPainButtonsSelection() {
  const grid = document.getElementById("painScaleGrid");
  buildPainButtons();
  Array.from(grid.children).forEach((btn) => {
    btn.classList.toggle("selected", Number(btn.dataset.val) === selectedPain);
  });
  document.getElementById("btnSubmitPain").disabled = selectedPain === null;
}

function syncPainPostureSelection() {
  const group = document.getElementById("segPainPosture");
  group.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.classList.toggle("active", (btn.dataset.val === "true") === Boolean(sessionSeated));
  });
}

function renderAccounts(accounts) {
  const grid = document.getElementById("demoAccountsGrid");
  grid.innerHTML = "";
  accounts.forEach((acc) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "demo-card";
    const sexTxt = acc.sex === "female" ? t("womanLabel") : t("manLabel");
    const armTxt = acc.arm === "left" ? t("leftShort") : t("rightShort");
    const abd = acc.abduction_best != null ? `${Math.round(acc.abduction_best)}°` : "--";
    const flx = acc.flexion_best != null ? `${Math.round(acc.flexion_best)}°` : "--";
    [["demo-code", `#${acc.code}`], ["demo-name", acc.name], ["demo-meta", `${sexTxt} · ${armTxt} · ${abd} / ${flx}`]]
      .forEach(([cls, text]) => {
        const div = document.createElement("div");
        div.className = cls;
        div.textContent = text;
        btn.appendChild(div);
      });
    btn.onclick = async () => {
      document.getElementById("codeInput").value = acc.code;
      try {
        renderState(await post("/api/auth/login", { code: acc.code }));
      } catch (e) {
        showLoginError(e.message);
      }
    };
    grid.appendChild(btn);
  });
}

function showLoginError(msg) {
  const el = document.getElementById("loginError");
  el.textContent = msg;
  el.classList.remove("hidden");
}

function renderProgressChart(history) {
  const sig = (state?.language || "") + JSON.stringify((history && history.sessions) || []);
  if (sig === lastChartSignature) return;
  lastChartSignature = sig;

  const container = document.getElementById("progressChartContainer");
  if (!history || !history.sessions || history.sessions.length === 0) {
    if (chartInstance) { chartInstance.destroy(); chartInstance = null; }
    container.innerHTML = `<div style="padding:70px;text-align:center;color:#64748b">No sessions recorded yet.</div>`;
    return;
  }

  const abdPts = history.sessions.filter((s) => s.exercise === "abduction" && s.best_peak_deg != null);
  const flxPts = history.sessions.filter((s) => s.exercise === "flexion" && s.best_peak_deg != null);
  if (!abdPts.length && !flxPts.length) {
    if (chartInstance) { chartInstance.destroy(); chartInstance = null; }
    container.innerHTML = `<div style="padding:70px;text-align:center;color:#64748b">No completed repetitions recorded yet.</div>`;
    return;
  }

  // One column per visit (the exercises done in one sitting), so a day without flexion leaves a
  // gap instead of shifting every later flexion point onto the wrong session.
  const visits = [...new Set([...abdPts, ...flxPts].map((p) => p.visit))].sort((a, b) => a - b);
  const dayOf = {};
  [...abdPts, ...flxPts].forEach((p) => { if (!(p.visit in dayOf)) dayOf[p.visit] = p.date; });
  const labels = visits.map((v) => {
    const d = dayOf[v] ? new Date(dayOf[v] + "T12:00:00") : null;
    return d && !isNaN(d) ? d.toLocaleDateString(state?.language === "fr" ? "fr-FR" : "en-GB", { day: "numeric", month: "short" }) : "";
  });
  const series = (pts) => visits.map((v) => {
    const p = pts.filter((q) => q.visit === v).pop();
    return p ? Math.round(p.best_peak_deg) : null;
  });

  if (window.Chart) {
    container.innerHTML = `<canvas id="progressChartCanvas"></canvas>`;
    const canvas = document.getElementById("progressChartCanvas");
    const ctx = canvas.getContext("2d");
    const gradTeal = ctx.createLinearGradient(0, 0, 0, 220);
    gradTeal.addColorStop(0, "rgba(15, 118, 110, 0.20)");
    gradTeal.addColorStop(1, "rgba(15, 118, 110, 0.0)");
    const gradIndigo = ctx.createLinearGradient(0, 0, 0, 220);
    gradIndigo.addColorStop(0, "rgba(67, 56, 202, 0.16)");
    gradIndigo.addColorStop(1, "rgba(67, 56, 202, 0.0)");

    if (chartInstance) chartInstance.destroy();
    chartInstance = new window.Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: [
          {
            label: t("ex1Name"),
            data: series(abdPts),
            spanGaps: true,
            borderColor: "#0f766e",
            backgroundColor: gradTeal,
            borderWidth: 3,
            pointRadius: 5,
            pointHoverRadius: 7,
            pointBackgroundColor: "#ffffff",
            pointBorderWidth: 3,
            tension: 0.35,
            fill: true,
          },
          {
            label: t("ex2Name"),
            data: series(flxPts),
            spanGaps: true,
            borderColor: "#4338ca",
            backgroundColor: gradIndigo,
            borderWidth: 3,
            pointRadius: 5,
            pointHoverRadius: 7,
            pointBackgroundColor: "#ffffff",
            pointBorderWidth: 3,
            tension: 0.35,
            fill: true,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: {
            backgroundColor: "#0f172a",
            padding: 10,
            cornerRadius: 8,
            callbacks: { label: (ctx) => ` ${ctx.dataset.label}: ${ctx.parsed.y}°` },
          },
        },
        scales: {
          x: { grid: { display: false }, ticks: { color: "#64748b", font: { size: 11, weight: "600" } } },
          y: {
            min: 0,
            max: 165,
            grid: { color: "#e5ecef" },
            ticks: { stepSize: 40, color: "#64748b", callback: (v) => `${v}°` },
          },
        },
      },
    });
    return;
  }

  const W = 860, H = 210, padL = 44, padR = 20, padT = 18, padB = 28;
  const xPos = (i, count) => count <= 1 ? padL + (W - padL - padR) / 2 : padL + (i / (Math.max(maxN, 2) - 1)) * (W - padL - padR);
  const yPos = (deg) => H - padB - (Math.min(160, Math.max(0, deg)) / 160) * (H - padT - padB);
  const gridLines = [0, 40, 80, 120, 160].map((d) => {
    const y = yPos(d);
    return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#e2e8f0" stroke-width="1"/>
            <text x="8" y="${y + 4}" font-size="11" fill="#64748b">${d}°</text>`;
  }).join("");
  const drawSeries = (pts, color) => {
    if (!pts.length) return "";
    const coords = pts.map((p, idx) => [xPos(idx, pts.length), yPos(p.best_peak_deg), p.best_peak_deg]);
    const path = coords.length > 1
      ? `<polyline fill="none" stroke="${color}" stroke-width="3" stroke-linecap="round" points="${coords.map((c) => `${c[0]},${c[1]}`).join(" ")}" />`
      : "";
    const dots = coords.map((c) => `<circle cx="${c[0]}" cy="${c[1]}" r="5" fill="#fff" stroke="${color}" stroke-width="3"/>
      <text x="${c[0]}" y="${c[1] - 10}" font-size="11" font-weight="700" text-anchor="middle" fill="${color}">${Math.round(c[2])}°</text>`).join("");
    return path + dots;
  };
  container.innerHTML = `<svg viewBox="0 0 ${W} ${H}" width="100%" height="100%">${gridLines}${drawSeries(abdPts, "#0f766e")}${drawSeries(flxPts, "#4338ca")}</svg>`;
}

const QUALITY_KEYS = { correct: "qualityGood", to_fix: "qualityFix", unknown: "qualityUnknown" };
let lastStage = "";
let authMode = "code";   // sign-in page: "code" (I have a code) or "signup" (first time here)

function showAuthMode() {
  const signup = authMode === "signup";
  document.getElementById("tabExisting").classList.toggle("active", !signup);
  document.getElementById("tabNew").classList.toggle("active", signup);
  document.getElementById("panelExisting").classList.toggle("hidden", signup);
  document.getElementById("panelSignup").classList.toggle("hidden", !signup);
}

function renderAuthBubble() {
  const signup = authMode === "signup";
  setText(document.getElementById("authWillyTitle"), t(signup ? "signupHelloTitle" : "authHelloTitle"));
  setText(document.getElementById("authWillySub"), t(signup ? "signupHelloSub" : "authHelloSub"));
}

function willyHello(page) {
  // Willy says hello out loud (once per visit, the server keeps track).
  post("/api/willy/hello", { page }).catch(() => {});
}

function renderState(next) {
  state = next;
  if (next.willy_png) {
    updateWillySprites(next.willy_png);
  }
  applyStaticTranslations();

  // Header
  const chip = document.getElementById("patientChip");
  const chipText = document.getElementById("patientChipText");
  const logoutBtn = document.getElementById("btnLogout");
  const stepper = document.getElementById("flowStepper");
  if (state.patient) {
    const armShort = state.patient.arm === "left" ? t("leftShort") : t("rightShort");
    setText(chipText, `${state.patient.name.split(" ")[0]} · ${armShort}`);
    chip.classList.remove("hidden");
    logoutBtn.classList.remove("hidden");
    stepper.classList.toggle("hidden", state.stage === "registered" || state.stage === "rest");
  } else {
    chip.classList.add("hidden");
    logoutBtn.classList.add("hidden");
    stepper.classList.add("hidden");
  }

  // The camera picker matters only once the camera is in use.
  const camVisible = state.stage === "preview" || state.stage === "exercise";
  setHidden(document.getElementById("cameraControls"), !camVisible);
  setHidden(document.getElementById("btnRefreshCams"), !camVisible);

  // Willy welcomes each new visitor of the sign-in page, out loud as well as in his bubble.
  if (state.stage === "auth" && lastStage !== "auth") {
    authMode = "code";
    showAuthMode();
    willyHello("auth");
  }
  if (state.stage === "auth") renderAuthBubble();
  lastStage = state.stage;

  // Camera select sync (only mutate options when camera list changes)
  const camSel = document.getElementById("cameraSelect");
  const camSig = JSON.stringify(state.cameras);
  if (camSig !== lastCameraKey) {
    lastCameraKey = camSig;
    camSel.innerHTML = state.cameras.map((c) => `<option value="${c.index}">${c.label}</option>`).join("");
  }
  if (document.activeElement !== camSel && camSel.value !== String(state.camera_index)) {
    camSel.value = String(state.camera_index);
  }

  // Sync mute & pause Lucide icons only on change
  const iconKey = `${state.stage}:${state.muted}:${state.paused}:${state.language}`;
  if (iconKey !== lastIconKey) {
    lastIconKey = iconKey;
    document.getElementById("btnMute").innerHTML = `<i data-lucide="${state.muted ? "volume-x" : "volume-2"}" class="icon-sm"></i>`;
    const pauseBtn = document.getElementById("btnPause");
    if (pauseBtn) {
      pauseBtn.innerHTML = `<i data-lucide="${state.paused ? "play" : "pause"}" class="icon-xs"></i><span id="pauseText">${state.paused ? t("resumeBtn") : t("pauseBtn")}</span>`;
    }
    refreshIcons();
  }

  // Stepper active states
  const stageStep = state.stage === "pain" ? "pain"
    : state.stage === "pain_after" || state.stage === "summary" ? "summary"
    : state.exercise?.index === 0 ? "ex1" : "ex2";
  const order = ["pain", "ex1", "ex2", "summary"];
  const activeIdx = order.indexOf(stageStep);
  document.querySelectorAll(".step-pill").forEach((pill) => {
    const pIdx = order.indexOf(pill.dataset.step);
    pill.classList.toggle("active", pIdx === activeIdx && state.stage !== "summary");
    pill.classList.toggle("done", pIdx < activeIdx || state.stage === "summary");
  });

  // View routing
  const views = {
    auth: "viewAuth",
    registered: "viewRegistered",
    pain: "viewPain",
    pain_after: "viewPain",
    rest: "viewRest",
    preview: "viewPreview",
    exercise: "viewExercise",
    summary: "viewSummary",
  };
  const targetId = views[state.stage] || "viewAuth";
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("hidden", v.id !== targetId));

  // Lazy start MJPEG stream URLs only when visible
  const demoImg = document.getElementById("demoStream");
  const liveImg = document.getElementById("liveStream");
  if (state.stage === "preview") {
    if (!demoImg.dataset.streaming) { demoImg.src = `/api/video/demo?t=${Date.now()}`; demoImg.dataset.streaming = "1"; }
  } else {
    if (demoImg.dataset.streaming) { demoImg.src = ""; demoImg.removeAttribute("src"); delete demoImg.dataset.streaming; }
  }
  if (state.stage === "exercise") {
    if (!liveImg.dataset.streaming) { liveImg.src = `/api/video/live?t=${Date.now()}`; liveImg.dataset.streaming = "1"; }
  } else {
    if (liveImg.dataset.streaming) { liveImg.src = ""; liveImg.removeAttribute("src"); delete liveImg.dataset.streaming; }
  }

  if (state.stage !== "summary") lastChartSignature = "";
  if (state.stage !== "summary") lastSummaryKey = "";
  if (state.stage !== "preview") lastPreviewKey = "";

  // Stage-specific renders
  if (state.stage === "registered") {
    setText(document.getElementById("generatedCodeDisplay"), state.just_registered_code || state.patient?.code || "");
  }

  if (state.stage === "pain" || state.stage === "pain_after") {
    const after = state.stage === "pain_after";
    if (lastPainPostureSyncedStage !== state.stage) {
      lastPainPostureSyncedStage = state.stage;
      selectedPain = null;
      sessionSeated = state.patient ? Boolean(state.patient.seated) : true;
    }
    const wb = state.willy_bubble || {};
    setText(document.getElementById("painWillyTitle"), wb.title || "");
    setText(document.getElementById("painWillySub"), wb.subtitle || "");

    const hist = state.history || {};
    const abd = hist.abduction_best != null ? `${t("ex1Name")}: ${Math.round(hist.abduction_best)}°` : `${t("ex1Name")}: --`;
    const flx = hist.flexion_best != null ? `${t("ex2Name")}: ${Math.round(hist.flexion_best)}°` : `${t("ex2Name")}: --`;
    setText(document.getElementById("painRecordStrip"),
      hist.abduction_best != null || hist.flexion_best != null ? `${t("priorRecordPrefix")} ${abd} · ${flx}` : "");
    setHidden(document.getElementById("painRecordStrip"), hist.abduction_best == null && hist.flexion_best == null);

    document.getElementById("painPostureRow").classList.toggle("hidden", after);
    syncPainPostureSelection();

    setText(document.getElementById("painHeading"), t(after ? "painAfterTitle" : "painBeforeTitle"));
    setText(document.getElementById("painSub"), t(after ? "painAfterSub" : "painBeforeSub"));
    setText(document.getElementById("btnSubmitPain").querySelector("span"), t(after ? "confirmPostPainBtn" : "confirmPainBtn"));
    document.getElementById("highPainAlert").classList.toggle("hidden", !state.high_pain_prompt || after);
    document.getElementById("painSubmitRow").classList.toggle("hidden", Boolean(state.high_pain_prompt && !after));
    syncPainButtonsSelection();
  } else {
    lastPainPostureSyncedStage = "";
  }

  if (state.stage === "rest") {
    const wb = state.willy_bubble || {};
    setText(document.getElementById("restWillyTitle"), wb.title || "Rest today");
    setText(document.getElementById("restWillySub"), wb.subtitle || "");
    const pScore = state.pain_before != null ? `${state.pain_before}/10` : "--";
    setText(document.getElementById("restMetaPill"), `${t("painWord")} ${pScore} · ${t("restSaved")}`);
  }

  if (state.stage === "preview") {
    const ex = state.exercise;
    const wb = state.willy_bubble || {};
    setText(document.getElementById("previewCounter"), `${t("exerciseWord")} ${ex.index + 1} ${t("of")} ${ex.total} · ${ex.name}`.toUpperCase());
    setText(document.getElementById("previewRepsTag"), `${ex.target_reps} ${t("repsWord").toUpperCase()}`);
    setText(document.getElementById("previewTitle"), t(ex.side_view ? "exFlxTitle" : "exAbdTitle"));
    document.getElementById("previewGentlePill").classList.toggle("hidden", !state.gentle_mode);
    setText(document.getElementById("previewWillyTip"), wb.title || "");

    const ex1Badge = document.getElementById("previewEx1DoneBadge");
    const redoBtn = document.getElementById("btnPreviewRedoEx1");
    if (ex.index === 1) {
      redoBtn.classList.remove("hidden");
      if (state.ex1_record && state.ex1_record.best_now != null) {
        const d = state.ex1_record.delta;
        const deltaTxt = d != null && d > 0 ? ` (+${Math.round(d)}°)` : "";
        setText(ex1Badge, `${t("ex1DonePrefix")} ${Math.round(state.ex1_record.best_now)}°${deltaTxt}`);
        ex1Badge.classList.remove("hidden");
      } else {
        ex1Badge.classList.add("hidden");
      }
    } else {
      redoBtn.classList.add("hidden");
      ex1Badge.classList.add("hidden");
    }

    const recEl = document.getElementById("previewRecordBanner");
    setText(recEl, ex.previous_best != null
      ? `${t("priorRecordPrefix")} ${Math.round(ex.previous_best)}°. ${t("anyHeight")}`
      : t("noPriorRecord"));

    const pKey = `${ex.id}:${state.language}:${ex.shoulder_hint}`;
    if (pKey !== lastPreviewKey) {
      lastPreviewKey = pKey;
      const steps = ex.side_view ? [ex.shoulder_hint, ...t("stepsFlexionLast")] : t("stepsAbduction");
      const list = document.getElementById("previewBullets");
      list.replaceChildren(...steps.map((text) => {
        const li = document.createElement("li");
        li.textContent = text;
        return li;
      }));
    }
  }

  if (state.stage === "exercise" && state.live) {
    renderLive(state.live, state.exercise);
  }

  if (state.stage === "summary") {
    const cards = state.summary || [];
    const wb = state.willy_bubble || {};
    setText(document.getElementById("summaryTitle"), wb.title || "Your Mobility Summary");
    const painStr = `${state.pain_before ?? "-"}/10 → ${state.pain_after ?? state.pain_before ?? "-"}/10`;
    setText(document.getElementById("summaryMetaLine"), `${t("painWord")} ${painStr}`);

    const sKey = `${state.language}:${JSON.stringify(cards)}`;
    if (sKey !== lastSummaryKey) {
      lastSummaryKey = sKey;
      document.getElementById("summaryCardsGrid").innerHTML = cards.map((c) => `
        <div class="card">
          <div class="ex-summary-head">
            <h3>${c.name}</h3>
            <span class="chip ${c.delta > 0 ? "chip-teal" : "chip-dark"}">
              ${c.best_now != null ? `${Math.round(c.best_now)}° ${t("peakWord")}` : t("skippedWord")}
              ${c.delta != null && c.delta > 0 ? ` (+${Math.round(c.delta)}°)` : ""}
            </span>
          </div>
          <div class="rep-list">
            ${c.reps.length ? c.reps.map((r) => `<div class="rep-row"><span>${t("repWord")} ${r.n}</span><span>${Math.round(r.peak_deg || 0)}° · ${t(QUALITY_KEYS[r.quality] || "qualityUnknown")}</span></div>`).join("") : `<div class="rep-row"><span>—</span><span>${t("skippedWord")}</span></div>`}
          </div>
        </div>
      `).join("");
    }

    const note = state.patient_report;
    const writing = !!(note && note.status === "pending");
    setHidden(document.getElementById("reportLoading"), !writing);
    setHidden(document.getElementById("summaryContent"), writing);
    const noteLines = (note && note.status === "ready" && note.lines) || [];
    setHidden(document.getElementById("patientNote"), writing);
    setHidden(document.querySelector("#patientNote h3"), !noteLines.length);
    setHidden(document.getElementById("patientNoteLines"), !noteLines.length);
    const nKey = JSON.stringify(noteLines);
    const noteList = document.getElementById("patientNoteLines");
    if (noteList.dataset.key !== nKey) {
      noteList.dataset.key = nKey;
      noteList.replaceChildren(...noteLines.map((line) => {
        const li = document.createElement("li");
        li.textContent = line;
        return li;
      }));
    }

    renderProgressChart(state.history);
    const toast = document.getElementById("exportToast");
    if (state.last_export_folder) {
      setText(toast, `${t("exportDone")} ${state.last_export_folder}`);
      toast.classList.remove("hidden");
    } else {
      toast.classList.add("hidden");
    }
  }
}

const BANNER_ICONS = {
  calibrating: "timer", setup: "scan-face", framing: "scan-face", warning: "alert-circle",
  urgent: "check-circle-2", rest: "arrow-down",
};
const PHASE_ICONS = { "phase:ready": "hand", "phase:rising": "arrow-up", "phase:hold": "timer", "phase:lowering": "arrow-down" };
const PHASE_STEP = { "phase:ready": "rest", rest: "rest", "phase:rising": "lift", "phase:hold": "hold", recorded: "hold", "phase:lowering": "lower" };

function renderLive(L, ex) {
  setText(document.getElementById("liveExLabel"), `${ex.name.toUpperCase()} · ${L.reps_done}/${L.target_reps}`);
  setHidden(document.getElementById("liveGentlePill"), !state.gentle_mode);

  // Status pill (settled server-side): a position tip when there is one, else the tracking state.
  const pill = document.getElementById("alignPill");
  let pillText = L.status_label || "";
  let tone = L.status_group === "tracking" ? "ok" : L.status_group === "lost" ? "warn" : "";
  if (state.error) { pillText = state.error; tone = "warn"; }
  else if (L.alignment_ok === false && L.alignment_msg) { pillText = L.alignment_msg; tone = "warn"; }
  setText(pill, pillText);
  const pillClass = "status-pill" + (tone ? ` ${tone}` : "");
  if (pill.className !== pillClass) pill.className = pillClass;

  // Phase track
  const step = L.calibrating ? "" : (PHASE_STEP[L.instruction_key] || "");
  const order = ["rest", "lift", "hold", "lower"];
  const track = document.getElementById("phaseTrack");
  track.classList.toggle("dim", !step);
  track.querySelectorAll("li").forEach((li) => {
    const i = order.indexOf(li.dataset.phase);
    li.classList.toggle("active", li.dataset.phase === step);
    li.classList.toggle("done", Boolean(step) && i < order.indexOf(step) && step !== "rest");
  });

  // The coach banner: one settled instruction, styled by its kind.
  const banner = document.getElementById("coachBanner");
  const kind = state.error ? "framing" : (L.kind || "phase");
  const bannerClass = `coach-banner kind-${kind}`;
  if (banner.className !== bannerClass) banner.className = bannerClass;
  const title = state.error ? t("cameraWarning") : L.title;
  setText(document.getElementById("cueTitle"), title, true);
  setText(document.getElementById("cueSub"), state.error || L.subtitle, true);
  const iconName = BANNER_ICONS[kind] || PHASE_ICONS[L.instruction_key] || "hand";
  if (iconName !== lastBannerKind) {
    lastBannerKind = iconName;
    document.getElementById("coachIcon").innerHTML = `<i data-lucide="${iconName}" class="icon-md"></i>`;
    refreshIcons();
  }
  const calBar = document.getElementById("calBar");
  setHidden(calBar, !L.calibrating);
  if (L.calibrating) document.getElementById("calBarFill").style.width = `${L.cal_progress}%`;

  setHidden(document.getElementById("calDoneToast"), !L.cal_done_flash || Boolean(L.recorded_flash) || Boolean(L.not_counted_flash));
  setHidden(document.getElementById("recordedToast"), !L.recorded_flash);
  setHidden(document.getElementById("notCountedToast"), !L.not_counted_flash || Boolean(L.recorded_flash));
  setText(document.querySelector("#notCountedToast span"), t(L.not_counted_small ? "notCountedSmall" : "notCountedToast"));

  // Angle gauge
  const ang = L.angle;
  setText(document.getElementById("liveAngle"), ang != null ? `${Math.round(ang)}°` : "--°");
  const frac = ang != null ? Math.min(1, Math.max(0, ang / 150)) : 0;
  const arc = document.getElementById("gaugeArc");
  arc.style.strokeDashoffset = String(251.3 * (1 - frac));
  const beat = ex.previous_best != null && ang != null && ang >= ex.previous_best;
  arc.style.stroke = beat || L.phase === "HOLD" ? "#15803d" : "#0f766e";

  const deltaEl = document.getElementById("liveDeltaBadge");
  if (ex.previous_best != null && Math.max(ang || 0, L.session_best || 0) > ex.previous_best) {
    setText(deltaEl, `+${Math.round(Math.max(ang || 0, L.session_best) - ex.previous_best)}°`);
    setHidden(deltaEl, false);
  } else {
    setHidden(deltaEl, true);
  }
  setText(document.getElementById("livePrevMeta"), ex.previous_best != null
    ? `${t("priorRecordPrefix")} ${Math.round(ex.previous_best)}°`
    : t("firstBaseline"));

  const tick = document.getElementById("gaugePrevTick");
  if (ex.previous_best != null) {
    const theta = Math.PI * (1 - Math.min(1, ex.previous_best / 150));
    tick.setAttribute("x1", String(100 + 66 * Math.cos(theta)));
    tick.setAttribute("y1", String(98 - 66 * Math.sin(theta)));
    tick.setAttribute("x2", String(100 + 90 * Math.cos(theta)));
    tick.setAttribute("y2", String(98 - 90 * Math.sin(theta)));
    setHidden(tick, false);
  } else {
    setHidden(tick, true);
  }

  const rKey = `${ex.id}:${state.language}:${JSON.stringify(L.reps)}`;
  if (rKey !== lastRepsKey) {
    lastRepsKey = rKey;
    const slotsHtml = [];
    for (let i = 0; i < L.target_reps; i++) {
      const rep = L.reps[i];
      if (rep) {
        slotsHtml.push(`<div class="rep-slot done"><span class="rep-slot-lbl"><i data-lucide="check" class="icon-xxs"></i> ${t("repWord")} ${i + 1}</span><span>${Math.round(rep.peak_deg || 0)}°</span></div>`);
      } else {
        slotsHtml.push(`<div class="rep-slot"><span class="rep-slot-lbl">${t("repWord")} ${i + 1}</span><span>—</span></div>`);
      }
    }
    document.getElementById("repSlots").innerHTML = slotsHtml.join("");
    refreshIcons();
  }

  // Willy's bubble: what he said, kept a few seconds; otherwise the current tip.
  const cueCard = document.getElementById("cueCard");
  cueCard.classList.toggle("speaking", Boolean(L.willy_speaking));
  setText(document.getElementById("willyLine"), L.willy_line || L.subtitle, true);
}

function bindEvents() {
  buildPainButtons();

  const tabExisting = document.getElementById("tabExisting");
  const tabNew = document.getElementById("tabNew");
  const panelExisting = document.getElementById("panelExisting");
  const panelSignup = document.getElementById("panelSignup");

  tabExisting.onclick = () => { authMode = "code"; showAuthMode(); renderAuthBubble(); };
  tabNew.onclick = () => {
    authMode = "signup"; showAuthMode(); renderAuthBubble(); willyHello("signup");
    document.getElementById("regName").focus();
  };

  [["segSex", "sex"], ["segArm", "arm"], ["segSeated", "seated"]].forEach(([id, key]) => {
    const group = document.getElementById(id);
    group.querySelectorAll(".seg-btn").forEach((btn) => {
      btn.onclick = () => {
        group.querySelectorAll(".seg-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        signupFormState[key] = key === "seated" ? btn.dataset.val === "true" : btn.dataset.val;
      };
    });
  });

  document.getElementById("segPainPosture").querySelectorAll(".seg-btn").forEach((btn) => {
    btn.onclick = async () => {
      sessionSeated = btn.dataset.val === "true";
      syncPainPostureSelection();
      try {
        renderState(await post("/api/settings/posture", { seated: sessionSeated }));
      } catch (_) {}
    };
  });

  document.getElementById("btnLogin").onclick = async () => {
    const code = document.getElementById("codeInput").value;
    document.getElementById("loginError").classList.add("hidden");
    try { renderState(await post("/api/auth/login", { code })); }
    catch (e) { showLoginError(e.message); }
  };
  document.getElementById("codeInput").onkeydown = (e) => { if (e.key === "Enter") document.getElementById("btnLogin").click(); };

  panelSignup.onsubmit = async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("signupError");
    errEl.classList.add("hidden");
    try {
      const data = await post("/api/auth/signup", {
        name: document.getElementById("regName").value,
        age: Number(document.getElementById("regAge").value),
        sex: signupFormState.sex,
        arm: signupFormState.arm,
        seated: signupFormState.seated,
        reason: document.getElementById("regReason").value,
        language: state?.language || "en",
      });
      renderState(data);
    } catch (err) {
      errEl.textContent = err.message;
      errEl.classList.remove("hidden");
    }
  };

  document.getElementById("btnContinueRegistered").onclick = async () => renderState(await post("/api/auth/continue"));
  document.getElementById("btnLogout").onclick = async () => {
    renderState(await post("/api/auth/logout"));
    const accts = await fetch("/api/accounts").then((r) => r.json());
    renderAccounts(accts.accounts || []);
  };

  document.getElementById("btnSubmitPain").onclick = async () => {
    if (selectedPain === null) return;
    const url = state.stage === "pain_after" ? "/api/pain/after" : "/api/pain/before";
    const body = state.stage === "pain_after"
      ? { level: selectedPain }
      : { level: selectedPain, seated: sessionSeated };
    renderState(await post(url, body));
  };
  document.getElementById("btnStopHighPain").onclick = async () => {
    renderState(await post("/api/pain/rest", { level: selectedPain, seated: sessionSeated }));
  };
  document.getElementById("btnForceContinue").onclick = async () => {
    renderState(await post("/api/pain/before", { level: selectedPain, seated: sessionSeated, force_continue: true }));
  };

  document.getElementById("btnRestNewCheck").onclick = async () => renderState(await post("/api/assessment/restart"));
  document.getElementById("btnRestDoneLogout").onclick = async () => {
    renderState(await post("/api/auth/logout"));
    const accts = await fetch("/api/accounts").then((r) => r.json());
    renderAccounts(accts.accounts || []);
  };

  document.getElementById("btnStartExercise").onclick = async () => renderState(await post("/api/exercise/start"));
  document.getElementById("btnPreviewRedoEx1").onclick = async () => renderState(await post("/api/exercise/redo", { index: 0 }));
  document.getElementById("btnSummaryRedoEx1").onclick = async () => renderState(await post("/api/exercise/redo", { index: 0 }));
  document.getElementById("btnPause").onclick = async () => renderState(await post("/api/exercise/pause"));
  document.getElementById("btnRecal").onclick = async () => renderState(await post("/api/exercise/recalibrate"));
  document.getElementById("btnSkipEx").onclick = async () => renderState(await post("/api/exercise/finish"));
  document.getElementById("btnHurt").onclick = async () => renderState(await post("/api/exercise/hurt"));

  document.getElementById("btnNewAssessment").onclick = async () => renderState(await post("/api/assessment/restart"));
  document.getElementById("btnExportPdf").onclick = async (e) => {
    const btn = e.currentTarget;
    btn.disabled = true;
    try {
      const out = await post("/api/export/pdf");
      if (out.state) renderState(out.state);
    } finally {
      btn.disabled = false;
    }
  };

  document.getElementById("cameraSelect").onchange = async (e) => {
    const nextState = await post("/api/settings/camera", { index: Number(e.target.value) });
    if (nextState.stage === "exercise") {
      const liveImg = document.getElementById("liveStream");
      liveImg.src = `/api/video/live?t=${Date.now()}`;
      liveImg.dataset.streaming = "1";
    }
    renderState(nextState);
  };
  document.getElementById("btnRefreshCams").onclick = async () => renderState(await post("/api/settings/cameras/refresh"));
  document.getElementById("btnLang").onclick = async () => renderState(await post("/api/settings/language", { language: state.language === "fr" ? "en" : "fr" }));
  document.getElementById("btnMute").onclick = async () => renderState(await post("/api/settings/mute"));
  document.getElementById("btnMirror").onclick = async () => renderState(await post("/api/settings/mirror"));

  document.getElementById("demoStream").onerror = () => {
    setTimeout(() => {
      if (state && state.stage === "preview") {
        const el = document.getElementById("demoStream");
        el.src = `/api/video/demo?t=${Date.now()}`;
        el.dataset.streaming = "1";
      }
    }, 350);
  };
  document.getElementById("liveStream").onerror = () => {
    setTimeout(() => {
      if (state && state.stage === "exercise") {
        const el = document.getElementById("liveStream");
        el.src = `/api/video/live?t=${Date.now()}`;
        el.dataset.streaming = "1";
      }
    }, 350);
  };
}

function connectWs() {
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  ws = new WebSocket(`${proto}//${location.host}/ws/state`);
  ws.onmessage = (ev) => {
    try { renderState(JSON.parse(ev.data)); } catch (_) {}
  };
  ws.onclose = () => setTimeout(connectWs, 800);
}

window.addEventListener("DOMContentLoaded", async () => {
  bindEvents();
  refreshIcons();
  const [stRes, accRes] = await Promise.all([
    fetch("/api/state").then((r) => r.json()),
    fetch("/api/accounts").then((r) => r.json()),
  ]);
  renderState(stRes);
  renderAccounts(accRes.accounts || []);
  connectWs();
});
