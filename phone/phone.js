/* 行動碟管家手機頁：用手機內建的 Face ID／臉部解鎖（WebAuthn 平台驗證器，一定要「使用者驗證」）保管保險箱的手機鑰匙。
 *
 * 配對：電腦 QR 碼 → 這一頁 → PeerJS 連回電腦（訊息再用 QR 碼裡的一次性金鑰 AES-GCM 加密）→ 收到手機鑰匙
 *      → 建立一把只存在這支手機的通行金鑰（Face ID 保護）→ 用它的 PRF 輸出（支援時）加密手機鑰匙後存在手機 → 回報電腦。
 * 解鎖：電腦 QR 碼 → 這一頁 → 顯示哪台電腦要開哪個保險箱 → Face ID → 解出手機鑰匙 → 加密傳回電腦。
 *
 * 不支援 PRF 的瀏覽器：手機鑰匙用「不可匯出」的 AES 金鑰加密存在 IndexedDB，每次取出前一樣要先通過 Face ID。
 * 參考 FacePass（LSPosed 模組）的流程概念：辨識中、失敗搖晃、成功解鎖；本頁不需要 root，也不碰系統。 */
(function () {
  'use strict';
  const LC = window.LinkCore;
  const $main = document.getElementById('main');
  const h = (tag, attrs, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else if (k === 'class') e.className = v;
      else if (v !== false && v != null) e.setAttribute(k, v === true ? '' : v);
    }
    kids.flat().forEach((c) => c != null && e.append(c.nodeType ? c : String(c)));
    return e;
  };
  const show = (...els) => { $main.innerHTML = ''; els.forEach((e) => e && $main.append(e)); };

  // ---------------------------------------------------------------- 手機上的保存（IndexedDB）
  const DB = 'zms-udisk-phone';
  function idb() {
    return new Promise((res, rej) => {
      const r = indexedDB.open(DB, 1);
      r.onupgradeneeded = () => { r.result.createObjectStore('boxes', { keyPath: 'box_id' }); r.result.createObjectStore('meta'); };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
  }
  async function tx(store, mode, fn) {
    const db = await idb();
    return new Promise((res, rej) => {
      const t = db.transaction(store, mode);
      const s = t.objectStore(store);
      const r = fn(s);
      t.oncomplete = () => res(r && r.result);
      t.onerror = () => rej(t.error);
    });
  }
  const getBox = (id) => tx('boxes', 'readonly', (s) => s.get(id));
  const allBoxes = () => tx('boxes', 'readonly', (s) => s.getAll());
  const putBox = (r) => tx('boxes', 'readwrite', (s) => s.put(r));
  const delBox = (id) => tx('boxes', 'readwrite', (s) => s.delete(id));
  const getMeta = (k) => tx('meta', 'readonly', (s) => s.get(k));
  const putMeta = (k, v) => tx('meta', 'readwrite', (s) => s.put(v, k));

  async function phoneId() {
    let id = await getMeta('phone_id');
    if (!id) { id = 'ph-' + LC.b64u(LC.rand(6)); await putMeta('phone_id', id); }
    return id;
  }
  function defaultName() {
    const ua = navigator.userAgent;
    if (/iPad|Macintosh/.test(ua) && 'ontouchend' in document) return '我的 iPad';
    if (/iPhone/.test(ua)) return '我的 iPhone';
    if (/Android/.test(ua)) { const m = ua.match(/Android [\d.]+; ([^;)]+)/); return m ? m[1].replace(/ Build.*/, '').trim() : '我的 Android 手機'; }
    if (/Windows/.test(ua)) return '這台 Windows 電腦（測試）';
    return '我的手機';
  }
  const platformName = () => { const ua = navigator.userAgent; return /iPhone|iPad/.test(ua) || ('ontouchend' in document && /Macintosh/.test(ua)) ? 'iOS' : /Android/.test(ua) ? 'Android' : /Windows/.test(ua) ? 'Windows' : 'Mac'; };
  const faceWord = () => (platformName() === 'iOS' ? 'Face ID' : platformName() === 'Windows' ? 'Windows Hello' : '臉部解鎖／指紋');

  // ---------------------------------------------------------------- Face ID（WebAuthn）
  async function canFace() {
    try { return !!(window.PublicKeyCredential && (await PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable())); } catch (e) { return false; }
  }
  async function aesFrom(raw) { return crypto.subtle.importKey('raw', await crypto.subtle.digest('SHA-256', raw), 'AES-GCM', false, ['encrypt', 'decrypt']); }

  /** 建立通行金鑰（會跳出 Face ID）；回傳 { credId, prfKey|null } */
  async function faceCreate(boxName, salt) {
    const cred = await navigator.credentials.create({ publicKey: {
      rp: { name: '資料助秘行動碟管家', id: location.hostname },
      user: { id: LC.rand(16), name: '保險箱：' + boxName, displayName: '行動碟管家 ' + boxName },
      challenge: LC.rand(32),
      pubKeyCredParams: [{ type: 'public-key', alg: -7 }, { type: 'public-key', alg: -257 }],
      authenticatorSelection: { authenticatorAttachment: 'platform', userVerification: 'required', residentKey: 'preferred' },
      timeout: 90000, attestation: 'none',
      extensions: { prf: { eval: { first: salt } } },
    } });
    const ext = cred.getClientExtensionResults ? cred.getClientExtensionResults() : {};
    let prf = ext.prf && ext.prf.results && ext.prf.results.first;
    const enabled = !!(ext.prf && ext.prf.enabled);
    if (!prf && enabled) prf = await faceGet(new Uint8Array(cred.rawId), salt).then((r) => r.prf).catch(() => null);
    return { credId: new Uint8Array(cred.rawId), prf: prf ? new Uint8Array(prf) : null };
  }
  /** 驗證（會跳出 Face ID）；回傳 { prf|null } */
  async function faceGet(credId, salt) {
    const a = await navigator.credentials.get({ publicKey: {
      challenge: LC.rand(32), rpId: location.hostname, userVerification: 'required', timeout: 90000,
      allowCredentials: [{ type: 'public-key', id: credId }],
      extensions: salt ? { prf: { eval: { first: salt } } } : undefined,
    } });
    const flags = new Uint8Array(a.response.authenticatorData)[32];
    if (!(flags & 0x04)) throw new Error('沒有通過臉部驗證');
    const ext = a.getClientExtensionResults ? a.getClientExtensionResults() : {};
    const prf = ext.prf && ext.prf.results && ext.prf.results.first;
    return { prf: prf ? new Uint8Array(prf) : null };
  }

  function faceUi(text) {
    const face = h('div', { class: 'face' }, '🙂', h('i'));
    const msg = h('div', {}, text);
    const el = h('div', { class: 'faceid' }, face, msg);
    return { el, ok: (t) => { face.className = 'face ok'; face.firstChild.textContent = '🔓'; msg.textContent = t; },
      bad: (t) => { face.className = 'face bad'; msg.textContent = t; } };
  }
  const result = (ok, text, extra) => show(h('div', { class: 'result' }, h('div', { class: 'big' }, ok ? '✅' : '⚠️'), h('p', {}, text)), extra || null,
    h('div', { class: 'btns' }, h('button', { onclick: () => { location.hash = ''; home(); } }, '完成')));

  // ---------------------------------------------------------------- 連線到電腦
  async function connect(link) {
    const key = await LC.key(link.key);
    const peer = await LC.newPeer();
    const conn = peer.connect(link.peer, { reliable: true });
    await new Promise((res, rej) => {
      const t = setTimeout(() => rej(new Error('連不到電腦：請確認電腦上的 QR 碼畫面還開著（10 分鐘內有效）')), 15000);
      conn.on('open', () => { clearTimeout(t); res(); });
      conn.on('error', (e) => { clearTimeout(t); rej(e); });
    });
    let waiter = null;
    conn.on('data', async (d) => {
      if (!waiter) return;
      const w = waiter; waiter = null;
      if (d && d.err) { w.rej(new Error('鑰匙不符，請重新掃描電腦上的 QR 碼')); return; }
      try { w.res(await LC.open(key, d)); } catch (e) { w.rej(new Error('訊息解不開，請重新掃描')); }
    });
    return {
      ask: async (obj) => { const p = new Promise((res, rej) => { waiter = { res, rej }; setTimeout(() => { if (waiter) { waiter = null; rej(new Error('電腦沒有回應')); } }, 20000); }); conn.send(await LC.seal(key, obj)); return p; },
      close: () => { try { peer.destroy(); } catch (e) { /* 略過 */ } },
    };
  }

  // ---------------------------------------------------------------- 配對
  async function doPair(link) {
    show(h('p', { class: 'muted' }, '連線到電腦中…'));
    let c;
    try { c = await connect(link); } catch (e) { return result(false, e.message); }
    const name = (await getMeta('phone_name')) || defaultName();
    let req;
    try { req = await c.ask({ t: 'hello', phone_name: name }); } catch (e) { c.close(); return result(false, e.message); }
    if (!req || req.t !== 'pair') { c.close(); return result(false, (req && req.msg) || '電腦沒有要求配對'); }
    const nameIn = h('input', { value: name });
    show(h('h2', {}, '📱 配對保險箱'),
      h('div', { class: 'card' }, h('div', {}, h('b', {}, req.pc || '電腦'), ' 要把這個保險箱交給這支手機保管：'), h('div', { class: 'box' }, '🔐 ' + req.box_name),
        h('div', { class: 'small muted' }, '核對碼（要和電腦畫面上的一樣）'), h('div', { class: 'fp' }, req.fp)),
      h('div', { class: 'card' }, h('div', { class: 'small muted' }, '這支手機的名稱（電腦上會看到）'), nameIn),
      h('p', { class: 'small muted' }, '按「同意」後會跳出 ' + faceWord() + '。以後每次解鎖這個保險箱，都要先通過 ' + faceWord() + '。'),
      h('div', { class: 'btns' }, h('button', { onclick: () => { c.close(); result(false, '已拒絕配對'); } }, '拒絕'),
        h('button', { class: 'primary', onclick: async () => {
          const ui = faceUi('請看著手機，用 ' + faceWord() + ' 保護鑰匙');
          show(h('div', { class: 'box' }, '🔐 ' + req.box_name), ui.el);
          try {
            const salt = LC.rand(32);
            const secret = LC.unb64(req.secret);
            const f = await faceCreate(req.box_name, salt);
            let rec;
            if (f.prf) {
              const k = await aesFrom(f.prf);
              const iv = LC.rand(12);
              rec = { mode: 'prf', iv: LC.b64(iv), ct: LC.b64(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, k, secret)) };
            } else {
              const k = await crypto.subtle.generateKey({ name: 'AES-GCM', length: 256 }, false, ['encrypt', 'decrypt']);
              const iv = LC.rand(12);
              rec = { mode: 'local', key: k, iv: LC.b64(iv), ct: LC.b64(await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, k, secret)) };
            }
            const pid = await phoneId();
            await putMeta('phone_name', nameIn.value || name);
            await putBox(Object.assign(rec, { box_id: req.box_id, box_name: req.box_name, cred: LC.b64(f.credId), salt: LC.b64(salt), pc: req.pc, created: new Date().toLocaleString('zh-TW') }));
            ui.ok(faceWord() + ' 已設定');
            const verify = faceWord() + (f.prf ? '（PRF 加密）' : '（手機本機加密）');
            const r = await c.ask({ t: 'paired', phone_id: pid, phone_name: nameIn.value || name, platform: platformName(), verify });
            c.close();
            result(r && r.ok, (r && r.msg) || '配對失敗');
          } catch (e) { c.close(); ui.bad('沒有完成'); setTimeout(() => result(false, faceErr(e)), 900); }
        } }, '同意並用 ' + faceWord() + ' 保護')));
  }

  // ---------------------------------------------------------------- 解鎖
  async function doUnlock(link) {
    show(h('p', { class: 'muted' }, '連線到電腦中…'));
    let c;
    try { c = await connect(link); } catch (e) { return result(false, e.message); }
    const name = (await getMeta('phone_name')) || defaultName();
    let req;
    try { req = await c.ask({ t: 'hello', phone_name: name }); } catch (e) { c.close(); return result(false, e.message); }
    if (!req || req.t !== 'unlock_req') { c.close(); return result(false, (req && req.msg) || '電腦沒有要求解鎖'); }
    const rec = await getBox(req.box_id);
    if (!rec) { c.close(); return result(false, '這支手機沒有配對保險箱「' + req.box_name + '」。\n請先在電腦用密碼解鎖，再按「配對手機」。'); }
    show(h('h2', {}, '🔓 解鎖要求'),
      h('div', { class: 'card' }, h('div', {}, h('b', {}, req.pc || '電腦'), ' 要求打開：'), h('div', { class: 'box' }, '🔐 ' + req.box_name),
        h('div', { class: 'small muted' }, '時間 ' + new Date().toLocaleTimeString('zh-TW'))),
      h('div', { class: 'warn' }, '如果不是你本人正在電腦前操作，請按「拒絕」。'),
      h('div', { class: 'btns' }, h('button', { onclick: () => { c.close(); result(false, '已拒絕'); } }, '拒絕'),
        h('button', { class: 'primary', onclick: async () => {
          const ui = faceUi('請看著手機…');
          show(h('div', { class: 'box' }, '🔐 ' + req.box_name), ui.el);
          try {
            const f = await faceGet(LC.unb64(rec.cred), rec.mode === 'prf' ? LC.unb64(rec.salt) : null);
            let k;
            if (rec.mode === 'prf') { if (!f.prf) throw new Error('這支手機沒有回傳加密資料，請重新配對'); k = await aesFrom(f.prf); } else k = rec.key;
            const secret = new Uint8Array(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: LC.unb64(rec.iv) }, k, LC.unb64(rec.ct)));
            ui.ok(faceWord() + ' 通過，傳送鑰匙中…');
            const r = await c.ask({ t: 'unlock', phone_id: await phoneId(), phone_name: name, secret: LC.b64(secret) });
            secret.fill(0);
            c.close();
            await putBox(Object.assign(rec, { last: new Date().toLocaleString('zh-TW') }));
            result(r && r.ok, (r && r.msg) || '解鎖失敗');
          } catch (e) { c.close(); ui.bad('無法辨識'); setTimeout(() => result(false, faceErr(e)), 900); }
        } }, '用 ' + faceWord() + ' 解鎖')));
  }

  function faceErr(e) {
    const n = (e && e.name) || '';
    if (n === 'NotAllowedError') return '已取消，或 ' + faceWord() + ' 沒有通過。';
    if (n === 'SecurityError') return '這個網址不能使用 ' + faceWord() + '（需要 https 的線上版手機頁）。';
    if (n === 'InvalidStateError') return '這支手機已經有這把鑰匙了。';
    return (e && e.message) || String(e);
  }

  // ---------------------------------------------------------------- 首頁：說明＋已配對的保險箱
  async function home() {
    const ok = await canFace();
    const list = await allBoxes().catch(() => []);
    show(h('h2', {}, '用手機的臉，打開自己的行動碟'),
      ok ? null : h('div', { class: 'warn' }, '這個瀏覽器沒有偵測到 ' + faceWord() + '。iPhone／iPad 請用 Safari，Android 請用 Chrome，並先在手機設定裡開啟臉部解鎖或指紋。'),
      h('div', { class: 'card' }, h('b', {}, '怎麼用'), h('ol', {},
        h('li', {}, '在電腦的「行動碟管家 → 保險箱」先用密碼解鎖保險箱，按「📱 配對手機」。'),
        h('li', {}, '用手機相機掃描電腦上的 QR 碼，依畫面用 ' + faceWord() + ' 完成配對。'),
        h('li', {}, '以後要開保險箱：電腦按「解鎖 → 手機人臉解鎖」，手機掃 QR 碼、看一下手機就打開了。'))),
      h('div', { class: 'card' }, h('b', {}, '這支手機保管的保險箱'),
        list.length ? list.map((r) => h('div', { class: 'item' }, '🔐', h('div', { class: 'grow' }, r.box_name, h('div', { class: 'small muted' }, '配對 ' + r.created + (r.last ? '　最近解鎖 ' + r.last : ''))),
          h('button', { class: 'danger', onclick: async () => { if (confirm('從這支手機刪除「' + r.box_name + '」的鑰匙？\n（電腦上也請到保險箱設定撤銷這支手機）')) { await delBox(r.box_id); home(); } } }, '刪除')))
          : h('p', { class: 'muted small' }, '還沒有')),
      h('p', { class: 'small muted' }, '小提醒：可以把這一頁「加入主畫面」，以後直接打開；但掃電腦上的 QR 碼一樣會自動開到這裡。'));
  }

  function route() {
    const link = LC.parseHash(location.hash);
    if (!link) return home();
    if (link.mode === 'pair') return doPair(link);
    if (link.mode === 'unlock') return doUnlock(link);
    return home();
  }
  window.addEventListener('hashchange', route);
  route();
})();
