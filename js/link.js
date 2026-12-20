/* 電腦版：和手機配對、用手機人臉解鎖保險箱。
 * 真手機：QR 碼 → 手機相機掃描 → 打開手機頁（線上版 phone/）→ PeerJS 連回這台電腦 → 手機 Face ID／臉部解鎖 → 傳回鑰匙。
 * 虛擬手機（練習用）：同一套訊息格式，直接在這個畫面裡模擬手機與人臉辨識，不需要網路。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI;
  const P = global.Platform;
  const LC = global.LinkCore;
  const L = {};
  let cur = null;

  L.phoneBase = () => localStorage.getItem('ud.phoneBase') || LC.PHONE_URL;
  L.localPhoneUrl = () => location.origin + '/phone/';
  L.stop = function () { if (cur) { cur.stopped = true; try { cur.peer && cur.peer.destroy(); } catch (e) { /* 略過 */ } cur = null; } };

  async function qr(el, url) {
    try { const r = await P.api('qr', { text: url }); el.innerHTML = r.svg; } catch (e) { el.textContent = url; }
  }

  async function session(mode, el, box, onMsg, extra) {
    L.stop();
    const me = (cur = { stopped: false });
    const raw = LC.rand(32);
    const key = await LC.key(raw);
    me.key = key;
    const peerId = 'zmsud-' + LC.b64u(LC.rand(9)).replace(/[-_]/g, 'x').toLowerCase();
    const url = LC.makeUrl(L.phoneBase(), mode, peerId, raw, box.id || box.box_id);
    const urlLocal = LC.makeUrl(L.localPhoneUrl(), mode, peerId, raw, box.id || box.box_id);
    el.innerHTML = '';
    const qrEl = h('div', { class: 'qr' }, '…');
    const st = h('div', { class: 'small muted' }, '連線中…');
    const vbtn = h('button', { onclick: () => global.VPhone.open(mode, box, (msg) => handle(msg)) }, '🧪 用虛擬手機練習');
    el.append(qrEl, h('div', {}, h('p', { class: 'hint' }, mode === 'pair' ? '請用手機相機掃描這個 QR 碼，打開「行動碟管家」手機頁後，依畫面用 Face ID／臉部解鎖完成配對。' : '請用配對過的手機相機掃描這個 QR 碼，手機會要求 Face ID／臉部解鎖。'),
      extra ? h('div', { class: 'fpcode' }, '核對碼 ', h('b', {}, extra)) : null,
      st, h('div', { class: 'acts' }, vbtn, h('button', { class: 'small', title: '用這台電腦的瀏覽器打開手機頁（Windows Hello 測試）', onclick: () => P.openUrl(urlLocal) }, '💻 在這台電腦測試手機頁'))));
    qr(qrEl, url);
    async function handle(msg) {
      try {
        const reply = await onMsg(msg);
        return reply;
      } catch (e) { return { t: 'result', ok: false, msg: e.message }; }
    }
    me.handle = handle;
    try {
      const peer = await LC.newPeer(peerId);
      if (me.stopped) { peer.destroy(); return; }
      me.peer = peer;
      st.textContent = '等待手機掃描…（10 分鐘內有效）';
      setTimeout(() => { if (cur === me) { L.stop(); st.textContent = 'QR 碼已過期，請重新開始'; } }, 600000);
      peer.on('connection', (conn) => {
        conn.on('data', async (data) => {
          let msg;
          try { msg = await LC.open(key, data); } catch (e) { conn.send({ err: 'bad key' }); return; }
          st.textContent = '📱 手機已連線：' + (msg.phone_name || '');
          const reply = await handle(Object.assign({ via: 'phone' }, msg));
          if (reply) conn.send(await LC.seal(key, reply));
        });
      });
    } catch (e) { st.textContent = e.message + '（仍可以用虛擬手機練習）'; }
  }

  /** 解鎖：手機傳來 { t:'unlock', phone_id, secret } */
  L.unlockSession = function (box, el, onOk, onErr) {
    return session('unlock', el, box, async (m) => {
      if (m.t === 'hello') return { t: 'unlock_req', box_id: box.id, box_name: box.name, pc: '這台電腦' };
      if (m.t !== 'unlock') return null;
      try {
        const r = await P.api('box_unlock_phone', { path: box.path, phone_id: m.phone_id, secret: m.secret, phone_name: m.phone_name });
        setTimeout(() => { L.stop(); onOk(r); }, 600);
        return { t: 'result', ok: true, msg: '已解鎖「' + box.name + '」' + (r.box.letter ? '（' + r.box.letter + ':）' : '') };
      } catch (e) { onErr(e.message); return { t: 'result', ok: false, msg: e.message }; }
    });
  };

  /** 配對：電腦產生手機鑰匙 → 傳給手機 → 手機用人臉保護起來後回報 { t:'paired', phone_id, phone_name } */
  L.pairSession = async function (openBox, el, onDone) {
    const pb = await P.api('box_pair_begin', { id: openBox.id });
    return session('pair', el, { id: pb.box_id, name: pb.box_name }, async (m) => {
      if (m.t === 'hello') return { t: 'pair', box_id: pb.box_id, box_name: pb.box_name, secret: pb.secret, fp: pb.fingerprint, pc: '這台電腦' };
      if (m.t !== 'paired') return null;
      const r = await P.api('box_pair_finish', { token: pb.token, phone_id: m.phone_id, phone_name: m.phone_name, platform: m.platform, verify: m.verify });
      setTimeout(() => { L.stop(); onDone(r); }, 600);
      return { t: 'result', ok: true, msg: '配對完成！以後可以用這支手機的臉部辨識解鎖「' + pb.box_name + '」' };
    }, pb.fingerprint);
  };

  global.Link = L;
})(window);
