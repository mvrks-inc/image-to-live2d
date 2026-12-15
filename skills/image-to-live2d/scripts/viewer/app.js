// The read-only viewer page: reads the model files embedded by viewer.py, plays them with the user's
// own Cubism SDK for Web (its Core and the Framework that setup built; see stage.js), and offers
// expressions, gestures, playback and parameter controls around it. What it lists comes from the
// model (viewer_catalog.py), so added gestures, expressions and parameters show up as they are.
// Nothing is saved; reloading the page starts over.
"use strict";

(function (root) {
  const L2V = root.L2V || (root.L2V = {});
  function initialLanguage() {
    const loc = root.location || {};
    for (const part of [loc.search, loc.hash]) {
      const match = /[?#&]lang=(ja|en)(?:&|$)/i.exec(part || "");
      if (match) return match[1].toLowerCase();
    }
    return /^ja(?:-|$)/i.test(root.navigator?.language || "ja") ? "ja" : "en";
  }

  const messages = { ja: {
    language: "言語", seek: "再生位置", stage: "アバター",
    adjust: "調整", resetAll: "すべて戻す", allParams: "すべてのパラメータ",
    expressions: "表情", gestures: "動作", reactions: "演技", idle: "待機", none: "なし",
    sway: "揺れ", blink: "まばたき", talk: "口パク",
    play: "再生", pause: "一時停止", speed: "速さ", seconds: "秒", noGesture: "動作や演技を選ぶと、ここで止めたり戻したりできます",
    full: "全身", upper: "上半身", headView: "顔", view: "画角",
    pinHint: "動かすとその値で止まります。ダブルクリックで元の動きに戻ります。",
    cats: { face: "顔", eyes: "目と口", body: "体", arms: "腕と手", hair: "髪と揺れ", other: "その他" },
    loading: "モデルを読み込んでいます…",
    noCore: "Cubism SDK for Web の Core（live2dcubismcore.min.js）か、セットアップが組み立てた Framework（framework.js）が読み込めませんでした。",
    noCoreWhere: "このページが探した場所:",
    noCoreFix: "Cubism SDK for Web の zip を「ダウンロード」に置いてスキルのセットアップ（--web-only）を実行してからページを作り直すか、下のボタンで live2dcubismcore.min.js と framework.js を一緒に選んでください。",
    pickCore: "live2dcubismcore.min.js と framework.js を選ぶ",
    noDecompress: "このブラウザは圧縮データを展開できません（DecompressionStream が無い）。最新の Chrome・Edge・Safari・Firefox で開いてください。",
    failed: "モデルを開けませんでした:",
    "moc-newer": ".moc3 がこの Core より新しい形式です。新しい Cubism SDK for Web を入れて、ページを作り直してください。",
    "moc-consistency": ".moc3 が壊れているか、この Core では読めません。",
    "moc-load": "Core が .moc3 を読めませんでした。",
    webgl: "このブラウザでは WebGL が使えません。",
  }, en: {
    language: "Language", seek: "Playback position", stage: "Avatar",
    adjust: "Adjust", resetAll: "Reset all", allParams: "All parameters",
    expressions: "Expressions", gestures: "Gestures", reactions: "Reactions", idle: "Idle", none: "None",
    sway: "Sway", blink: "Blink", talk: "Talk",
    play: "Play", pause: "Pause", speed: "Speed", seconds: "s", noGesture: "Choose a gesture or reaction to pause and scrub it here",
    full: "Full", upper: "Upper body", headView: "Face", view: "View",
    pinHint: "Moving it holds that value. Double-click to let the model move it again.",
    cats: { face: "Face", eyes: "Eyes and mouth", body: "Body", arms: "Arms and hands", hair: "Hair and sway", other: "Other" },
    loading: "Loading the model…",
    noCore: "The Core of the Cubism SDK for Web (live2dcubismcore.min.js) or the Framework that setup built (framework.js) could not be loaded.",
    noCoreWhere: "This page looked for them at:",
    noCoreFix: "Put the Cubism SDK for Web zip in Downloads, run the skill's setup (--web-only) and make the page again, or choose live2dcubismcore.min.js and framework.js together with the button below.",
    pickCore: "Choose live2dcubismcore.min.js and framework.js",
    noDecompress: "This browser cannot unpack the embedded data (no DecompressionStream). Open the page in a current Chrome, Edge, Safari or Firefox.",
    failed: "Could not open the model:",
    "moc-newer": "The .moc3 is in a newer format than this Core. Install a newer Cubism SDK for Web and make the page again.",
    "moc-consistency": "The .moc3 is damaged, or this Core cannot read it.",
    "moc-load": "The Core could not load the .moc3.",
    webgl: "WebGL is not available in this browser.",
  } };

  let lang = initialLanguage();
  let T = messages[lang];
  const translations = [];
  const label = (key) => () => T[key];
  const translated = (pair) => () => name(pair);
  const japanese = /[\u3040-\u30ff\u3400-\u9fff]/;
  const readable = (id) => id.replace(/^Param|^custom_/, "").replace(/[_-]+/g, " ")
    .replace(/([a-z])([A-Z])/g, "$1 $2").replace(/^./, (c) => c.toUpperCase()) || id;

  function pressed(button, on) {
    button.classList.toggle("on", on);
    button.setAttribute("aria-pressed", String(on));
  }

  function setLanguage(language) {
    lang = language;
    T = messages[lang];
    document.documentElement.lang = lang;
    document.getElementById("language").setAttribute("aria-label", T.language);
    document.getElementById("stage").setAttribute("aria-label", T.stage);
    for (const b of document.querySelectorAll("#language button")) pressed(b, b.dataset.lang === lang);
    for (const update of translations) update();
    if (L2V.app?.ui) L2V.app.syncPlayback();
  }

  // Standard names of parameter IDs; the model's own display info comes first (viewer_catalog.py).
  const PARAMS = {
    ParamAngleX: ["顔の向き 左右", "Head turn"], ParamAngleY: ["顔の向き 上下", "Head nod"], ParamAngleZ: ["首のかしげ", "Head tilt"],
    ParamEyeBallX: ["視線 左右", "Gaze left/right"], ParamEyeBallY: ["視線 上下", "Gaze up/down"],
    ParamEyeLOpen: ["左目", "Left eye"], ParamEyeROpen: ["右目", "Right eye"],
    ParamEyeLSmile: ["左目の笑い", "Left eye smile"], ParamEyeRSmile: ["右目の笑い", "Right eye smile"],
    ParamEyeLLower: ["左の下まぶた", "Left lower lid"], ParamEyeRLower: ["右の下まぶた", "Right lower lid"],
    ParamLidSlant: ["まぶたの傾き", "Lid slant"], ParamIrisScale: ["瞳の大きさ", "Iris size"],
    ParamPupilSize: ["瞳孔の大きさ", "Pupil size"], ParamEyeLight: ["瞳の光", "Eye highlight"],
    ParamEyeLook: ["横目", "Side glance"], ParamEyeDull: ["ハイライト消し", "Dim highlights"],
    ParamEyeStar: ["星目", "Starry eyes"], ParamTears: ["涙目", "Tears"], ParamEyeShadow: ["目元の影", "Eye shadow"],
    ParamCheekPuffL: ["左の頬を膨らませる", "Left cheek puff"], ParamCheekPuffR: ["右の頬を膨らませる", "Right cheek puff"],
    ParamJoy: ["笑顔の強さ", "Smile intensity"], ParamEarL: ["左耳", "Left ear"], ParamEarR: ["右耳", "Right ear"],
    ParamBrowY: ["眉の高さ", "Brow height"], ParamBrowAngle: ["眉の角度", "Brow angle"],
    ParamBrowAsymmetry: ["眉の左右差", "Brow asymmetry"], ParamMouthOpenY: ["口の開き", "Mouth open"],
    ParamMouthForm: ["口角", "Mouth corners"], ParamMouthSize: ["口の大きさ", "Mouth size"],
    ParamTongueY: ["舌の上下", "Tongue"], ParamCheek: ["頬の赤み", "Blush"],
    ParamBodyAngleX: ["体の向き", "Body turn"], ParamBodyAngleY: ["体の前後", "Body bend"], ParamBodyAngleZ: ["体の傾き", "Body tilt"],
    ParamLean: ["体の傾き", "Lean"], ParamTurn: ["体のひねり", "Twist"], ParamShrug: ["肩すくめ", "Shrug"],
    ParamBreath: ["呼吸", "Breath"], ParamBodyLift: ["体の上下", "Body lift"], ParamHip: ["腰 左右", "Hips"],
    ParamHipY: ["腰 上下", "Hips up/down"], ParamSkirtLag: ["裾の揺れ", "Hem sway"],
  };
  const SIDES = { L: ["左", "Left"], R: ["右", "Right"] };
  const LIMBS = { Arm: ["腕", "arm"], Elbow: ["ひじ", "elbow"], Wrist: ["手首", "wrist"], Sign: ["手の形", "hand shape"],
    Grip: ["手の握り", "grip"], Depth: ["腕の奥行き", "arm depth"], Foreshorten: ["腕の縮み", "arm foreshortening"],
    HandTurn: ["手のひねり", "hand turn"] };
  const FINGERS = { Thumb: ["親指", "thumb"], Index: ["人さし指", "index finger"], Middle: ["中指", "middle finger"],
    Ring: ["薬指", "ring finger"], Little: ["小指", "little finger"] };
  function standardName(id) {
    const JA = lang === "ja";
    if (PARAMS[id]) return PARAMS[id][JA ? 0 : 1];
    let m = /^Param(Arm|Elbow|Wrist|Sign|Grip|Depth|Foreshorten|HandTurn)([LR])$/.exec(id);
    if (m) return JA ? SIDES[m[2]][0] + LIMBS[m[1]][0] : `${SIDES[m[2]][1]} ${LIMBS[m[1]][1]}`;
    m = /^Param(Curl|Fan)(Thumb|Index|Middle|Ring|Little)([LR])$/.exec(id);
    if (m) return JA ? `${SIDES[m[3]][0]}${FINGERS[m[2]][0]}の${m[1] === "Curl" ? "曲げ" : "開き"}`
      : `${SIDES[m[3]][1]} ${FINGERS[m[2]][1]} ${m[1] === "Curl" ? "curl" : "spread"}`;
    m = /^Param(Hair|End)([A-Z]\w*)$/.exec(id);
    if (m) {
      const part = m[2].replace(/([a-z])([A-Z])/g, "$1 $2");
      return JA ? `${m[1] === "Hair" ? "髪の揺れ" : "毛先の揺れ"}（${part}）` : `${m[1] === "Hair" ? "Hair sway" : "Hair tip sway"} (${part})`;
    }
    return null;
  }

  function category(id, physicsOutputs) {
    if (physicsOutputs.has(id) || /hair|fringe|bang|skirt|ribbon|jewel|sway|swing|tail|earring|accessor/i.test(id)) return "hair";
    if (/^Param(Angle[XYZ]|Ear[LR])$/.test(id)) return "face";
    if (/^Param(Eye|Brow|Mouth|Cheek|Iris|Pupil|Tongue|Teeth|Tear|Blush|Lid|Joy)/.test(id)) return "eyes";
    if (/arm|elbow|wrist|hand|sign|grip|finger|thumb|curl|fan|depth|foreshorten/i.test(id)) return "arms";
    if (/body|shoulder|shrug|lean|turn|hip|leg|breath|lift|torso|chest|neck/i.test(id)) return "body";
    return "other";
  }

  // Text and attributes supplied as functions are refreshed in place when the language changes.
  function bind(update) {
    update();
    translations.push(update);
  }

  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === "class") e.className = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (typeof v === "function") bind(() => e.setAttribute(k, v()));
      else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids) {
      if (typeof k === "function") {
        const text = document.createTextNode("");
        bind(() => { text.data = k(); });
        e.append(text);
      } else if (k !== null && k !== undefined) e.append(k);
    }
    return e;
  }
  const fmt = (v) => (Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2));
  const name = (pair) => pair[lang] || pair.en || pair.ja || "";
  function motionName(item) {
    const display = name(item.label);
    if (lang === "ja" || !japanese.test(display)) return display;
    if (!japanese.test(item.tag)) return readable(item.tag);
    return `${item.group ? "Motion" : "Expression"} ${item.index + 1}`;
  }

  // ------------------------------------------------------------------ embedded files

  async function unpack(id) {
    const node = document.getElementById(id);
    const text = atob(node.textContent.trim());
    const bytes = new Uint8Array(text.length);
    for (let i = 0; i < text.length; i++) bytes[i] = text.charCodeAt(i);
    node.textContent = "";
    const stream = new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"));
    return new Response(stream).arrayBuffer();
  }

  function image(buffer) {
    return new Promise((resolve, reject) => {
      const url = URL.createObjectURL(new Blob([buffer], { type: "image/png" }));
      const img = new Image();
      img.onload = () => { URL.revokeObjectURL(url); resolve(img); };
      img.onerror = () => reject(new Error("texture"));
      img.src = url;
    });
  }

  async function loadFiles(manifest) {
    const files = {};
    await Promise.all(Object.entries(manifest.files).map(async ([path, id]) => { files[path] = await unpack(id); }));
    return files;
  }

  // A rough talking mouth for checking lip sync with gestures (not from audio).
  function talkingMouth(now) {
    const s = Math.sin(now * 11) * 0.5 + Math.sin(now * 17.3) * 0.3 + Math.sin(now * 5.1) * 0.4;
    const gate = Math.sin(now * 1.3) > -0.6 ? 1 : 0;
    return Math.max(0, Math.min(1, 0.35 + s * 0.6)) * gate;
  }

  // ------------------------------------------------------------------ the app

  class App {
    constructor(manifest, files, C, F) {
      this.manifest = manifest;
      this.catalog = manifest.catalog || { expressions: [], gestures: [], idles: [], params: { names: {}, groups: {}, layout: [] } };
      this.files = files;
      this.C = C;
      this.F = F;
      this.now = 0;
      this.speed = 1;
      this.paused = false;
      this.pins = new Map();         // parameter index -> fixed value
      this.usePhysics = true;
      this.useBlink = false;
      this.useTalk = false;
      this.idle = null;              // the idle entry being looped
      this.oneShot = null;           // { entry, start } of the gesture being played
      this.current = null;           // the last gesture played, for the time bar
      this.expressionIndex = -1;
    }

    async init() {
      const mf = this.manifest;
      const canvas = document.getElementById("stage");
      const stage = new L2V.Stage(this.F, this.C, canvas, this.files, mf.model3);
      this.stage = stage;
      stage.background = null;       // the page's own background shows through
      const refs = stage.settings.FileReferences || {};
      this.resize();
      const images = await Promise.all((refs.Textures || []).map((t) => image(stage.at(t))));
      await stage.startRenderer(images);

      const cat = this.catalog;
      this.expressions = cat.expressions.map((c) => ({ ...c, stage: stage.expression(c.index) })).filter((x) => x.stage);
      this.gestures = cat.gestures.map((c) => ({ ...c, stage: stage.motion(c.group, c.index) })).filter((x) => x.stage);
      this.idles = cat.idles.map((c) => ({ ...c, stage: stage.motion(c.group, c.index) })).filter((x) => x.stage);
      this.idle = this.idles[0] || null;
      stage.startIdle(this.idle && this.idle.stage);

      this.frame(0);
      this.views = this.measureViews();
      this.buildUI();
      this.setView("upper");
      // The stage changes size with the window and with the layout around it. The canvas must
      // follow, or CSS stretches the picture.
      this.sizeDirty = false;
      const mark = () => { this.sizeDirty = true; };
      if (root.ResizeObserver) new ResizeObserver(mark).observe(canvas.parentElement);
      root.addEventListener("resize", mark);
      mark();
      this.last = performance.now();
      const tick = (t) => {
        const dt = Math.min(0.1, (t - this.last) / 1000);
        this.last = t;
        this.frame(this.paused ? 0 : dt * this.speed);
        this.raf = requestAnimationFrame(tick);
      };
      this.raf = requestAnimationFrame(tick);
    }

    // ---------------------------------------------------------------- one frame

    options() {
      return { blink: this.useBlink, mouth: this.useTalk ? talkingMouth(this.now) : null,
        pins: this.pins, physics: this.usePhysics };
    }

    frame(dt) {
      const st = this.stage;
      if (this.sizeDirty && this.views) {
        this.sizeDirty = false;
        // Translated controls may wrap differently. Keep a manually panned or zoomed view.
        if (this.resize() && !this.manualView) this.setView(this.viewName);
      }
      this.now += dt;
      if (this.oneShot && st.gestureFinished()) {
        this.oneShot = null;
        st.startIdle(this.idle && this.idle.stage);
      }
      st.frame(dt, this.options());
      if (this.ui && (!this.uiAt || performance.now() - this.uiAt > 80)) { this.uiAt = performance.now(); this.syncUI(); }
    }

    // ---------------------------------------------------------------- controls

    setExpression(index) {
      const x = index >= 0 ? this.expressions[index] : null;
      this.stage.setExpression(x ? x.stage : null);
      this.expressionIndex = x ? index : -1;
      this.mark();
    }

    playGesture(index, at = 0) {
      const g = this.gestures[index];
      if (!g) return;
      this.stage.stopMotions();
      this.stage.playGesture(g.stage);
      this.oneShot = { entry: g, start: this.now };
      this.current = g;
      if (at > 0) this.replayTo(at);
      else this.paused = false;
      this.mark();
    }

    // Shows the current gesture at time t (paused): replays it from the start in 1/30 s steps,
    // so that physics arrives there the same way as when it plays.
    replayTo(t) {
      const st = this.stage, g = this.current;
      if (!g) return;
      t = Math.max(0, Math.min(t, g.stage.duration > 0 ? g.stage.duration : t));
      this.paused = true;
      st.stopMotions();
      st.resetPhysics();
      st.playGesture(g.stage);
      st.frame(0, this.options(), false);
      const steps = Math.round(t * 30);
      for (let k = 0; k < steps; k++) st.frame(1 / 30, this.options(), false);
      st.draw();
      this.oneShot = { entry: g, start: this.now - t };
      this.mark();
    }

    // Stops the gesture or reaction where it is and goes back to the chosen idle (or none). It is
    // let go of, so neither the play button nor the time bar starts it again.
    stopGesture() {
      this.stage.stopMotions();
      this.oneShot = null;
      this.current = null;
      this.paused = false;
      this.stage.startIdle(this.idle && this.idle.stage);
      this.mark();
    }

    // The buttons and shortcuts switch on and off: choosing what is chosen lets it go. A gesture
    // or reaction counts as chosen while it plays or is paused; once it has finished it plays again.
    toggleExpression(index) {
      this.setExpression(index >= 0 && index === this.expressionIndex ? -1 : index);
    }

    toggleGesture(index) {
      const g = this.gestures[index];
      if (g && this.oneShot && this.oneShot.entry === g) this.stopGesture();
      else this.playGesture(index);
    }

    toggleIdle(index) {
      this.setIdle(index >= 0 && this.idle === this.idles[index] ? -1 : index);
    }

    togglePause() {
      if (this.paused) {
        this.paused = false;
        if (!this.oneShot && this.current) this.playGesture(this.gestures.indexOf(this.current));
      } else {
        this.paused = true;
      }
      this.mark();
    }

    setIdle(index) {
      this.idle = index >= 0 ? this.idles[index] : null;
      if (!this.oneShot) {
        this.stage.stopMotions();
        this.stage.startIdle(this.idle && this.idle.stage);
      }
      this.mark();
    }

    pin(i, v) { this.pins.set(i, v); }
    unpin(i) { this.pins.delete(i); }
    resetAll() {
      this.pins.clear();
      this.setExpression(-1);
      this.stage.stopMotions();
      this.oneShot = null;
      this.stage.startIdle(this.idle && this.idle.stage);
      this.stage.resetPhysics();
    }

    // ---------------------------------------------------------------- framing

    // Full body, upper body and face boxes in model space, from what is drawn in the first pose.
    measureViews() {
      const st = this.stage;
      const body = st.pixelBounds() || st.bounds() || st.canvasBox();
      const h = body.y1 - body.y0, cx = (body.x0 + body.x1) / 2;
      const isFace = (id) => /(eye|iris|pupil|brow|mouth|lash|nose|face|cheek)/i.test(id) && !/hand|arm|body/i.test(id);
      const face = st.bounds(isFace);
      const views = { full: body };
      // Upper body: from the top of the head down to about the waist.
      views.upper = { x0: body.x0, x1: body.x1, y0: body.y1 - h * 0.5, y1: body.y1 };
      if (face && face.y1 > face.y0 && face.y0 > body.y0) {
        // Face: from the top of the head to the neck, centred on the face.
        const fcx = (face.x0 + face.x1) / 2, bottom = face.y0 - (body.y1 - face.y0) * 0.45;
        const fh = body.y1 - bottom;
        views.head = { x0: fcx - fh * 0.5, x1: fcx + fh * 0.5, y0: bottom, y1: body.y1 };
      } else {
        views.head = { x0: cx - h * 0.1, x1: cx + h * 0.1, y0: body.y1 - h * 0.2, y1: body.y1 };
      }
      return views;
    }

    setView(view) {
      this.manualView = false;
      this.viewName = view;
      if (view === "full") this.stage.fit(this.views.full, 0.015);
      else this.stage.fit(this.views[view] || this.views.full, 0.02, true);
      for (const b of document.querySelectorAll("[data-view]")) pressed(b, b.dataset.view === view);
    }

    // Matches the canvas's drawing size to its size on screen. Returns true if it changed.
    resize() {
      const c = document.getElementById("stage"), r = c.getBoundingClientRect();
      const dpr = Math.min(2, root.devicePixelRatio || 1);
      const W = Math.max(64, Math.round(r.width * dpr)), H = Math.max(64, Math.round(r.height * dpr));
      if (c.width === W && c.height === H) return false;
      if (this.stage.user) this.stage.resize(W, H); else { c.width = W; c.height = H; }
      return true;
    }

    // ---------------------------------------------------------------- building the page

    paramName(id) {
      const own = this.catalog.params.names[id] || {};
      return own[lang] || standardName(id) || own.en || readable(id);
    }

    buildUI() {
      this.buildHeader();
      this.buildPlayback();
      this.buildButtons();
      this.buildParams();
      this.bindStageMouse();
      document.addEventListener("keydown", (e) => this.key(e));
      this.ui = true;
      this.mark();
      document.body.classList.add("ready");
    }

    buildHeader() {
      const toggles = document.getElementById("toggles");
      const toggle = (text, key, enabled) => {
        const b = el("button", { class: "toggle", type: "button", disabled: !enabled }, label(text));
        pressed(b, this[key]);
        b.addEventListener("click", () => {
          this[key] = !this[key];
          pressed(b, this[key]);
          if (key === "usePhysics") this.stage.resetPhysics();
        });
        return b;
      };
      const st = this.stage;
      toggles.append(toggle("sway", "usePhysics", st.hasPhysics()), toggle("blink", "useBlink", st.groups.EyeBlink.length > 0),
        toggle("talk", "useTalk", st.groups.LipSync.length > 0));
    }

    buildPlayback() {
      const bar = document.getElementById("playback");
      this.playButton = el("button", { type: "button", class: "play", title: () => `${T.play} / ${T.pause} (Space)` });
      this.playButton.addEventListener("click", () => this.togglePause());
      const speed = el("select", { class: "speed", title: label("speed"), "aria-label": label("speed") });
      for (const s of [0.25, 0.5, 1]) speed.append(el("option", { value: s }, `${s}×`));
      speed.value = "1";
      speed.addEventListener("change", () => { this.speed = +speed.value; });
      this.seek = el("input", { type: "range", class: "seek", min: 0, max: 1000, value: 0, disabled: true, "aria-label": label("seek") });
      this.seek.addEventListener("input", () => {
        if (!this.current) return;
        this.replayTo(+this.seek.value / 1000 * this.current.stage.duration);
      });
      this.timeText = el("span", { class: "time" });
      const views = el("div", { class: "views", role: "group", "aria-label": label("view") });
      for (const k of ["full", "upper", "head"]) {
        views.append(el("button", { type: "button", "data-view": k, onclick: () => this.setView(k) }, label(k === "head" ? "headView" : k)));
      }
      bar.append(this.playButton, speed, el("div", { class: "track" }, this.seek, this.timeText), views);
    }

    buildButtons() {
      const panel = document.getElementById("buttons");
      const row = (title) => {
        const list = el("div", { class: "chips", role: "group", "aria-label": title });
        panel.append(el("div", { class: "rowtitle" }, title), list);
        return list;
      };
      const chip = (key, label, title, onclick) => el("button", { type: "button", class: "chip", title, onclick },
        el("span", { class: "key" }, key || ""), el("span", { class: "label" }, label));
      const exprRow = row(label("expressions"));
      const normal = translated(this.catalog.normal.label);
      this.exprButtons = [chip(this.catalog.normal.key, normal, normal, () => this.toggleExpression(-1))];
      this.expressions.forEach((x, i) => this.exprButtons.push(chip(x.key, () => motionName(x), x.name, () => this.toggleExpression(i))));
      exprRow.append(...this.exprButtons);
      // Keep playback indices and shortcuts in model order across both rows.
      this.gestureButtons = this.gestures.map((g, i) => chip(g.key, () => motionName(g),
        `${g.group} / ${g.tag} (${g.file})`, () => this.toggleGesture(i)));
      for (const [title, reaction] of [[label("gestures"), false], [label("reactions"), true]]) {
        const buttons = this.gestureButtons.filter((_, i) => !!this.gestures[i].reaction === reaction);
        if (buttons.length) row(title).append(...buttons);
      }
      if (this.idles.length) {
        const iRow = row(label("idle"));
        this.idleButtons = [chip("", label("none"), label("none"), () => this.toggleIdle(-1)),
          ...this.idles.map((m, i) => chip("", () => motionName(m), `${m.group} / ${m.tag} (${m.file})`, () => this.toggleIdle(i)))];
        iRow.append(...this.idleButtons);
      } else this.idleButtons = [];
      this.buildKeys();
    }

    buildKeys() {
      this.keys = new Map();
      if (this.catalog.normal.key) this.keys.set(this.catalog.normal.key.toUpperCase(), () => this.toggleExpression(-1));
      this.expressions.forEach((x, i) => { if (x.key) this.keys.set(x.key.toUpperCase(), () => this.toggleExpression(i)); });
      this.gestures.forEach((g, i) => { if (g.key) this.keys.set(g.key.toUpperCase(), () => this.toggleGesture(i)); });
    }

    buildParams() {
      const st = this.stage, panel = document.getElementById("params");
      this.sliders = [];
      this.padList = [];
      const head = el("div", { class: "phead" }, el("b", {}, label("adjust")));
      const reset = el("button", { type: "button", class: "reset" }, label("resetAll"));
      reset.addEventListener("click", () => this.resetAll());
      head.append(reset);
      panel.append(head);
      const body = el("div", { class: "pbody" });
      panel.append(body);
      const has = (id) => st.ids.indexOf(id) >= 0;
      for (const g of this.catalog.params.layout) {
        const pads = (g.pads || []).filter((p) => has(p.x) && has(p.y));
        const ids = (g.sliders || []).filter(has);
        if (!pads.length && !ids.length) continue;
        body.append(el("h4", {}, translated(g.title)));
        if (pads.length) {
          const box = el("div", { class: "pads" });
          for (const p of pads) box.append(this.pad(translated(p.label), st.ids.indexOf(p.x), st.ids.indexOf(p.y)));
          body.append(box);
        }
        if (ids.length) {
          const grid = el("div", { class: "grid" });
          for (const id of ids) grid.append(this.slider(st.ids.indexOf(id)));
          body.append(grid);
        }
      }
      // Every parameter of the model, including any it adds, folded away.
      const all = el("details", { class: "all" }, el("summary", {}, () => `${T.allParams} (${st.ids.length})`));
      const outputs = st.physicsOutputIds(), own = this.catalog.params.groups;
      const sections = new Map();
      st.ids.forEach((id, i) => {
        const key = own[id] ? "group:" + own[id] : category(id, outputs);
        if (!sections.has(key)) sections.set(key, []);
        sections.get(key).push(i);
      });
      const order = Object.keys(T.cats);
      const rank = (k) => (order.indexOf(k) < 0 ? order.length : order.indexOf(k));
      for (const [key, list] of [...sections].sort((a, b) => rank(a[0]) - rank(b[0]))) {
        const group = own[st.ids[list[0]]];
        const groupName = () => {
          if (!group) return T.cats[key];
          if (lang === "en" && japanese.test(group)) return T.cats[category(st.ids[list[0]], outputs)];
          return group;
        };
        all.append(el("h5", {}, groupName));
        const grid = el("div", { class: "grid" });
        for (const i of list) grid.append(this.slider(i));
        all.append(grid);
      }
      body.append(all);
    }

    slider(i) {
      const st = this.stage, id = st.ids[i], values = st.values();
      const lo = st.min[i], hi = st.max[i];
      const input = el("input", { type: "range", min: lo, max: hi, step: (hi - lo) / 400 || 0.01, value: values[i],
        "aria-label": () => this.paramName(id) });
      const out = el("span", { class: "val" }, fmt(values[i]));
      const row = el("label", { class: "param", title: () => `${id}\n${T.pinHint}` }, el("span", { class: "name" }, () => this.paramName(id)), out, input);
      input.addEventListener("input", () => { this.pin(i, +input.value); });
      row.addEventListener("dblclick", () => { this.unpin(i); });
      this.sliders.push({ i, input, out, row });
      return row;
    }

    pad(title, xi, yi) {
      const st = this.stage;
      const dot = el("i", { class: "dot" });
      const area = el("div", { class: "pad", title: () => `${st.ids[xi]} / ${st.ids[yi]}\n${T.pinHint}` }, el("i", { class: "cross" }), dot);
      const val = el("span", { class: "val" });
      const wrap = el("div", { class: "padwrap" }, el("div", { class: "padhead" }, el("span", {}, title), val), area);
      const set = (ev) => {
        const r = area.getBoundingClientRect();
        const fx = Math.min(1, Math.max(0, (ev.clientX - r.left) / r.width));
        const fy = Math.min(1, Math.max(0, (ev.clientY - r.top) / r.height));
        this.pin(xi, st.min[xi] + fx * (st.max[xi] - st.min[xi]));
        this.pin(yi, st.max[yi] - fy * (st.max[yi] - st.min[yi]));
      };
      area.addEventListener("pointerdown", (ev) => { area.setPointerCapture(ev.pointerId); set(ev); });
      area.addEventListener("pointermove", (ev) => { if (area.hasPointerCapture(ev.pointerId)) set(ev); });
      area.addEventListener("dblclick", () => { this.unpin(xi); this.unpin(yi); });
      this.padList.push({ xi, yi, dot, val, wrap });
      return wrap;
    }

    // Marks the chosen buttons; called after every change of state.
    mark() {
      if (!this.ui) return;
      this.exprButtons.forEach((b, i) => pressed(b, i - 1 === this.expressionIndex));
      this.idleButtons.forEach((b, i) => pressed(b, i - 1 === (this.idle ? this.idles.indexOf(this.idle) : -1)));
      this.syncUI();
    }

    syncUI() {
      const st = this.stage, values = st.values();
      for (const s of this.sliders) {
        const v = values[s.i], pinned = this.pins.has(s.i);
        s.out.textContent = fmt(v);
        s.row.classList.toggle("pinned", pinned);
        if (!pinned || document.activeElement !== s.input) s.input.value = v;
      }
      for (const p of this.padList) {
        const fx = (values[p.xi] - st.min[p.xi]) / (st.max[p.xi] - st.min[p.xi] || 1);
        const fy = (st.max[p.yi] - values[p.yi]) / (st.max[p.yi] - st.min[p.yi] || 1);
        p.dot.style.left = `${fx * 100}%`;
        p.dot.style.top = `${fy * 100}%`;
        p.val.textContent = `${fmt(values[p.xi])}, ${fmt(values[p.yi])}`;
        p.wrap.classList.toggle("pinned", this.pins.has(p.xi) || this.pins.has(p.yi));
      }
      this.syncPlayback();
    }

    syncPlayback() {
      const playing = this.oneShot && this.oneShot.entry;
      this.gestureButtons.forEach((b, i) => pressed(b, playing === this.gestures[i]));
      const g = this.current, dur = g ? g.stage.duration : 0;
      const t = this.oneShot ? Math.min(dur, this.now - this.oneShot.start) : dur;
      this.seek.disabled = !g || !(dur > 0);
      if (document.activeElement !== this.seek) this.seek.value = g && dur > 0 ? Math.round(t / dur * 1000) : 0;
      this.timeText.textContent = g ? `${motionName(g)}  ${t.toFixed(2)} / ${dur.toFixed(2)} ${T.seconds}` : T.noGesture;
      this.seek.setAttribute("aria-valuetext", this.timeText.textContent);
      this.playButton.textContent = this.paused ? "▶" : "❚❚";
      this.playButton.setAttribute("aria-label", this.paused ? T.play : T.pause);
      this.playButton.classList.toggle("paused", this.paused);
    }

    key(e) {
      if (e.target && /input|select|textarea/i.test(e.target.tagName) && e.target.type !== "range") return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      // A held key repeats. It must not switch a choice on and off, through a shortcut or by
      // pressing a focused button again.
      if (e.repeat && (e.key === "Enter" || e.key === " ") && e.target?.closest?.(".chip")) { e.preventDefault(); return; }
      if (e.key === " ") {
        if (e.target?.closest?.("button, summary")) return;
        this.togglePause(); e.preventDefault(); return;
      }
      const f = this.keys.get(e.key.toUpperCase());
      if (f) { if (!e.repeat) f(); e.preventDefault(); }
    }

    bindStageMouse() {
      const c = this.stage.canvas;
      let drag = null;
      c.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, y: e.clientY, v: { ...this.stage.view } }; c.setPointerCapture(e.pointerId); });
      c.addEventListener("pointermove", (e) => {
        if (!drag) return;
        this.manualView = true;
        const dpr = c.width / c.clientWidth, v = this.stage.view;
        v.x = drag.v.x - (e.clientX - drag.x) * dpr / v.scale;
        v.y = drag.v.y + (e.clientY - drag.y) * dpr / v.scale;
      });
      c.addEventListener("lostpointercapture", () => { drag = null; });
      c.addEventListener("wheel", (e) => {
        e.preventDefault();
        this.manualView = true;
        const v = this.stage.view, r = c.getBoundingClientRect(), dpr = c.width / c.clientWidth;
        const px = (e.clientX - r.left) * dpr - c.width / 2, py = c.height / 2 - (e.clientY - r.top) * dpr;
        const mx = v.x + px / v.scale, my = v.y + py / v.scale;
        v.scale *= Math.exp(-e.deltaY * 0.0015);
        v.x = mx - px / v.scale; v.y = my - py / v.scale;
      }, { passive: false });
      c.addEventListener("dblclick", () => this.setView(this.viewName));
    }
  }

  // ------------------------------------------------------------------ start

  function showError(html) {
    const box = document.getElementById("message");
    box.innerHTML = "";
    box.append(...html);
    document.body.classList.add("error");
  }

  function addScript(file) {
    return new Promise(async (resolve, reject) => {
      const s = document.createElement("script");
      s.src = URL.createObjectURL(new Blob([await file.text()], { type: "text/javascript" }));
      s.onload = resolve;
      s.onerror = reject;
      document.head.append(s);
    });
  }

  function coreMissing(manifest) {
    const pick = el("input", { type: "file", accept: ".js", multiple: true });
    pick.addEventListener("change", async () => {
      const chosen = Array.from(pick.files || []);
      // The Core first: the Framework refers to it.
      chosen.sort((a, b) => (/cubismcore/i.test(b.name) ? 1 : 0) - (/cubismcore/i.test(a.name) ? 1 : 0));
      for (const f of chosen) await addScript(f);
      document.body.classList.remove("error");
      start();
    });
    showError([
      el("p", {}, label("noCore")),
      el("p", {}, label("noCoreWhere"), el("br"), el("code", {}, manifest.core || "-"), el("br"), el("code", {}, manifest.framework || "-")),
      el("p", {}, label("noCoreFix")),
      el("label", { class: "pick" }, label("pickCore"), pick),
    ]);
  }

  // The Core may finish compiling its WebAssembly after the script tag has run.
  function waitForCore(timeoutMs) {
    return new Promise((resolve) => {
      const t0 = Date.now();
      const poll = () => {
        const C = root.Live2DCubismCore;
        let ok = false;
        try { ok = !!(C && C.Moc && C.Version && C.Version.csmGetVersion() > 0); } catch (e) { ok = false; }
        if (ok) resolve(C);
        else if (Date.now() - t0 > timeoutMs) resolve(null);
        else setTimeout(poll, 50);
      };
      poll();
    });
  }

  async function start() {
    translations.length = 0;
    const manifest = JSON.parse(document.getElementById("l2v-manifest").textContent);
    if (typeof DecompressionStream === "undefined") { showError([el("p", {}, label("noDecompress"))]); return; }
    document.getElementById("message").replaceChildren(el("span", {}, label("loading")));
    const C = await waitForCore(root.Live2DCubismCore ? 10000 : 300);
    const F = root.L2VFramework;
    if (!C || !F || !F.CubismFramework) { coreMissing(manifest); return; }
    try {
      const files = L2V.files || (L2V.files = await loadFiles(manifest));
      const app = new App(manifest, files, C, F);
      L2V.app = app;
      await app.init();
      document.getElementById("message").textContent = "";
    } catch (e) {
      console.error(e);
      const code = String(e && e.message || e);
      showError([el("p", {}, label("failed")), el("code", {}, () => T[code] || code)]);
    }
  }

  Object.assign(L2V, { App, start });
  if (typeof document !== "undefined" && document.getElementById("l2v-manifest")) {
    for (const b of document.querySelectorAll("#language button")) {
      b.addEventListener("click", () => setLanguage(b.dataset.lang));
    }
    setLanguage(lang);
    root.addEventListener("hashchange", () => setLanguage(initialLanguage()));
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
  }
})(typeof window !== "undefined" ? window : globalThis);
