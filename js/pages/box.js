/* 加密保險箱與手機人臉解鎖：保險箱清單、建立、解鎖（密碼／手機 Face ID／復原碼）、解鎖中（開啟、寫回、鎖上）、配對手機、設定、紀錄。 */
(function (global) {
  'use strict';
  const { h } = UI;
  const P = Platform;

  const page = {
    async render(main) {
      this.main = main;
      const r = await P.api('box_list', {});
      this.algs = r.algs;
      const top = h('div', { class: 'card' }, h('div', { class: 'row-flex' }, h('h2', { class: 'grow', style: { margin: 0 } }, '🔐 保險箱與人臉解鎖'),
        P.can('BOX', 2) ? h('button', { class: 'primary', id: 'boxNew', onclick: () => this.create() }, '➕ 建立保險箱') : null,
        h('button', { onclick: () => this.log() }, '📋 解鎖紀錄')),
      h('p', { class: 'hint' }, '保險箱是行動碟上的一個加密資料夾（AES-256、國密 SM4 等）。行動碟掉了，別人也看不到裡面的檔案。解鎖後會對應成一個磁碟機代號（例如 Z:），像一般的行動碟一樣使用；鎖上時自動寫回並清除這台電腦上的暫存。',
        h('br'), '📱 配對手機後，可以用手機內建的 Face ID／臉部解鎖來開保險箱，不用記密碼。'));
      main.append(top);
      if (r.open.length) {
        main.append(h('div', { class: 'card' }, h('h2', {}, '🔓 解鎖中'), r.open.map((b) => this.openCard(b, r.boxes.find((x) => x.id === b.id)))));
      }
      const list = h('div', { class: 'card' }, h('h2', {}, '💾 行動碟上的保險箱'));
      if (!r.boxes.length) list.append(h('div', { class: 'empty' }, '插著的行動碟上沒有保險箱。按「建立保險箱」，或到「系統 → 虛擬範例」建立練習用的保險箱（密碼 demo1234）。'));
      r.boxes.forEach((b) => list.append(h('div', { class: 'boxrow' }, h('div', { class: 'bic' }, b.unlocked ? '🔓' : '🔐'),
        h('div', { class: 'grow' }, h('b', {}, b.name), h('div', { class: 'small muted' }, (b.drive || '') + '　' + b.alg_name + '　' + b.count + ' 個檔案、' + F.size(b.size) + '　建立 ' + b.created),
          h('div', { class: 'small' }, '解鎖方式：', b.require_phone ? '只能手機人臉' : '密碼', b.phones.length ? '、📱 ' + b.phones.map((p) => p.name).join('、') : '', '、復原碼')),
        b.unlocked ? h('span', { class: 'pill ok' }, '解鎖中') : h('button', { class: 'primary', onclick: () => Disk.unlockDialog(b, () => App.go('box')) }, '🔓 解鎖'))));
      main.append(list);
      if (r.known.filter((k) => !k.here).length) {
        main.append(h('div', { class: 'card' }, h('h3', {}, '曾經用過、但現在沒插著的保險箱'), r.known.filter((k) => !k.here).map((k) => h('div', { class: 'srcitem small' }, '🔐 ' + k.name + '　最近解鎖 ' + (k.last_open || '—') + '　共 ' + k.open_count + ' 次'))));
      }
    },

    openCard(b, info) {
      const pend = b.pending ? h('span', { class: 'pill warn' }, b.pending + ' 項變更還沒寫回') : h('span', { class: 'pill ok' }, '已寫回');
      return h('div', { class: 'boxrow open' }, h('div', { class: 'bic' }, '🔓'),
        h('div', { class: 'grow' }, h('b', {}, b.name), b.letter ? h('span', { class: 'pill' }, '💽 ' + b.letter + ':') : null, ' ', pend, b.missing ? h('span', { class: 'pill bad' }, '行動碟被拔掉了：變更暫存在這台電腦，插回會自動寫回') : null,
          h('div', { class: 'small muted' }, '解鎖方式：' + ({ password: '密碼', phone: '📱 手機人臉', recovery: '復原碼' }[b.how] || b.how) + '　解鎖時間 ' + b.opened_at + '　最近寫回 ' + (b.last_sync || '—') + '　（每 30 秒自動寫回）')),
        h('div', { class: 'row-flex' },
          h('button', { class: 'primary', onclick: () => P.api('box_browse', { id: b.id }) }, P.mac ? '📂 在 Finder 開啟' : '📂 開啟'),
          h('button', { onclick: () => App.go('explorer', { path: b.letter ? b.letter + ':\\' : b.work }) }, '💾 用行動碟總管'),
          h('button', { onclick: async () => { try { const r = await P.api('box_sync', { id: b.id }); UI.toast('已寫回：新增 ' + r.added + '、修改 ' + r.modified + '、刪除 ' + r.removed, 'ok'); App.go('box'); } catch (e) { UI.toast(e.message, 'err'); } } }, '💾 立即寫回'),
          P.can('BOX', 2) && info ? h('button', { id: 'boxPair', onclick: () => this.pair(b) }, '📱 配對手機') : null,
          P.can('BOX', 2) && info ? h('button', { onclick: () => this.settings(b, info) }, '⚙️ 設定') : null,
          h('button', { class: 'danger', onclick: () => this.lock(b) }, '🔒 鎖上')));
    },

    async lock(b, force) {
      try { const r = await P.api('box_lock', { id: b.id, force }); UI.toast('🔒 已鎖上「' + b.name + '」' + (r.result ? '（寫回 ' + ((r.result.added || 0) + (r.result.modified || 0)) + ' 個檔案）' : ''), 'ok'); App.go('box'); } catch (e) {
        if (await UI.confirm(e.message + '\n\n要直接鎖上嗎？（還沒寫回的變更會遺失）', '直接鎖上', '無法寫回')) this.lock(b, true);
      }
    },

    pair(b) {
      const el = h('div', { class: 'qrbox' }, h('div', { class: 'muted' }, '準備中…'));
      const close = UI.dialog({ title: '📱 配對手機：' + b.name, width: '560px', body: h('div', {},
        h('ol', { class: 'small' }, h('li', {}, '用手機相機掃描下面的 QR 碼，會打開「行動碟管家」手機頁（iPhone、iPad、Android 都可以，不用安裝 App）。'),
          h('li', {}, '確認手機上顯示的核對碼和這裡一樣，按「同意」。'), h('li', {}, '手機會要求 Face ID／臉部解鎖（或指紋），通過後就配對完成。')),
        el, h('p', { class: 'hint small' }, '手機只保管一把「手機專用鑰匙」，而且每次都要通過臉部辨識才會交出來；在這裡可以隨時撤銷。手機遺失時，請用密碼或復原碼解鎖後撤銷那支手機。')),
      buttons: [{ text: '關閉' }], onClose: () => Link.stop() });
      Link.pairSession(b, el, (r) => { close(); UI.toast('📱 配對完成：' + r.info.phones.map((p) => p.name).join('、'), 'ok'); App.go('box'); }).catch((e) => { el.textContent = e.message; });
    },

    settings(b, info) {
      const pw = h('input', { type: 'password', placeholder: '新密碼（至少 6 個字）' });
      const req = h('input', { type: 'checkbox', checked: info.require_phone });
      const phones = h('div');
      const paintPhones = (inf) => {
        phones.innerHTML = '';
        if (!inf.phones.length) phones.append(h('div', { class: 'muted small' }, '還沒有配對手機'));
        inf.phones.forEach((p) => phones.append(h('div', { class: 'srcitem' }, '📱', h('span', { class: 'grow' }, p.name, h('small', { class: 'muted' }, '　' + p.created + (p.verify ? '　' + p.verify : ''))),
          h('button', { class: 'small danger', onclick: async () => { if (!(await UI.confirm('撤銷「' + p.name + '」？撤銷後這支手機就不能再解鎖這個保險箱。', '撤銷'))) return; const r = await P.api('box_phone_remove', { id: b.id, phone_id: p.id }); if (global.VPhone && p.id.startsWith('vphone')) VPhone.remove(b.id); paintPhones(r.info); UI.toast('已撤銷', 'ok'); } }, '撤銷'))));
      };
      paintPhones(info);
      UI.dialog({ title: '⚙️ 保險箱設定：' + b.name, width: '560px', body: h('div', { class: 'form' },
        h('h3', {}, '📱 配對的手機'), phones,
        h('h3', {}, '🔑 密碼'), h('div', { class: 'row-flex' }, pw, h('button', { onclick: async () => { try { await P.api('box_set', { id: b.id, password: pw.value }); UI.toast('密碼已更新', 'ok'); pw.value = ''; } catch (e) { UI.toast(e.message, 'err'); } } }, '更改密碼')),
        h('label', { class: 'sw' }, req, h('span', {}, h('b', {}, '只能用手機人臉解鎖'), h('small', { class: 'muted' }, '密碼停用（只剩手機與復原碼）。需要先配對至少一支手機。'))),
        h('button', { onclick: async () => { try { await P.api('box_set', { id: b.id, require_phone: req.checked }); UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); req.checked = !req.checked; } } }, '儲存解鎖方式'),
        h('h3', {}, '🧾 復原碼'), h('p', { class: 'hint small' }, '產生新的復原碼後，舊的會立刻作廢。'),
        h('button', { onclick: async () => { if (!(await UI.confirm('產生新的復原碼？舊的復原碼會作廢。', '產生'))) return; const r = await P.api('box_recovery', { id: b.id }); showRecovery(r.recovery, b.name); } }, '產生新的復原碼')) });
    },

    create() {
      const name = h('input', { placeholder: '保險箱名稱，例如 人事資料', value: '我的保險箱' });
      const pw = h('input', { type: 'password', placeholder: '解鎖密碼（至少 6 個字）' });
      const pw2 = h('input', { type: 'password', placeholder: '再輸入一次' });
      const alg = h('select', {}, Object.entries(this.algs).map(([k, t]) => h('option', { value: k }, t)));
      let drive = null;
      const dsel = h('div', { class: 'dlist row' });
      Disk.list(true).then((ds) => { ds.filter((d) => !d.empty).forEach((d, i) => { const c = Disk.card(d, { on: i === 0, onclick: () => { drive = d; dsel.querySelectorAll('.dcard').forEach((x) => x.classList.toggle('on', x.dataset.drive === d.id)); } }); dsel.append(c); if (i === 0) drive = d; }); if (!ds.filter((d) => !d.empty).length) dsel.append(h('div', { class: 'muted' }, '沒有偵測到行動碟')); });
      UI.dialog({ title: '➕ 建立保險箱', width: '600px', body: h('div', { class: 'form' }, h('div', { class: 'small muted' }, '放在哪支行動碟'), dsel, name, pw, pw2,
        h('div', { class: 'row-flex small' }, '加密方式 ', alg), h('p', { class: 'hint small' }, '建立後會顯示一組 24 碼的復原碼，請抄下來或印出來另外保管：忘記密碼、手機遺失時要用。建好之後可以再配對手機，用 Face ID／臉部解鎖。')),
      buttons: [{ text: '取消' }, { text: '建立', cls: 'primary', onclick: async () => {
        if (!drive) { UI.toast('請選擇行動碟', 'err'); return false; }
        if (pw.value !== pw2.value) { UI.toast('兩次密碼不一樣', 'err'); return false; }
        try {
          const r = await P.api('box_create', { parent: drive.root, name: name.value, password: pw.value, alg: alg.value });
          showRecovery(r.recovery, r.info.name);
          App.go('box');
        } catch (e) { UI.toast(e.message, 'err'); return false; }
      } }] });
    },

    async log() {
      const rows = await P.get('box_log');
      const HOW = { password: '🔑 密碼解鎖', phone: '📱 手機人臉', recovery: '🧾 復原碼', lock: '🔒 鎖上', pair: '📱 配對手機', revoke: '⛔ 撤銷手機', create: '➕ 建立' };
      UI.dialog({ title: '📋 保險箱解鎖紀錄', width: '820px', body: rows.length ? h('div', { class: 'tbl-wrap', style: { maxHeight: '60vh' } }, h('table', { class: 'grid' }, h('tr', {}, ['時間', '保險箱', '動作', '手機', '結果', '內容', '使用者'].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', { class: r.ok ? '' : 'bad' }, h('td', { class: 'small' }, r.at), h('td', {}, r.box_name), h('td', {}, HOW[r.how] || r.how), h('td', { class: 'small' }, r.phone), h('td', {}, r.ok ? '成功' : '失敗'), h('td', { class: 'small' }, r.detail), h('td', { class: 'small' }, r.uid)))))
        : h('div', { class: 'empty' }, '沒有紀錄') });
    },
  };

  function showRecovery(code, name) {
    UI.dialog({ title: '🧾 請抄下復原碼', modal: true, width: '520px', body: h('div', {},
      h('p', {}, '保險箱「' + name + '」的復原碼（只會顯示這一次）：'), h('div', { class: 'reccode' }, code),
      h('p', { class: 'hint' }, '忘記密碼、手機遺失時，可以用復原碼解鎖。請寫在紙上或存在安全的地方，不要和行動碟放在一起。')),
    buttons: [{ text: '📋 複製', onclick: () => { navigator.clipboard && navigator.clipboard.writeText(code); UI.toast('已複製', 'ok'); return false; } }, { text: '我已經抄下來了', cls: 'primary' }] });
  }

  App.register('box', page);
})(window);
