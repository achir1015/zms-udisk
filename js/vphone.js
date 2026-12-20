/* 虛擬手機（練習用）：模擬一支有 Face ID 的手機，和真手機走一樣的配對／解鎖訊息。
 * 人臉辨識畫面參考 FacePass 的提示方式：掃描中鎖頭關著、辨識失敗鎖頭搖晃、辨識成功鎖頭打開。
 * 虛擬手機的鑰匙存在這台電腦的瀏覽器（localStorage），只是練習用；真的請用自己的手機。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const V = {};
  const KEY = 'ud.vphone.records';
  V.records = () => { try { return JSON.parse(localStorage.getItem(KEY) || '[]'); } catch (e) { return []; } };
  const save = (list) => localStorage.setItem(KEY, JSON.stringify(list));
  V.add = (r) => { const list = V.records().filter((x) => !(x.box_id === r.box_id && x.phone_id === r.phone_id)); list.push(r); save(list); };
  V.remove = (boxId) => save(V.records().filter((x) => x.box_id !== boxId));
  V.has = (boxId) => V.records().some((x) => x.box_id === boxId);

  let el = null;
  V.close = () => { if (el) { el.remove(); el = null; } };

  function frame(title) {
    V.close();
    const screen = h('div', { class: 'vp-screen' });
    el = h('div', { class: 'vphone' },
      h('div', { class: 'vp-top' }, h('span', {}, new Date().toTimeString().slice(0, 5)), h('span', { class: 'vp-island' }), h('span', {}, '📶 🔋')),
      h('div', { class: 'vp-app' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('b', {}, '行動碟管家'), h('small', {}, title)),
      screen,
      h('button', { class: 'vp-x', title: '收起虛擬手機', onclick: V.close }, '✕'),
      h('div', { class: 'vp-bar' }));
    document.body.append(el);
    return screen;
  }

  /** 人臉辨識動畫：回傳 Promise<boolean> */
  function faceId(screen, why) {
    return new Promise((res) => {
      screen.innerHTML = '';
      const lock = h('div', { class: 'vp-lock' }, '🔒');
      const face = h('div', { class: 'vp-face scanning' }, h('span', {}, '🙂'), h('i', { class: 'vp-scan' }));
      const msg = h('div', { class: 'vp-msg' }, '請看著手機…');
      screen.append(h('div', { class: 'vp-faceid' }, lock, face, msg, h('small', {}, why)),
        h('div', { class: 'vp-btns' },
          h('button', { onclick: () => fail() }, '模擬辨識失敗'),
          h('button', { onclick: () => { clearTimeout(t); res(false); } }, '取消')));
      const t = setTimeout(() => { face.classList.remove('scanning'); face.classList.add('ok'); lock.textContent = '🔓'; lock.classList.add('open'); msg.textContent = 'Face ID 通過'; setTimeout(() => res(true), 700); }, 1800);
      function fail() {
        clearTimeout(t);
        lock.classList.add('shake'); msg.textContent = '無法辨識，請再試一次';
        face.classList.remove('scanning');
        setTimeout(() => { lock.classList.remove('shake'); face.classList.add('scanning'); msg.textContent = '請看著手機…'; setTimeout(() => { face.classList.remove('scanning'); face.classList.add('ok'); lock.textContent = '🔓'; msg.textContent = 'Face ID 通過'; setTimeout(() => res(true), 700); }, 1500); }, 1200);
      }
    });
  }

  function result(screen, ok, text) {
    screen.innerHTML = '';
    screen.append(h('div', { class: 'vp-result ' + (ok ? 'ok' : 'bad') }, h('div', { class: 'big' }, ok ? '✅' : '⚠️'), h('p', {}, text)),
      h('div', { class: 'vp-btns' }, h('button', { onclick: V.close }, '完成')));
  }

  /** mode：pair／unlock；send(msg) → Promise<reply> */
  V.open = async function (mode, box, send) {
    const screen = frame(mode === 'pair' ? '配對新的電腦' : '解鎖保險箱');
    screen.append(h('div', { class: 'vp-msg' }, '已掃描 QR 碼，連線到電腦中…'));
    await new Promise((r) => setTimeout(r, 500));
    const first = await send({ t: 'hello', phone_name: '虛擬 iPhone（練習用）' });
    if (!first) { result(screen, false, '電腦沒有回應'); return; }
    if (mode === 'pair') {
      if (first.t !== 'pair') { result(screen, false, first.msg || '配對失敗'); return; }
      screen.innerHTML = '';
      screen.append(h('div', { class: 'vp-ask' }, h('p', {}, h('b', {}, first.pc), ' 要求配對保險箱'), h('div', { class: 'vp-box' }, '🔐 ' + first.box_name),
        h('small', {}, '核對碼 ' + first.fp + '（和電腦畫面上的一樣才按同意）'), h('p', { class: 'small' }, '同意後，這支手機會保管解鎖鑰匙，每次使用都要 Face ID。')),
      h('div', { class: 'vp-btns' }, h('button', { onclick: V.close }, '拒絕'), h('button', { class: 'primary', onclick: async () => {
        if (!(await faceId(screen, '用 Face ID 保護「' + first.box_name + '」的鑰匙'))) { V.close(); return; }
        let pid = localStorage.getItem('ud.vphone.id');
        if (!pid) { pid = 'vphone-' + Math.random().toString(36).slice(2, 8); localStorage.setItem('ud.vphone.id', pid); }
        V.add({ box_id: first.box_id, box_name: first.box_name, phone_id: pid, phone_name: '虛擬 iPhone（練習用）', secret: first.secret });
        const r = await send({ t: 'paired', phone_id: pid, phone_name: '虛擬 iPhone（練習用）', platform: '虛擬手機', verify: '模擬 Face ID' });
        result(screen, r && r.ok, (r && r.msg) || '配對失敗');
      } }, '同意並用 Face ID 保護')));
      return;
    }
    if (first.t !== 'unlock_req') { result(screen, false, first.msg || '解鎖失敗'); return; }
    const rec = V.records().find((x) => x.box_id === first.box_id);
    if (!rec) { result(screen, false, '這支虛擬手機沒有配對保險箱「' + first.box_name + '」。\n請先用密碼解鎖，再到保險箱頁面「配對手機」。'); return; }
    screen.innerHTML = '';
    screen.append(h('div', { class: 'vp-ask' }, h('p', {}, h('b', {}, first.pc), ' 要求解鎖'), h('div', { class: 'vp-box' }, '🔐 ' + first.box_name), h('small', {}, '不是你本人在操作的話，請按拒絕。')),
      h('div', { class: 'vp-btns' }, h('button', { onclick: V.close }, '拒絕'), h('button', { class: 'primary', onclick: async () => {
        if (!(await faceId(screen, '解鎖「' + first.box_name + '」'))) { V.close(); return; }
        screen.innerHTML = '';
        screen.append(h('div', { class: 'vp-msg' }, '傳送鑰匙中…'));
        const r = await send({ t: 'unlock', phone_id: rec.phone_id, phone_name: rec.phone_name, secret: rec.secret });
        result(screen, r && r.ok, (r && r.msg) || '解鎖失敗');
        if (r && r.ok) setTimeout(V.close, 1600);
      } }, '用 Face ID 解鎖')));
  };

  global.VPhone = V;
})(window);
