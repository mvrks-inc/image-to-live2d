// The model on the official Cubism Web Framework, built by setup from the user's own Cubism SDK for
// Web (global L2VFramework) on top of its Core (global Live2DCubismCore). Everything that moves or
// draws the model is done by Framework calls: motions, expressions, eye blink, physics, pose and the
// WebGL renderer. This file only loads the embedded files into it, keeps the camera, uploads the
// textures, and answers the Framework's shader requests from the built Framework itself.
"use strict";

(function (root) {
  const L2V = root.L2V || (root.L2V = {});
  const SHADERS = "l2v-shaders:/";

  // The Framework fetches its shader files by URL; a page opened from a file cannot fetch, so
  // requests under SHADERS are answered from the shader table that setup built into the bundle.
  let shaderRequests = [];
  function serveShaders(table) {
    if (root.fetch && root.fetch.l2vShaders) return;
    const original = root.fetch ? root.fetch.bind(root) : null;
    const shim = (input, init) => {
      const url = typeof input === "string" ? input : input && input.url;
      if (url && url.startsWith(SHADERS)) {
        const name = url.slice(SHADERS.length);
        const p = Promise.resolve(name in table ? new Response(table[name]) : new Response("", { status: 404 }));
        shaderRequests.push(p);
        return p;
      }
      return original ? original(input, init) : Promise.reject(new Error("fetch"));
    };
    shim.l2vShaders = true;
    root.fetch = shim;
  }

  const json = (buf) => JSON.parse(new TextDecoder().decode(buf).replace(/^﻿/, ""));
  const EMPTY_EXPRESSION = new TextEncoder().encode(
    '{"Type":"Live2D Expression","FadeInTime":0.25,"FadeOutTime":0.25,"Parameters":[]}').buffer;

  class Stage {
    // F: the built Framework, C: the Core, files: path -> ArrayBuffer, model3: path of the .model3.json
    constructor(F, C, canvas, files, model3) {
      this.F = F; this.C = C; this.canvas = canvas;
      const base = model3.includes("/") ? model3.replace(/[^/]*$/, "") : "";
      // Match the relative paths used by viewer.py, including references like ./textures/a.png.
      const at = (ref) => ref ? files[base + ref.split("/").filter(p => p && p !== ".").join("/")] : undefined;
      this.at = at;
      const settingBuffer = files[model3];
      this.settings = json(settingBuffer);
      const refs = this.settings.FileReferences || {};

      if (!F.CubismFramework.isStarted()) {
        const option = new F.Option();
        option.logFunction = (m) => console.log(m);
        option.loggingLevel = F.LogLevel.LogLevel_Warning;
        F.CubismFramework.startUp(option);
      }
      if (!F.CubismFramework.isInitialized()) {
        // Sized once for this model, so that the Core's memory does not grow while the page runs.
        const unit = 16 * 1024 * 1024, moc = at(refs.Moc).byteLength;
        F.CubismFramework.initialize(Math.ceil((moc * 3 + 64 * 1024 * 1024) / unit) * unit);
      }
      const mocBuffer = at(refs.Moc);
      const V = C.Version;
      if (V && V.csmGetMocVersion && V.csmGetMocVersion(mocBuffer) > V.csmGetLatestMocVersion()) throw new Error("moc-newer");

      const setting = new F.CubismModelSettingJson(settingBuffer, settingBuffer.byteLength);
      // A subclass is how the Framework lets an application reach the model's managers.
      const ViewerModel = class extends F.CubismUserModel {
        motionManager() { return this._motionManager; }
        expressionManager() { return this._expressionManager; }
        physics() { return this._physics; }
        pose() { return this._pose; }
      };
      const user = new ViewerModel();
      user.loadModel(mocBuffer, true);
      if (!user.getModel()) throw new Error("moc-load");
      this.user = user;
      this.model = user.getModel();
      this.idOf = (s) => F.CubismFramework.getIdManager().getId(s);

      // expressions, gestures and idles
      this.expressions = [];
      (refs.Expressions || []).forEach((e, index) => {
        const b = at(e.File);
        if (b) this.expressions.push({ index, name: e.Name, file: e.File, motion: user.loadExpression(b, b.byteLength, e.Name) });
      });
      this.neutral = user.loadExpression(EMPTY_EXPRESSION, EMPTY_EXPRESSION.byteLength, "");
      const blinkIds = [], lipIds = [];
      for (let i = 0; i < setting.getEyeBlinkParameterCount(); i++) blinkIds.push(setting.getEyeBlinkParameterId(i));
      for (let i = 0; i < setting.getLipSyncParameterCount(); i++) lipIds.push(setting.getLipSyncParameterId(i));
      this.motions = [];
      for (const [group, list] of Object.entries(refs.Motions || {})) {
        list.forEach((e, index) => {
          const b = at(e.File);
          if (!b) return;
          const motion = user.loadMotion(b, b.byteLength, `${group}_${index}`, null, null, setting, group, index);
          if (motion) motion.setEffectIds(blinkIds, lipIds);
          if (motion) this.motions.push({ group, index, entry: e, motion, duration: motion.getDuration() });
        });
      }
      if (refs.Physics && at(refs.Physics)) user.loadPhysics(at(refs.Physics), at(refs.Physics).byteLength);
      if (refs.Pose && at(refs.Pose)) user.loadPose(at(refs.Pose), at(refs.Pose).byteLength);
      this.physicsJson = refs.Physics && at(refs.Physics) ? json(at(refs.Physics)) : null;
      this.blinkIds = blinkIds;
      this.eyeBlink = blinkIds.length ? F.CubismEyeBlink.create(setting) : null;
      this.groups = { EyeBlink: [], LipSync: [] };
      for (let i = 0; i < setting.getEyeBlinkParameterCount(); i++) this.groups.EyeBlink.push(setting.getEyeBlinkParameterId(i).getString());
      for (let i = 0; i < setting.getLipSyncParameterCount(); i++) this.groups.LipSync.push(setting.getLipSyncParameterId(i).getString());

      // parameters, for the controls
      const m = this.model, n = m.getParameterCount();
      this.ids = []; this.min = new Float32Array(n); this.max = new Float32Array(n); this.def = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        this.ids.push(m.getParameterId(i).getString());
        this.min[i] = m.getParameterMinimumValue(i);
        this.max[i] = m.getParameterMaximumValue(i);
        this.def[i] = m.getParameterDefaultValue(i);
      }
      this.handles = { idle: null, gesture: null };
      this.background = [0.96, 0.96, 0.96];
      this.view = { x: 0, y: 0, scale: 1 };
      this.drawableIds = [];
      for (let i = 0; i < m.getDrawableCount(); i++) this.drawableIds.push(m.getDrawableId(i).getString());
    }

    async startRenderer(images) {
      const F = this.F, user = this.user, canvas = this.canvas;
      const opts = { alpha: true, premultipliedAlpha: true, antialias: true, preserveDrawingBuffer: true };
      const gl = canvas.getContext("webgl2", opts) || canvas.getContext("webgl", opts);
      if (!gl) throw new Error("webgl");
      this.gl = gl;
      serveShaders(F.shaders || {});
      user.createRenderer(canvas.width, canvas.height);
      const r = user.getRenderer();
      r.startUp(gl);
      r.setIsPremultipliedAlpha(true);
      r.setIsCulling(true);
      r.useHighPrecisionMask(true);
      images.forEach((img, i) => r.bindTexture(i, this.texture(img)));
      this.renderer = r;
      // Load the shaders before the first draw.
      shaderRequests = [];
      r.loadShaders(SHADERS);
      await Promise.all(shaderRequests);
      await new Promise((res) => setTimeout(res, 0));
    }

    texture(img) {
      const gl = this.gl, t = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, t);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
      gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
      gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false);
      return t;
    }

    // ---------------------------------------------------------------- playing

    values() { return this.model.getModel().parameters.values; }

    // x: an entry of this.expressions, or null for the normal face.
    setExpression(x) {
      this.user.expressionManager().startMotion(x ? x.motion : this.neutral, false);
    }

    expression(index) { return this.expressions.find((x) => x.index === index) || null; }
    motion(group, index) { return this.motions.find((m) => m.group === group && m.index === index) || null; }

    // mo: an entry of this.motions, or null for no idle.
    startIdle(mo) {
      if (!mo) { this.handles.idle = null; return; }
      mo.motion.setLoop(true);
      this.handles.idle = this.user.motionManager().startMotionPriority(mo.motion, false, 1);
    }

    playGesture(mo) {
      if (!mo) return null;
      mo.motion.setLoop(false);
      this.handles.gesture = this.user.motionManager().startMotionPriority(mo.motion, false, 2);
      return mo;
    }

    stopMotions() { this.user.motionManager().stopAllMotions(); this.handles = { idle: null, gesture: null }; }

    gestureFinished() {
      return this.handles.gesture === null || this.user.motionManager().isFinishedByHandle(this.handles.gesture);
    }

    resetPhysics() { if (this.user.physics()) this.user.physics().initialize(); }
    hasPhysics() { return !!this.user.physics(); }

    // One frame: motions, expression, blink, mouth, fixed values, physics, fixed values, draw.
    frame(dt, o, draw = true) {
      const user = this.user, m = this.model;
      m.loadParameters();
      user.motionManager().updateMotion(m, dt);
      user.expressionManager().updateMotion(m, dt);
      if (o.blink && this.eyeBlink) {
        // A blink can close the eyes further, but should never undo a wink.
        const open = this.blinkIds.map(id => m.getParameterValueById(id));
        this.eyeBlink.updateParameters(m, dt);
        this.blinkIds.forEach((id, i) => m.multiplyParameterValueById(id, open[i]));
      }
      if (o.mouth !== null && o.mouth !== undefined) {
        for (const id of this.groups.LipSync) {
          const h = this.idOf(id), i = m.getParameterIndex(h);
          m.setParameterValueById(h, Math.max(m.getParameterValueById(h), o.mouth * m.getParameterMaximumValue(i)));
        }
      }
      for (const [i, v] of o.pins) m.setParameterValueByIndex(i, v);
      if (o.physics && user.physics()) {
        if (dt > 0) user.physics().evaluate(m, dt);
        else user.physics().interpolate(m, 1);
        for (const [i, v] of o.pins) m.setParameterValueByIndex(i, v);
      }
      if (user.pose()) user.pose().updateParameters(m, dt);
      m.update();
      if (draw) this.draw();
    }

    // ---------------------------------------------------------------- camera and drawing

    draw() {
      const gl = this.gl, W = this.canvas.width, H = this.canvas.height, v = this.view;
      if (!this.renderer) return;
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      gl.viewport(0, 0, W, H);
      const bg = this.background;
      if (bg) gl.clearColor(bg[0], bg[1], bg[2], 1); else gl.clearColor(0, 0, 0, 0);
      gl.clear(gl.COLOR_BUFFER_BIT);
      const sx = 2 * v.scale / W, sy = 2 * v.scale / H;
      const mvp = new this.F.CubismMatrix44();
      mvp.setMatrix(new Float32Array([sx, 0, 0, 0, 0, sy, 0, 0, 0, 0, 1, 0, -v.x * sx, -v.y * sy, 0, 1]));
      this.renderer.setMvpMatrix(mvp);
      this.renderer.setRenderState(null, [0, 0, W, H]);
      this.renderer.drawModel(SHADERS);
    }

    resize(W, H) {
      this.canvas.width = W; this.canvas.height = H;
      this.user.setRenderTargetSize(W, H);
    }

    // Fits a model-space box into the canvas with a margin (fraction of the box). With top, a box
    // narrower than the canvas's shape keeps its top edge at the top, and the room goes below.
    fit(box, margin, top = false) {
      const W = this.canvas.width, H = this.canvas.height;
      const bw = (box.x1 - box.x0) * (1 + 2 * margin), bh = (box.y1 - box.y0) * (1 + 2 * margin);
      const scale = Math.min(W / bw, H / bh);
      let y = (box.y0 + box.y1) / 2;
      if (top) y = box.y1 + (box.y1 - box.y0) * margin - H / 2 / scale;
      this.view = { x: (box.x0 + box.x1) / 2, y, scale };
    }

    // The model's whole canvas, as the previews frame it.
    canvasBox() {
      const c = this.model.getModel().canvasinfo;
      const x0 = -c.CanvasOriginX / c.PixelsPerUnit, y1 = c.CanvasOriginY / c.PixelsPerUnit;
      return { x0, x1: x0 + c.CanvasWidth / c.PixelsPerUnit, y0: y1 - c.CanvasHeight / c.PixelsPerUnit, y1 };
    }

    // Model-space bounds of the drawables that are visible now, optionally only some IDs.
    bounds(filter) {
      const m = this.model;
      let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
      for (let i = 0; i < m.getDrawableCount(); i++) {
        if (filter && !filter(this.drawableIds[i])) continue;
        if (!m.getDrawableDynamicFlagIsVisible(i) || m.getDrawableOpacity(i) <= 0) continue;
        const v = m.getDrawableVertices(i);
        for (let k = 0; k < v.length; k += 2) {
          if (v[k] < x0) x0 = v[k]; if (v[k] > x1) x1 = v[k];
          if (v[k + 1] < y0) y0 = v[k + 1]; if (v[k + 1] > y1) y1 = v[k + 1];
        }
      }
      return x0 <= x1 ? { x0, y0, x1, y1 } : null;
    }

    // Model-space bounds of what is actually drawn now (meshes have transparent margins, so their
    // vertices overstate the figure). Draws once over the whole canvas and reads the alpha back.
    pixelBounds() {
      const gl = this.gl, W = this.canvas.width, H = this.canvas.height;
      if (!gl || !this.renderer) return null;
      const view = this.view, bg = this.background;
      this.fit(this.canvasBox(), 0);
      this.background = null;
      this.draw();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      const px = new Uint8Array(W * H * 4);
      gl.readPixels(0, 0, W, H, gl.RGBA, gl.UNSIGNED_BYTE, px);
      const v = this.view;
      this.view = view;
      this.background = bg;
      let x0 = W, x1 = -1, y0 = H, y1 = -1;
      for (let y = 0; y < H; y++) {
        for (let x = 0, k = y * W * 4 + 3; x < W; x++, k += 4) {
          if (px[k] > 24) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; }
        }
      }
      if (x1 < 0) return null;
      // readPixels rows start at the bottom, as model y does.
      const mx = (x) => v.x + (x - W / 2) / v.scale, my = (y) => v.y + (y - H / 2) / v.scale;
      return { x0: mx(x0), x1: mx(x1 + 1), y0: my(y0), y1: my(y1 + 1) };
    }

    // Parameters written by physics, for grouping the sliders.
    physicsOutputIds() {
      const ids = new Set();
      for (const s of (this.physicsJson && this.physicsJson.PhysicsSettings) || []) {
        for (const o of s.Output || []) ids.add(o.Destination && o.Destination.Id);
      }
      return ids;
    }
  }

  Object.assign(L2V, { Stage });
})(typeof window !== "undefined" ? window : globalThis);
