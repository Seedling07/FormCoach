/* Browser-side YOLO26n-pose demo: video -> 17 keypoints -> squat count. */
(() => {
  const video = document.getElementById('video');
  const canvas = document.getElementById('canvas');
  const ctx = canvas.getContext('2d');
  const IS_MOBILE = /Android|iPhone|iPad/i.test(navigator.userAgent);
  const INPUT = IS_MOBILE ? 256 : 640;
  const MODEL = IS_MOBILE ? 'model-256.onnx' : 'model.onnx';
  const off = document.createElement('canvas');
  off.width = INPUT;
  off.height = INPUT;
  const octx = off.getContext('2d', { willReadFrequently: true });

  const $ = (id) => document.getElementById(id);
  $('modelBadge').textContent = IS_MOBILE ? 'ONNX 256' : 'ONNX 640';
  $('inputBadge').textContent = `输入 1×3×${INPUT}×${INPUT}`;
  const statusEl = $('status');
  const bigState = $('bigState');
  const runBtn = $('runBtn');
  const cameraBtn = $('cameraBtn');
  const stopBtn = $('stopBtn');
  const resetBtn = $('resetBtn');
  const exportBtn = $('exportBtn');
  const shotBtn = $('shotBtn');
  const setupEl = $('setup');
  const setupOk = $('setupOk');
  const setupBodyweight = $('setupBodyweight');
  const setupStart = $('setupStart');
  const setupCancel = $('setupCancel');
  const progress = $('progress');
  const issuesEl = $('issues');
  const summaryEl = $('summary');
  const historyEl = $('history');

  const SKELETON = [
    [5, 6], [5, 7], [7, 9], [6, 8], [8, 10],
    [5, 11], [6, 12], [11, 12], [11, 13], [13, 15], [12, 14], [14, 16],
  ];
  let session = null;
  let provider = 'wasm';
  let lastPoints = null;
  let rafId = 0;
  let running = false;
  let mode = 'file';
  let stream = null;
  let reps = 0;
  let phase = 'high';
  let minAngle = 180;
  let lastInferMs = 0;
  let lastLoopAt = 0;
  let loopFps = 0;
  let inferTimes = [];
  let processed = 0;
  let ankleGoodFrames = 0;
  let measuredFrames = 0;
  let lastReport = null;

  ort.env.wasm.wasmPaths = './';
  ort.env.wasm.numThreads = (typeof crossOriginIsolated !== 'undefined' && crossOriginIsolated)
    ? Math.min(4, navigator.hardwareConcurrency || 1) : 1;
  ort.env.wasm.simd = true;

  function setStatus(text) { statusEl.textContent = text; }
  function msText() {
    if (lastInferMs < 1) return '— ms';
    return loopFps > 0 ? `${lastInferMs.toFixed(0)} ms · ${loopFps.toFixed(0)} fps` : `${lastInferMs.toFixed(0)} ms`;
  }

  async function init() {
    try {
      setStatus('加载 ONNX Runtime Web 与 yolo26n-pose.onnx…');
      const preferred = ['wasm'];

      try {
        session = await ort.InferenceSession.create(MODEL, {
          executionProviders: preferred,
          graphOptimizationLevel: 'all',
        });
      } catch (gpuErr) {
        console.warn('WebGPU session failed, falling back to WASM', gpuErr);
        provider = 'wasm';
        session = await ort.InferenceSession.create(MODEL, {
          executionProviders: ['wasm'],
          graphOptimizationLevel: 'all',
        });
      }
      $('modelBadge').textContent = `ONNX ${INPUT}${usedProvider === 'webgpu' ? ' · WebGPU' : ''}`;
      bigState.textContent = '模型就绪';
      setStatus('点击“运行示例视频”，或授权摄像头实时推理。');
      runBtn.disabled = false;
      cameraBtn.disabled = !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    } catch (err) {
      bigState.textContent = '加载失败';
      setStatus(String(err && err.message ? err.message : err));
      console.error(err);
    }
  }

  function angle(a, b, c) {
    const ba = [a[0] - b[0], a[1] - b[1]];
    const bc = [c[0] - b[0], c[1] - b[1]];
    const n = Math.hypot(...ba) * Math.hypot(...bc);
    if (n < 1e-9) return NaN;
    const cos = Math.max(-1, Math.min(1, (ba[0] * bc[0] + ba[1] * bc[1]) / n));
    return (Math.acos(cos) * 180) / Math.PI;
  }

  function drawSkeleton(points, W, H) {
    ctx.lineWidth = 3;
    ctx.strokeStyle = 'rgba(235,245,255,.92)';
    ctx.fillStyle = '#38bdf8';
    for (const [a, b] of SKELETON) {
      if (points[a] && points[b]) {
        ctx.beginPath();
        ctx.moveTo(points[a][0], points[a][1]);
        ctx.lineTo(points[b][0], points[b][1]);
        ctx.stroke();
      }
    }
    for (const p of points) {
      if (p) {
        ctx.beginPath();
        ctx.arc(p[0], p[1], 4, 0, Math.PI * 2);
        ctx.fill();
      }
    }
  }

  function videoRect() {
    const vw = video.videoWidth || 720;
    const vh = video.videoHeight || 1280;
    const scale = Math.min(canvas.width / vw, canvas.height / vh);
    return {
      x: (canvas.width - vw * scale) / 2,
      y: (canvas.height - vh * scale) / 2,
      w: vw * scale,
      h: vh * scale,
    };
  }

  function drawPreview() {
    if (!running) { rafId = 0; return; }
    const rect = videoRect();
    ctx.fillStyle = "#0b1220";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    if (video.readyState >= 2) ctx.drawImage(video, rect.x, rect.y, rect.w, rect.h);
    if (lastPoints) drawSkeleton(lastPoints, canvas.width, canvas.height);
    rafId = requestAnimationFrame(drawPreview);
  }

  function startPreview() {
    if (!rafId) rafId = requestAnimationFrame(drawPreview);
  }

  function stopPreview() {
    if (rafId) cancelAnimationFrame(rafId);
    rafId = 0;
  }

  async function inferFrame() {
    const vw = video.videoWidth || 1280;
    const vh = video.videoHeight || 720;
    const scale = Math.min(INPUT / vw, INPUT / vh);
    const nw = Math.round(vw * scale);
    const nh = Math.round(vh * scale);
    const padX = (INPUT - nw) / 2;
    const padY = (INPUT - nh) / 2;

    octx.fillStyle = '#727272';
    octx.fillRect(0, 0, INPUT, INPUT);
    octx.drawImage(video, padX, padY, nw, nh);
    const rgba = octx.getImageData(0, 0, INPUT, INPUT).data;

    const input = new Float32Array(3 * INPUT * INPUT);
    for (let y = 0; y < INPUT; y++) {
      for (let x = 0; x < INPUT; x++) {
        const i = (y * INPUT + x) * 4;
        const j = y * INPUT + x;
        input[j] = rgba[i] / 255;
        input[INPUT * INPUT + j] = rgba[i + 1] / 255;
        input[2 * INPUT * INPUT + j] = rgba[i + 2] / 255;
      }
    }

    const t0 = performance.now();
    const tensor = new ort.Tensor('float32', input, [1, 3, INPUT, INPUT]);
    let out;
    try {
      out = await session.run({ images: tensor });
    } catch (runErr) {
      if (provider !== 'webgpu') throw runErr;
      console.warn('WebGPU run failed, falling back to WASM', runErr);
      provider = 'wasm';
      session = await ort.InferenceSession.create(MODEL, {
        executionProviders: ['wasm'],
        graphOptimizationLevel: 'all',
      });
      out = await session.run({ images: tensor });
      $('modelBadge').textContent = `ONNX ${INPUT}`;
    }
    lastInferMs = performance.now() - t0;
    inferTimes.push(lastInferMs);
    const data = out[session.outputNames[0]].data;

    // [1, 300, 57] = cx,cy,w,h,score,class, 17*(x,y,conf)
    let best = 0;
    let bestScore = 0;
    for (let i = 0; i < 300; i++) {
      const s = data[i * 57 + 4];
      if (s > bestScore) { bestScore = s; best = i; }
    }

    if (bestScore < 0.35) {
      lastPoints = null;
      $('hudRep').textContent = `REP ${reps}`;
      $('hudAngle').textContent = '膝角 —';
      $('hudFps').textContent = msText();
      return;
    }

    const rect = videoRect();
    const base = best * 57 + 6;
    const points = new Array(17).fill(null);
    const kconfs = new Array(17).fill(0);
    for (let j = 0; j < 17; j++) {
      const x = data[base + j * 3];
      const y = data[base + j * 3 + 1];
      const c = data[base + j * 3 + 2];
      kconfs[j] = c;
      if (c > 0.3) {
        const vx = (x - padX) / scale;
        const vy = (y - padY) / scale;
        points[j] = [rect.x + (vx / vw) * rect.w, rect.y + (vy / vh) * rect.h];
      }
    }
    lastPoints = points;

    measuredFrames += 1;
    if (kconfs[15] > 0.3 && kconfs[16] > 0.3) ankleGoodFrames += 1;
    const ankleCov = measuredFrames ? ankleGoodFrames / measuredFrames : 0;
    $('hudAnkle').textContent = `踝 ${(ankleCov * 100).toFixed(0)}%`;

    let knee = NaN;
    if (points[11] && points[13] && points[15]) {
      const l = angle(points[11], points[13], points[15]);
      const r = points[12] && points[14] && points[16]
        ? angle(points[12], points[14], points[16])
        : NaN;
      knee = Number.isFinite(l) && Number.isFinite(r) ? (l + r) / 2 : (Number.isFinite(l) ? l : r);
    }
    if (Number.isFinite(knee)) {
      if (phase === 'high' && knee < 150) { phase = 'down'; minAngle = knee; }
      else if (phase === 'down') {
        minAngle = Math.min(minAngle, knee);
        if (knee <= 110 || (knee > minAngle + 8 && knee < 150)) phase = 'bottom';
      } else if (phase === 'bottom') {
        minAngle = Math.min(minAngle, knee);
        if (knee > minAngle + 8) phase = 'up';
      } else if (phase === 'up') {
        if (knee >= 160) { reps += 1; phase = 'high'; }
      }
    }

    $('hudRep').textContent = `REP ${reps}`;
    $('hudAngle').textContent = Number.isFinite(knee) ? `膝角 ${knee.toFixed(1)}°` : '膝角 —';
    $('hudFps').textContent = msText();
    $('repCount').textContent = String(reps);
    if (mode === 'file' && Number.isFinite(video.duration) && video.duration > 0) {
      progress.style.width = `${Math.min(100, (video.currentTime / video.duration) * 100)}%`;
    }
    processed += 1;
  }

  async function loop() {
    if (!running) return;
    if (mode === 'file' && video.ended) { finish(); return; }
    try {
      await inferFrame();
      const now = performance.now();
      if (lastLoopAt) loopFps = loopFps ? loopFps * 0.8 + (1000 / (now - lastLoopAt)) * 0.2 : 1000 / (now - lastLoopAt);
      lastLoopAt = now;
    } catch (err) {
      console.error(err);
      setStatus(`推理失败：${err.message || err}`);
      running = false;
    }
    if (running) setTimeout(loop, 0);
  }

  const HISTORY_KEY = 'formcoach_history_v1';

  function loadHistory() {
    try {
      const raw = localStorage.getItem(HISTORY_KEY);
      return raw ? JSON.parse(raw) : [];
    } catch (_) {
      return [];
    }
  }

  function renderHistory() {
    const items = loadHistory();
    if (!items.length) {
      historyEl.textContent = '还没有记录';
      return;
    }
    historyEl.innerHTML = items
      .slice(-5)
      .reverse()
      .map((it) => {
        const d = new Date(it.ts);
        const hh = String(d.getHours()).padStart(2, '0');
        const mm = String(d.getMinutes()).padStart(2, '0');
        const depth = Number.isFinite(it.minAngle) ? `${it.minAngle.toFixed(0)}°` : '—';
        return `<div style="display:flex;justify-content:space-between;border-bottom:1px solid #17283e;padding:4px 0">
          <span>${hh}:${mm} · ${it.reps} rep</span><span style="color:#8ba0ba">最低膝角 ${depth}</span></div>`;
      })
      .join('');
  }

  function saveSession() {
    if (reps <= 0) return;
    try {
      const items = loadHistory();
      const ankleCov = measuredFrames ? ankleGoodFrames / measuredFrames : 0;
      items.push({ ts: Date.now(), reps, minAngle: Number.isFinite(minAngle) ? minAngle : null, ankleCov });
      localStorage.setItem(HISTORY_KEY, JSON.stringify(items.slice(-20)));
      renderHistory();
    } catch (_) {
      /* localStorage unavailable: ignore */
    }
  }

  function sessionData(modeUsed) {
    const ankleCov = measuredFrames ? ankleGoodFrames / measuredFrames : 0;
    return {
      schema: 'formcoach.session.v1',
      generatedAt: new Date().toISOString(),
      mode: modeUsed,
      exercise: 'squat',
      variant: 'bodyweight',
      demo: modeUsed === 'file',
      reps,
      minKneeAngle: Number.isFinite(minAngle) ? Number(minAngle.toFixed(1)) : null,
      ankleCoverage: Number((ankleCov * 100).toFixed(1)),
      framesProcessed: processed,
      model: 'yolo26n-pose.onnx',
      rulesVersion: 'v0.1-provisional',
      note: modeUsed === 'file' ? 'overhead demo, not scored' : 'bodyweight squat, provisional thresholds',
    };
  }

  function downloadBlob(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
  }

  function exportJson() {
    if (!lastReport) return;
    const stamp = new Date().toISOString().replace(/[:.]/g, '-');
    downloadBlob(
      new Blob([JSON.stringify(lastReport, null, 2)], { type: 'application/json' }),
      `formcoach-${stamp}.json`
    );
  }

  function saveShot() {
    canvas.toBlob((blob) => {
      if (!blob) return;
      const stamp = new Date().toISOString().replace(/[:.]/g, '-');
      downloadBlob(blob, `formcoach-${stamp}.png`);
    }, 'image/png');
  }

  function showReport(modeUsed, perfText) {
    lastReport = sessionData(modeUsed);
    exportBtn.disabled = false;
    shotBtn.disabled = false;
    const depth = minAngle;
    const depthText = Number.isFinite(depth) ? `${depth.toFixed(1)}°` : '—';
    const ankleCov = measuredFrames ? ankleGoodFrames / measuredFrames : 0;
    if (modeUsed === 'file') {
      bigState.textContent = '演示结束';
      summaryEl.textContent = `计数 ${reps} 次 · 最低膝角 ${depthText} · 示例为过顶深蹲，阈值不适用`;
      issuesEl.innerHTML = '<div class="issue"><b>仅演示</b><br>这是过顶深蹲素材，不能按徒手深蹲阈值评分；深度数值只说明模型在跟踪膝角。</div>';
      return;
    }
    if (ankleCov < 0.70) {
      bigState.textContent = '拍摄质量不足';
      summaryEl.textContent = `脚踝覆盖 ${(ankleCov * 100).toFixed(0)}%（目标 ≥70%）· 本次不评估深度`;
      issuesEl.innerHTML = '<div class="issue bad"><b>脚踝出画</b><br>深度/平衡不可信。请后退或降低机位，让脚踝和脚掌完整入镜后重拍。</div>';
      setStatus(`已停止；处理 ${processed} 帧，脚踝覆盖不足，不评估深度。`);
      return;
    }
    bigState.textContent = '本次结束';
    summaryEl.textContent = `徒手深蹲 · 计数 ${reps} 次 · 最低膝角 ${depthText} · 踝覆盖 ${(ankleCov * 100).toFixed(0)}% · 暂定阈值`;
    if (Number.isFinite(depth) && depth > 115) {
      issuesEl.innerHTML = '<div class="issue bad"><b>深度不足</b><br>最低膝角 >115°。建议：箱式深蹲 3×8，臀部轻碰箱面，不坐下。阈值仍是暂定值。</div>';
    } else if (reps > 0) {
      issuesEl.innerHTML = '<div class="issue"><b>保持动作质量</b><br>本次最低膝角在暂定范围内；下次加 1–2 次或减少休息。阈值仍是暂定值。</div>';
    } else {
      issuesEl.innerHTML = '<div class="issue"><b>没有完整 rep</b><br>请确保全身入镜、脚踝可见，并完成“站立→最低点→站立”。</div>';
    }
    if (perfText) setStatus(`已停止；处理 ${processed} 帧，平均 ${perfText}。`);
    saveSession();
  }

  function finish() {
    running = false;
    stopPreview();
    lastPoints = null;
    stopCamera();
    stopBtn.disabled = true;
    runBtn.disabled = false;
    cameraBtn.disabled = !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    const avg = inferTimes.length ? inferTimes.reduce((a, b) => a + b, 0) / inferTimes.length : 0;
    const perfText = avg >= 1 ? `${avg.toFixed(0)} ms/帧` : '计时不可用（headless 虚拟时间）';
    showReport('file', perfText);
  }

  function resetCounters() {
    reps = 0;
    phase = 'high';
    minAngle = 180;
    processed = 0;
    inferTimes = [];
    ankleGoodFrames = 0;
    measuredFrames = 0;
    lastPoints = null;
  lastLoopAt = 0;
  loopFps = 0;
    $('repCount').textContent = '0';
    $('hudRep').textContent = 'REP 0';
    $('hudAngle').textContent = '膝角 —';
    $('hudAnkle').textContent = '踝 —';
    $('hudFps').textContent = '— ms';
    progress.style.width = '0%';
    issuesEl.innerHTML = '';
    summaryEl.textContent = '处理中…';
    ctx.clearRect(0, 0, canvas.width, canvas.height);
  }

  function stopCamera() {
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      stream = null;
    }
    if (video.srcObject) video.srcObject = null;
  }

  function stopAll(showSummary = true) {
    running = false;
    stopPreview();
    lastPoints = null;
    stopCamera();
    video.pause();
    stopBtn.disabled = true;
    cameraBtn.disabled = !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    runBtn.disabled = false;
    if (showSummary) {
      const avg = inferTimes.length ? inferTimes.reduce((a, b) => a + b, 0) / inferTimes.length : 0;
      const perf = avg >= 1 ? `${avg.toFixed(0)} ms/帧` : '计时不可用';
      showReport(mode, perf);
    }
  }

  async function startFile() {
    if (!session) return;
    stopAll(false);
    mode = 'file';
    if (video.srcObject) {
      video.srcObject = null;
      video.src = 'sample.mp4';
      video.load();
    }
    video.loop = false;
    resetCounters();
    bigState.textContent = '推理中';
    setStatus('示例视频逐帧推理；播放速度可能慢于原速。');
    stopBtn.disabled = false;
    runBtn.disabled = true;
    cameraBtn.disabled = true;
    try {
      if (video.readyState < 2) {
        await new Promise((resolve) => video.addEventListener('loadeddata', resolve, { once: true }));
      }
      video.currentTime = 0;
      await video.play();
      running = true;
      startPreview();
      loop();
    } catch (err) {
      bigState.textContent = '无法播放';
      setStatus(`浏览器阻止播放：${err.message || err}`);
      stopAll(false);
    }
  }

  async function startCamera() {
    if (!session || !navigator.mediaDevices) return;
    stopAll(false);
    mode = 'camera';
    resetCounters();
    bigState.textContent = '请求摄像头…';
    setStatus('请在系统弹窗中允许摄像头；画面只在本机处理，不上传。');
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment', width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      video.srcObject = stream;
      video.loop = false;
      await video.play();
      running = true;
      startPreview();
      stopBtn.disabled = false;
      runBtn.disabled = true;
      cameraBtn.disabled = true;
      bigState.textContent = '摄像头推理中';
      setStatus('实时推理中；提示只用于演示，过顶/器械动作不适用徒手阈值。');
      loop();
    } catch (err) {
      bigState.textContent = '摄像头不可用';
      setStatus(`无法打开摄像头：${err.message || err}。需要 localhost 或 HTTPS。`);
      stopAll(false);
    }
  }

  runBtn.addEventListener('click', startFile);
  exportBtn.addEventListener('click', exportJson);
  shotBtn.addEventListener('click', saveShot);
  cameraBtn.addEventListener('click', () => {
    setupOk.checked = false;
    setupBodyweight.checked = false;
    setupStart.disabled = true;
    setupEl.hidden = false;
  });
  const syncSetup = () => {
    setupStart.disabled = !(setupOk.checked && setupBodyweight.checked);
  };
  setupOk.addEventListener('change', syncSetup);
  setupBodyweight.addEventListener('change', syncSetup);
  setupCancel.addEventListener('click', () => { setupEl.hidden = true; });
  setupStart.addEventListener('click', () => {
    setupEl.hidden = true;
    startCamera();
  });
  stopBtn.addEventListener('click', () => stopAll(true));
  resetBtn.addEventListener('click', () => {
    stopAll(false);
    setupEl.hidden = true;
    mode = 'file';
    video.src = 'sample.mp4';
    video.load();
    resetCounters();
    lastReport = null;
    exportBtn.disabled = true;
    shotBtn.disabled = true;
    summaryEl.textContent = '等待开始';
    bigState.textContent = '模型就绪';
    setStatus('点击“运行示例视频”，或授权摄像头实时推理。');
    runBtn.disabled = false;
    cameraBtn.disabled = !(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
  });

  // Optional headless/auto mode: ?auto=1 starts the sample video once ready.
  const params = new URLSearchParams(location.search);
  if (params.get('setup') === '1') setupEl.hidden = false;
  if (params.get('auto') === '1') {
    const timer = setInterval(() => {
      if (session) { clearInterval(timer); startFile(); }
    }, 500);
  }

  async function registerSW() {
    const pill = $('pwaState');
    if (!('serviceWorker' in navigator)) {
      pill.textContent = 'PWA 不可用';
      return;
    }
    if (IS_MOBILE) {
      pill.textContent = '本地服务模式';
      pill.classList.add('good');
      return;
    }
    if (location.protocol === 'file:') {
      pill.textContent = 'PWA 需 HTTP(S)';
      return;
    }
    try {
      await navigator.serviceWorker.register('sw.js');
      await navigator.serviceWorker.ready;
      pill.textContent = '离线缓存已就绪';
      pill.classList.add('good');
    } catch (err) {
      pill.textContent = 'PWA 注册失败';
      console.warn('SW registration failed', err);
    }
  }

  renderHistory();
  registerSW();
  init();
})();












