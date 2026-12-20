/* 電腦 ↔ 手機連線的共用部分（電腦版畫面與手機頁 phone/ 都載入）：
 * 走 PeerJS（WebRTC 點對點，雲端只負責牽線），訊息再用 QR 碼裡的一次性金鑰做 AES-GCM 加密，
 * 牽線伺服器、網路上的人都看不到內容；QR 碼只顯示在電腦螢幕上，10 分鐘後作廢。 */
(function (global) {
  'use strict';
  const LC = {};
  LC.PHONE_URL = 'https://achir1015.github.io/zms-udisk/phone/';
  LC.b64u = (buf) => btoa(String.fromCharCode(...new Uint8Array(buf))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  LC.unb64u = (s) => { s = String(s).replace(/-/g, '+').replace(/_/g, '/'); while (s.length % 4) s += '='; return Uint8Array.from(atob(s), (c) => c.charCodeAt(0)); };
  LC.b64 = (buf) => { const u8 = new Uint8Array(buf); let s = ''; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); };
  LC.unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
  LC.rand = (n) => crypto.getRandomValues(new Uint8Array(n));
  LC.key = (raw) => crypto.subtle.importKey('raw', raw, 'AES-GCM', false, ['encrypt', 'decrypt']);
  LC.seal = async (key, obj) => {
    const iv = LC.rand(12);
    const ct = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, key, new TextEncoder().encode(JSON.stringify(obj)));
    return { iv: LC.b64u(iv), ct: LC.b64u(ct) };
  };
  LC.open = async (key, msg) => {
    const pt = await crypto.subtle.decrypt({ name: 'AES-GCM', iv: LC.unb64u(msg.iv) }, key, LC.unb64u(msg.ct));
    return JSON.parse(new TextDecoder().decode(pt));
  };
  /** QR 碼內容：手機頁網址#模式.電腦代號.金鑰[.保險箱代號] */
  LC.makeUrl = (base, mode, peerId, rawKey, boxId) => base + '#' + [mode, peerId, LC.b64u(rawKey), boxId || ''].join('.');
  LC.parseHash = (hash) => {
    const [mode, peer, k, box] = String(hash || '').replace(/^#/, '').split('.');
    if (!mode || !peer || !k) return null;
    return { mode, peer, key: LC.unb64u(k), box };
  };
  LC.newPeer = (id) => new Promise((res, rej) => {
    if (!global.Peer) { rej(new Error('連線元件沒有載入')); return; }
    const p = id ? new global.Peer(id, { debug: 0 }) : new global.Peer({ debug: 0 });
    const t = setTimeout(() => { rej(new Error('連不上牽線伺服器（請確認有網路）')); try { p.destroy(); } catch (e) { /* 略過 */ } }, 15000);
    p.on('open', () => { clearTimeout(t); res(p); });
    p.on('error', (e) => { clearTimeout(t); rej(new Error('連線失敗：' + (e.type || e.message))); });
  });
  global.LinkCore = LC;
})(window);
