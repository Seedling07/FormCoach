(() => {
  const $ = (id) => document.getElementById(id);
  const headRow = $('headRow');
  const body = $('body');
  const clipInfo = $('clipInfo');
  const fillInfo = $('fillInfo');
  const checkInfo = $('checkInfo');
  const progress = $('progress');
  const statusEl = $('status');
  const raterEl = $('rater');
  const nextBtn = $('nextBtn');
  const exportAllBtn = $('exportAllBtn');
  const video = $('video');
  const videoHint = $('videoHint');
  const DEFAULT_CSV = '../prototype/out/calibration-raw/annotation_sheet.csv';
  const STORE = 'formcoach_annotations_v1';
  const blind = new URLSearchParams(location.search).get('blind') === '1';
  const keyFor = (clip) => `${STORE}:${clip}${blind ? ':blind' : ''}`;

  let headers = [];
  let rows = [];
  let allRows = [];
  let codes = [];
  let truth = {}; // rowIndex -> {code: value}
  let notes = {}; // rowIndex -> string
  let clipId = '';
  let stopAt = null;
  let videoMap = {};
  const raterKey = 'formcoach_rater_v1';

  function parseCsv(text) {
    const out = [];
    let row = [];
    let cell = '';
    let quoted = false;
    for (let i = 0; i < text.length; i++) {
      const c = text[i];
      if (quoted) {
        if (c === '"') {
          if (text[i + 1] === '"') { cell += '"'; i++; }
          else quoted = false;
        } else cell += c;
      } else if (c === '"') quoted = true;
      else if (c === ',') { row.push(cell); cell = ''; }
      else if (c === '\n') { row.push(cell); out.push(row); row = []; cell = ''; }
      else if (c === '\r') { /* skip */ }
      else cell += c;
    }
    if (cell.length || row.length) { row.push(cell); out.push(row); }
    return out.filter((r) => r.some((v) => v !== ''));
  }

  function toCsv(rowsOut) {
    return rowsOut
      .map((r) =>
        r
          .map((v) => {
            const s = String(v ?? '');
            return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
          })
          .join(',')
      )
      .join('\r\n');
  }

  function loadObjects(text) {
    const matrix = parseCsv(text);
    if (!matrix.length) throw new Error('CSV 为空');
    headers = matrix[0].map((h) => h.trim());
    rows = matrix.slice(1).map((r) => Object.fromEntries(headers.map((h, i) => [h, r[i] ?? ''])));
    allRows = rows.slice();
    const wanted = new URLSearchParams(location.search).get('clip');
    if (wanted) {
      rows = rows.filter((r) => r.clip_id === wanted);
      if (!rows.length) throw new Error(`没有 clip=${wanted} 的标注行`);
    } else {
      const firstClip = rows[0]?.clip_id;
      rows = rows.filter((r) => r.clip_id === firstClip);
    }
    codes = headers.filter((h) => h.endsWith('_engine')).map((h) => h.slice(0, -'_engine'.length));
    clipId = rows[0]?.clip_id || 'unknown';
    const rel = videoMap[clipId] || `prototype/data/raw/${clipId}.mp4`;
    const src = `../${rel.split('/').map(encodeURIComponent).join('/')}`;
    video.src = src;
    videoHint.textContent = `视频：${src}。点每行“▶”跳到该 rep；到 end_t 自动暂停。`;
  }

  function storageKey() { return keyFor(clipId); }

  function loadSaved() {
    try {
      const raw = localStorage.getItem(storageKey());
      if (raw) {
        const obj = JSON.parse(raw);
        truth = obj.truth || {};
        notes = obj.notes || {};
        if (obj.rater) raterEl.value = obj.rater;
      }
    } catch (_) { /* ignore */ }
  }

  function saveDraft() {
    try {
      localStorage.setItem(storageKey(), JSON.stringify({ truth, notes, rater: raterEl.value }));
      statusEl.textContent = '已保存到本机';
    } catch (_) {
      statusEl.textContent = '本机保存失败';
    }
  }

  function chip(status) {
    if (blind) return '<span class="chip">engine 隐藏</span>';
    const label = status === 'not_assessed' ? '未评估' : status;
    return `<span class="chip ${status || 'not_assessed'}">${label || '—'}</span>`;
  }

  function render() {
    clipInfo.textContent = `${clipId} · ${rows.length} rep`;
    headRow.innerHTML =
      '<th>组</th><th>#</th><th>时间</th>' +
      codes.map((c) => `<th>${c.replace('SQUAT_', '')}</th>`).join('') +
      '<th>备注</th>';

    body.innerHTML = rows
      .map((r, i) => {
        const t = truth[i] || {};
        const cells = codes
          .map((code) => {
            const eng = r[`${code}_engine`] || 'not_assessed';
            const val = t[code] || '';
            const opts = [
              ['pass', 'P'],
              ['warning', 'W'],
              ['fail', 'F'],
              ['not_assessed', '?'],
            ]
              .map(
                ([v, label]) =>
                  `<label class="${val === v ? 'sel' : ''}"><input type="radio" name="r${i}_${code}" value="${v}" ${
                    val === v ? 'checked' : ''
                  }/>${label}</label>`
              )
              .join('');
            return `<td>${chip(eng)}<div class="truth" data-row="${i}" data-code="${code}">${opts}</div></td>`;
          })
          .join('');
        return `<tr id="row-${i}"><td>${r.set_index || ''}</td><td>${r.rep_index || i + 1}</td>
          <td class="num">${Number(r.start_t || 0).toFixed(1)}–${Number(r.end_t || 0).toFixed(1)}s<br>
          <button class="playBtn" data-start="${r.start_t || 0}" data-end="${r.end_t || 0}">▶</button></td>
          ${cells}
          <td><input class="notes" type="text" data-note="${i}" value="${escapeAttr(notes[i] || '')}" placeholder="备注"/></td></tr>`;
      })
      .join('');

    body.querySelectorAll('.truth input').forEach((el) => {
      el.addEventListener('change', (e) => {
        const box = e.target.closest('.truth');
        const i = Number(box.dataset.row);
        const code = box.dataset.code;
        truth[i] = truth[i] || {};
        truth[i][code] = e.target.value;
        box.querySelectorAll('label').forEach((l) => l.classList.toggle('sel', l.contains(e.target)));
        updateProgress();
        saveDraft();
      });
    });
    body.querySelectorAll('input[data-note]').forEach((el) => {
      el.addEventListener('input', () => {
        notes[Number(el.dataset.note)] = el.value;
        saveDraft();
      });
    });
    body.querySelectorAll('.playBtn').forEach((el) => {
      el.addEventListener('click', () => {
        const start = Number(el.dataset.start);
        const end = Number(el.dataset.end);
        video.currentTime = start;
        stopAt = end;
        video.play().catch(() => {
          videoHint.textContent = '浏览器阻止自动播放；请手动点视频播放键。';
        });
      });
    });
    updateProgress();
  }

  function updateProgress() {
    let total = 0;
    let filled = 0;
    const perCode = {};
    codes.forEach((c) => { perCode[c] = { req: 0, filled: 0 }; });
    rows.forEach((r, i) => {
      codes.forEach((c) => {
        const eng = r[`${c}_engine`] || 'not_assessed';
        if (eng === 'not_assessed') return;
        total++;
        perCode[c].req++;
        if (truth[i] && truth[i][c]) {
          filled++;
          perCode[c].filled++;
        }
      });
    });
    fillInfo.textContent = `${filled} / ${total}`;
    progress.style.width = total ? `${(filled / total) * 100}%` : '0%';
    checkInfo.innerHTML = codes
      .map((c) => `<span class="pill">${c.replace('SQUAT_', '')} ${perCode[c].filled}/${perCode[c].req}</span>`)
      .join('');
  }

  function nextUnfilled() {
    for (let i = 0; i < rows.length; i++) {
      const r = rows[i];
      for (const c of codes) {
        const eng = r[`${c}_engine`] || 'not_assessed';
        if (eng === 'not_assessed') continue;
        if (!(truth[i] && truth[i][c])) {
          const tr = document.getElementById(`row-${i}`);
          if (tr) {
            tr.scrollIntoView({ behavior: 'smooth', block: 'center' });
            tr.classList.add('focus');
            setTimeout(() => tr.classList.remove('focus'), 2500);
          }
          statusEl.textContent = `下一个：组 ${r.set_index} / rep ${r.rep_index} / ${c.replace('SQUAT_', '')}`;
          return;
        }
      }
    }
    statusEl.textContent = '必填项已全部填写，可以导出 CSV。';
  }

  function escapeAttr(s) {
    return String(s).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;');
  }

  function exportCsv() {
    const out = [headers.slice()];
    rows.forEach((r, i) => {
      const line = headers.map((h) => {
        if (h.endsWith('_truth')) {
          const code = h.slice(0, -'_truth'.length);
          return (truth[i] && truth[i][code]) || '';
        }
        if (h === 'rater_id') return raterEl.value;
        if (h === 'notes') return notes[i] || '';
        if (h === 'reviewed') return truth[i] && Object.keys(truth[i]).length ? '1' : '';
        return r[h] ?? '';
      });
      out.push(line);
    });
    const blob = new Blob([toCsv(out)], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `annotation_sheet_filled_${clipId}${blind ? '_blind' : ''}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    statusEl.textContent = '已导出 CSV';
  }

  async function exportAll() {
    const saved = {};
    for (const clip of new Set(allRows.map((r) => r.clip_id))) {
      try {
        const raw = localStorage.getItem(keyFor(clip));
        if (raw) saved[clip] = JSON.parse(raw);
      } catch (_) { /* ignore */ }
    }
    if (!Object.keys(saved).length) {
      statusEl.textContent = '本机没有保存的 truth；先填几项再导出。';
      return;
    }
    const counters = {};
    const out = [headers.slice()];
    allRows.forEach((r) => {
      const clip = r.clip_id;
      const idx = counters[clip] || 0;
      counters[clip] = idx + 1;
      const obj = saved[clip] || {};
      const t = (obj.truth && obj.truth[idx]) || {};
      const n = (obj.notes && obj.notes[idx]) || '';
      out.push(
        headers.map((h) => {
          if (h.endsWith('_truth')) return t[h.slice(0, -'_truth'.length)] || '';
          if (h === 'rater_id') return obj.rater || raterEl.value;
          if (h === 'notes') return n;
          if (h === 'reviewed') return Object.keys(t).length ? '1' : '';
          return r[h] ?? '';
        })
      );
    });
    const blob = new Blob([toCsv(out)], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `annotation_sheet_all_filled${blind ? '_blind' : ''}.csv`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 2000);
    statusEl.textContent = '已导出全部本机 truth（含所有片段）';
  }

  async function loadDefault() {
    try {
      try {
        const vm = await fetch('../prototype/out/calibration-raw/videos.json', { cache: 'no-store' });
        if (vm.ok) videoMap = await vm.json();
      } catch (_) { /* map optional */ }
      const res = await fetch(DEFAULT_CSV, { cache: 'no-store' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      loadObjects(await res.text());
      loadSaved();
      render();
      statusEl.textContent = blind ? '盲评模式：engine 状态已隐藏，请独立判断。' : '已载入默认标注表';
    } catch (err) {
      statusEl.textContent = '无法自动载入，请点“载入 CSV”';
      clipInfo.textContent = '未载入';
    }
  }

  $('saveBtn').addEventListener('click', saveDraft);
  nextBtn.addEventListener('click', nextUnfilled);
  $('exportBtn').addEventListener('click', exportCsv);
  exportAllBtn.addEventListener('click', exportAll);
  $('fileInput').addEventListener('change', async (e) => {
    const f = e.target.files[0];
    if (!f) return;
    loadObjects(await f.text());
    truth = {};
    notes = {};
    loadSaved();
    render();
    statusEl.textContent = `已载入 ${f.name}`;
  });
  raterEl.addEventListener('input', saveDraft);
  const savedRater = localStorage.getItem(raterKey);
  if (savedRater) raterEl.value = savedRater;
  raterEl.addEventListener('change', () => localStorage.setItem(raterKey, raterEl.value));
  video.addEventListener('timeupdate', () => {
    if (stopAt !== null && video.currentTime >= stopAt) {
      video.pause();
      stopAt = null;
    }
  });

  loadDefault();
})();

