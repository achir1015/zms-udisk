/* 行動碟共用元件：行動碟清單、行動碟卡片、插入行動碟時的提醒（防駭檢查結果、沒看過的行動碟、保險箱解鎖）。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const UI = global.UI;
  const P = global.Platform;
  const Disk = { drives: [], open: [], last: 0 };

  Disk.refresh = async function () {
    const r = await P.api('drives');
    Disk.drives = r.drives || [];
    Disk.open = r.open || [];
    Disk.usbReadonly = r.usb_readonly;
    Disk.last = Date.now();
    return Disk.drives;
  };
  Disk.list = async function (fresh) { if (fresh || Date.now() - Disk.last > 3000) await Disk.refresh(); return Disk.drives; };
  Disk.name = (d) => (d.label || (d.virtual ? '虛擬行動碟' : '行動碟')) + (d.virtual ? '（虛擬）' : '（' + d.letter + ':）');
  Disk.icon = (d) => (d.empty ? '💳' : d.virtual ? '🧪' : d.bus === 'SD 卡' ? '💳' : '💾');

  /** 行動碟卡片：容量條、檔案系統、信任狀態、保險箱 */
  Disk.card = function (d, opts = {}) {
    const used = d.total ? Math.round(((d.total - d.free) * 100) / d.total) : 0;
    const trust = d.trusted === 1 ? h('span', { class: 'pill ok' }, '信任') : d.trusted === -1 ? h('span', { class: 'pill bad' }, '不信任') : null;
    const chk = { clean: ['pill ok', '檢查正常'], warn: ['pill warn', '有可疑項目'], danger: ['pill bad', '發現病毒手法'] }[d.last_check];
    const c = h('div', { class: 'dcard' + (opts.on ? ' on' : '') + (d.empty ? ' empty' : ''), 'data-drive': d.id, onclick: opts.onclick ? () => opts.onclick(d) : null },
      h('div', { class: 'dic' }, Disk.icon(d)),
      h('div', { class: 'dbody' },
        h('div', { class: 'row-flex' }, h('b', {}, Disk.name(d)), trust, chk ? h('span', { class: chk[0] }, chk[1]) : null,
          (d.boxes || []).length ? h('span', { class: 'pill' }, '🔐 ' + d.boxes.length + ' 個保險箱') : null,
          d.immunized ? h('span', { class: 'pill ok', title: '已建立 autorun 免疫資料夾' }, '🧬 免疫') : null),
        d.empty ? h('small', { class: 'muted' }, '讀卡機裡沒有卡片') : [
          h('div', { class: 'cap' }, h('i', { style: { width: used + '%', background: used > 90 ? '#dc2626' : used > 75 ? '#f59e0b' : '' } })),
          h('small', { class: 'muted' }, F.size(d.total - d.free) + ' ／ ' + F.size(d.total) + '　可用 ' + F.size(d.free) + '　' + (d.fs || '') + (d.model ? '　' + d.model : ''))]),
      opts.actions ? h('div', { class: 'dacts', onclick: (e) => e.stopPropagation() }, opts.actions(d)) : null);
    return c;
  };

  Disk.pick = async function (title, filter) {
    const ds = (await Disk.list(true)).filter((d) => !d.empty && (!filter || filter(d)));
    if (!ds.length) { UI.toast('沒有偵測到行動碟。可以到「系統 → 虛擬範例」建立練習用的虛擬行動碟', 'err'); return null; }
    if (ds.length === 1) return ds[0];
    return new Promise((res) => {
      let v = null;
      const close = UI.dialog({ title: title || '選擇行動碟', width: '560px', body: h('div', { class: 'dlist' }, ds.map((d) => Disk.card(d, { onclick: () => { v = d; close(); } }))), buttons: [{ text: '取消' }], onClose: () => res(v) });
    });
  };

  // ---------------------------------------------------------------- 插拔事件
  const shown = new Set();
  Disk.onEvent = function (e) {
    if (shown.has(e.id)) return;
    shown.add(e.id);
    Disk.last = 0;
    if (e.kind === 'insert') return onInsert(e);
    if (e.kind === 'remove') { UI.toast('行動碟已拔出：' + Disk.name(e.drive)); return; }
    if (e.kind === 'alert') {
      UI.dialog({ title: '🚨 行動碟異常活動警示', width: '520px', modal: true, body: h('div', {}, h('p', { class: 'msg' }, h('b', {}, Disk.name(e.drive)), '\n' + e.msg),
        h('p', { class: 'hint' }, '如果不是你自己在大量整理檔案，請立刻按「安全退出」並拔掉行動碟，再用防毒中心掃描這台電腦。')),
      buttons: [{ text: '我知道，是我自己在整理' }, { text: '⏏️ 立即安全退出', cls: 'danger', onclick: () => Disk.eject(e.drive) }] });
    }
  };

  function onInsert(e) {
    const d = e.drive;
    const danger = (e.findings || []).filter((f) => f.level === 'danger');
    const warn = (e.findings || []).filter((f) => f.level === 'warn');
    if (!danger.length && !warn.length && !e.unknown && !e.untrusted && !e.box_prompt) {
      UI.toast('偵測到行動碟：' + Disk.name(d) + (e.trusted ? '（信任）' : '，防駭檢查正常'), 'ok');
      if (e.open && global.App.curName === 'home') global.App.go('home');
      return;
    }
    const body = h('div', {},
      h('div', { class: 'row-flex' }, h('span', { style: { fontSize: '40px' } }, Disk.icon(d)), h('div', {}, h('b', {}, Disk.name(d)), h('div', { class: 'small muted' }, F.size(d.total) + '　' + (d.fs || '') + '　' + (d.model || '')))),
      e.untrusted ? h('p', { class: 'warnbox' }, '⚠️ 這支行動碟被設為「不信任」。建議不要開啟裡面的檔案，直接安全退出。') : null,
      e.unknown ? h('p', { class: 'hint' }, '這是第一次在這台電腦插入的行動碟。確認是自己的，可以按「設為信任」，以後插入就不再提醒。') : null,
      danger.length || warn.length ? h('div', {}, h('h3', {}, danger.length ? '🚨 發現 ' + danger.length + ' 個行動碟病毒手法' : '⚠️ 有 ' + warn.length + ' 個可疑項目'),
        h('ul', { class: 'flist' }, danger.concat(warn).slice(0, 8).map((f) => h('li', { class: f.level }, f.msg)))) : null,
      (e.boxes || []).length ? h('p', {}, '🔐 這支行動碟上有加密保險箱：' + e.boxes.map((b) => '「' + b.name + '」').join('、')) : null);
    const btns = [{ text: '稍後' }];
    if (e.unknown && P.can('PROT', 2)) btns.push({ text: '設為信任', onclick: () => P.api('drive_trust', { serial: d.serial, trusted: 1 }).then(() => UI.toast('已設為信任', 'ok')) });
    if (danger.length || warn.length) btns.push({ text: '🛡️ 前往防駭修復', cls: 'primary', onclick: () => global.App.go('protect', { root: d.root, findings: e.findings }) });
    if ((e.boxes || []).length) btns.push({ text: '🔓 解鎖保險箱', cls: danger.length ? '' : 'primary', onclick: () => Disk.unlockDialog(e.boxes[0]) });
    if (e.untrusted) btns.push({ text: '⏏️ 安全退出', cls: 'danger', onclick: () => Disk.eject(d) });
    UI.dialog({ title: '💾 插入了行動碟', width: '560px', body, buttons: btns });
  }

  Disk.eject = async function (d) {
    try { const r = await P.api('drive_eject', { id: d.id }); UI.toast(r.msg, 'ok'); Disk.last = 0; if (global.App.cur && global.App.cur.refresh) global.App.cur.refresh(); } catch (e) { UI.toast(e.message, 'err'); }
  };

  // ---------------------------------------------------------------- 保險箱解鎖（密碼、手機人臉、復原碼）
  Disk.unlockDialog = function (box, done) {
    let close;
    const pw = h('input', { type: 'password', placeholder: '保險箱密碼', class: 'wide' });
    const rc = h('input', { placeholder: '復原碼，例如 ABCD-EFGH-…', class: 'wide' });
    const err = h('div', { class: 'err-msg' });
    const ok = (r) => { close(); UI.toast('🔓 已解鎖「' + box.name + '」' + (r.box.letter ? '，在 ' + r.box.letter + ': 磁碟機' : ''), 'ok'); Disk.last = 0; if (done) done(r); else if (global.App.curName === 'box') global.App.go('box'); };
    const byPw = async () => { err.textContent = ''; try { ok(await P.api('box_unlock', { path: box.path, password: pw.value })); } catch (e) { err.textContent = e.message; } };
    const byRc = async () => { err.textContent = ''; try { ok(await P.api('box_unlock', { path: box.path, recovery: rc.value })); } catch (e) { err.textContent = e.message; } };
    pw.addEventListener('keydown', (e) => { if (e.key === 'Enter') byPw(); });
    const phones = box.phones || [];
    const tabs = h('div', { class: 'subtabs' });
    const pane = h('div');
    const show = (k) => {
      tabs.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.k === k));
      pane.innerHTML = '';
      if (k === 'phone') {
        if (!phones.length) { pane.append(h('p', { class: 'hint' }, '這個保險箱還沒有配對手機。請先用密碼解鎖，再到「保險箱 → 配對手機」。')); return; }
        pane.append(h('p', { class: 'hint' }, '用配對過的手機掃描 QR 碼，手機會用內建的 Face ID／臉部解鎖確認是你本人，再把鑰匙安全地傳回來。'),
          h('div', { class: 'small muted' }, '配對的手機：' + phones.map((p) => p.name).join('、')));
        const qrBox = h('div', { class: 'qrbox' }, h('div', { class: 'muted' }, '產生 QR 碼中…'));
        pane.append(qrBox);
        global.Link.unlockSession(box, qrBox, (r) => ok(r), (m) => { err.textContent = m; });
      } else if (k === 'pw') {
        pane.append(pw, h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: byPw }, '🔓 用密碼解鎖')));
        setTimeout(() => pw.focus(), 50);
      } else {
        pane.append(h('p', { class: 'hint' }, '手機遺失、忘記密碼時，輸入建立保險箱時抄下的 24 碼復原碼。'), rc, h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: byRc }, '用復原碼解鎖')));
      }
    };
    [['phone', '📱 手機人臉解鎖'], box.require_phone ? null : ['pw', '🔑 密碼'], ['rc', '🧾 復原碼']].filter(Boolean)
      .forEach(([k, t]) => tabs.append(h('button', { 'data-k': k, onclick: () => show(k) }, t)));
    close = UI.dialog({ title: '🔐 解鎖保險箱「' + box.name + '」', width: '520px', body: h('div', {}, tabs, pane, err), buttons: [{ text: '取消' }], onClose: () => global.Link.stop() });
    show(phones.length ? 'phone' : box.require_phone ? 'rc' : 'pw');
  };

  Disk.handleShell = async function (action, paths) {
    const p = paths[0] || '';
    const map = { drive_open: 'explorer', drive_protect: 'protect', drive_search: 'search', drive_rename: 'rename', drive_format: 'format', drive_box: 'box' };
    if (map[action]) { await global.App.go(map[action], { root: p, path: p }); return true; }
    if (action === 'drive_eject') { const d = (await Disk.list(true)).find((x) => x.root.toLowerCase() === p.toLowerCase() || x.root.toLowerCase().startsWith(p.toLowerCase())); if (d) await Disk.eject(d); return true; }
    if (action === 'box_open') {
      const r = await P.api('box_list', { extra: [p] });
      const b = r.boxes.find((x) => x.path.toLowerCase().replace(/[\\/]+$/, '') === p.toLowerCase().replace(/[\\/]+$/, ''));
      if (b) Disk.unlockDialog(b); else UI.toast('這個資料夾不是加密保險箱', 'err'); return true;
    }
    if (action === 'rename_here') { await global.App.go('rename', { files: paths.length > 1 ? paths : null, folder: paths.length === 1 ? p : '' }); return true; }
    if (action === 'search_here') { await global.App.go('search', { root: p }); return true; }
    return false;
  };

  global.Disk = Disk;
})(window);
