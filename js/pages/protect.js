/* 防駭保護：防駭檢查與一鍵修復、autorun 免疫、唯讀保護、插入時的自動保護政策、信任的行動碟、事件與檔案活動紀錄。 */
(function (global) {
  'use strict';
  const { h } = UI;
  const P = Platform;
  const st = { root: '', res: null, tab: 'check' };
  const LV = { danger: ['🚨', '危險', 'bad'], warn: ['⚠️', '可疑', 'warn'], info: ['ℹ️', '提醒', ''] };

  const page = {
    async render(main, arg) {
      if (arg && arg.root) { st.root = arg.root; st.res = arg.findings ? { findings: arg.findings } : null; st.tab = 'check'; }
      if (arg && arg.tab) st.tab = arg.tab;
      const tabs = [['check', '🛡️ 防駭檢查'], ['policy', '⚙️ 自動保護'], ['trust', '✅ 信任的行動碟'], ['log', '📋 事件紀錄'], ['activity', '📝 檔案活動']];
      this.bar = h('div', { class: 'subtabs' }, tabs.map(([k, t]) => h('button', { 'data-s': k, onclick: () => this.show(k) }, t)));
      this.box = h('div');
      main.append(this.bar, this.box);
      await this.show(st.tab);
    },
    async show(k) {
      st.tab = k;
      this.bar.querySelectorAll('button').forEach((b) => b.classList.toggle('on', b.dataset.s === k));
      this.box.innerHTML = '';
      try { await this[k](this.box); } catch (e) { this.box.append(h('div', { class: 'card err' }, e.message)); }
    },

    async check(el) {
      const ds = (await Disk.list(true)).filter((d) => !d.empty);
      if (!st.root && ds.length) st.root = ds[0].root;
      const d = ds.find((x) => x.root === st.root);
      const pick = h('div', { class: 'dlist row' }, ds.map((x) => Disk.card(x, { on: x.root === st.root, onclick: () => { st.root = x.root; st.res = null; this.show('check'); } })));
      const res = h('div');
      el.append(h('div', { class: 'card' }, h('h2', {}, '🛡️ 防駭檢查'),
        h('p', { class: 'hint' }, '檢查行動碟常見的病毒手法：autorun.inf 自動執行、捷徑病毒（把資料夾藏起來換成捷徑）、根目錄的腳本程式、偽裝副檔名（照片.jpg.exe）、假的資源回收筒。修復時可疑檔案會放進隔離區，可以還原。'),
        ds.length ? pick : h('div', { class: 'empty' }, '沒有偵測到行動碟'),
        h('div', { class: 'acts' },
          h('button', { class: 'primary', id: 'protGo', disabled: !st.root, onclick: () => run() }, '🔍 開始防駭檢查'),
          h('button', { disabled: !st.root, onclick: async () => { await P.api('job_submit', { kind: 'scan', spec: { paths: [st.root] } }); UI.toast('開始完整病毒掃描', 'ok'); App.go('tasks'); } }, '🦠 完整病毒掃描'),
          P.can('PROT', 2) ? h('button', { disabled: !st.root || (d && d.immunized), title: '建立唯讀的 autorun.inf 資料夾，病毒就沒辦法放 autorun.inf', onclick: async () => { try { await P.api('prot_immunize', { root: st.root }); UI.toast('已建立免疫資料夾', 'ok'); Disk.last = 0; this.show('check'); } catch (e) { UI.toast(e.message, 'err'); } } }, d && d.immunized ? '🧬 已免疫' : '🧬 autorun 免疫') : null,
          P.can('PROT', 2) && d ? h('button', { onclick: () => this.readonly(d) }, '🔒 唯讀保護…') : null)),
      h('div', { class: 'card' }, res));
      const self = this;
      async function run() {
        res.innerHTML = '';
        res.append(h('div', { class: 'muted' }, '檢查中…'));
        try { st.res = await P.api('prot_check', { root: st.root }); Disk.last = 0; self.show('check'); } catch (e) { res.innerHTML = ''; res.append(h('div', { class: 'card err' }, e.message)); }
      }
      function paint() {
        res.innerHTML = '';
        const f = st.res.findings || [];
        if (!f.length) { res.append(h('div', { class: 'okbox' }, '✅ 沒有發現行動碟病毒手法', st.res.immunized ? '（已免疫）' : '')); return; }
        const sel = new Set(f.map((x, i) => (x.fix ? i : -1)).filter((i) => i >= 0 && f[i].level !== 'info'));
        const tb = h('table', { class: 'grid' }, h('tr', {}, h('th', {}), h('th', {}, '等級'), h('th', {}, '問題'), h('th', {}, '檔案'), h('th', {}, '處理方式')));
        f.forEach((x, i) => tb.append(h('tr', { class: x.level === 'danger' ? 'bad' : '' },
          h('td', {}, x.fix ? h('input', { type: 'checkbox', checked: sel.has(i), onchange: (e) => (e.target.checked ? sel.add(i) : sel.delete(i)) }) : null),
          h('td', {}, h('span', { class: 'pill ' + LV[x.level][2] }, LV[x.level][0] + ' ' + LV[x.level][1])), h('td', {}, x.msg), h('td', { class: 'small' }, x.file),
          h('td', { class: 'small' }, { quarantine: '移到隔離區', unhide: '取消隱藏（把資料找回來）' }[x.fix] || '—'))));
        res.append(h('h2', {}, '發現 ' + f.length + ' 個問題'), h('div', { class: 'tbl-wrap' }, tb),
          P.can('PROT', 2) ? h('div', { class: 'acts' }, h('button', { class: 'primary', id: 'protFix', onclick: async () => {
            const items = Array.from(sel).map((i) => f[i]);
            if (!items.length) { UI.toast('請勾選要修復的項目', 'err'); return; }
            try {
              const r = await P.api('prot_fix', { items, root: st.root });
              const bad = r.done.filter((x) => !x.ok);
              UI.toast('已修復 ' + (r.done.length - bad.length) + ' 項' + (bad.length ? '，' + bad.length + ' 項失敗：' + bad[0].msg : ''), bad.length ? 'err' : 'ok');
              await run();
            } catch (e) { UI.toast(e.message, 'err'); }
          } }, '🩹 修復勾選的項目'), h('span', { class: 'hint small' }, '修復後建議再做一次「完整病毒掃描」。被隔離的檔案可以在「掃毒 → 隔離區」還原。')) : h('p', { class: 'hint' }, '你沒有修復的權限，請洽管理員。'));
      }
      if (st.res) paint();
      else res.append(h('div', { class: 'empty' }, '選一個行動碟後按「開始防駭檢查」'));
      self.run = run;
    },

    async readonly(d) {
      UI.dialog({ title: '🔒 唯讀保護：' + Disk.name(d), width: '560px', body: h('div', {},
        h('p', {}, '開啟唯讀後，這支行動碟不能寫入、修改或刪除檔案——病毒也寫不進去。適合放安裝檔、重要資料的行動碟。'),
        h('p', { class: 'hint' }, d.virtual ? '虛擬行動碟：會把裡面的檔案設成唯讀（模擬）。' : (P.mac ? 'Mac：會把這支行動碟重新掛載成唯讀，拔掉再插回就恢復可寫入。' : '真的行動碟要系統管理員權限：按下後 Windows 會跳出「使用者帳戶控制」，請按「是」。')),
        h('p', { class: 'hint small' }, '另外在「自動保護」可以設定「這台電腦所有 USB 行動碟都唯讀」。')),
      buttons: [{ text: '取消' }, { text: '取消唯讀', onclick: () => act(false) }, { text: '開啟唯讀', cls: 'primary', onclick: () => act(true) }] });
      async function act(on) { try { const r = await P.api('prot_readonly', { id: d.id, on }); UI.toast(r.msg, 'ok'); } catch (e) { UI.toast(e.message, 'err'); } }
    },

    async policy(el) {
      const r = await P.api('prot_policy', {});
      const o = r.options;
      const sw = (k, t, d) => h('label', { class: 'sw' }, h('input', { type: 'checkbox', checked: !!o[k], disabled: !r.can_edit, onchange: async (e) => { try { await P.api('prot_options', { [k]: e.target.checked }); UI.toast('已儲存', 'ok'); } catch (er) { UI.toast(er.message, 'err'); } } }), h('span', {}, h('b', {}, t), h('small', { class: 'muted' }, d)));
      el.append(h('div', { class: 'card' }, h('h2', {}, '⚙️ 插入行動碟時自動保護'),
        sw('insert_check', '自動防駭檢查', '插入時馬上檢查 autorun、捷徑病毒、隱藏資料夾（幾秒鐘就好），信任的行動碟會略過'),
        sw('insert_scan', '自動完整病毒掃描', '插入時用 Defender＋KicomAV 掃整支行動碟（行動碟很大時會比較久）'),
        sw('alert_unknown', '沒看過的行動碟要提醒', '第一次插入的行動碟會詢問是否設為信任'),
        sw('box_prompt', '有保險箱就跳出解鎖', '插入有加密保險箱的行動碟時，直接跳出手機人臉／密碼解鎖'),
        sw('auto_immunize', '自動 autorun 免疫', '插入時自動建立 autorun.inf 免疫資料夾'),
        sw('activity_monitor', '監看檔案活動（勒索軟體警示）', '記錄行動碟上的新增、修改、刪除；10 秒內大量修改會立刻警示'),
        sw('insert_open', '插入時叫出行動碟管家', '把視窗拉到最前面'),
        sw('show_hidden', '檔案總管預設顯示隱藏檔', '')),
      P.mac ? null : h('div', { class: 'card' }, h('h2', {}, '🔒 這台電腦的 USB 寫入保護'),
        h('p', {}, '目前：', r.usb_readonly ? h('b', { class: 'bad-t' }, '所有 USB 行動碟都是唯讀') : h('b', {}, '可以寫入')),
        h('p', { class: 'hint' }, '開啟後，插到這台電腦的任何 USB 行動碟都不能寫入（防止資料被複製帶走、防止病毒寫入）。需要系統管理員權限，Windows 會跳出確認視窗。已經插著的行動碟要拔掉重插才會生效。'),
        r.can_edit ? h('button', { class: r.usb_readonly ? '' : 'primary', onclick: async () => { try { const x = await P.api('prot_policy', { usb_readonly: !r.usb_readonly }); UI.toast(x.usb_readonly ? '已開啟 USB 唯讀' : '已關閉 USB 唯讀', 'ok'); this.show('policy'); } catch (e) { UI.toast(e.message, 'err'); } } }, r.usb_readonly ? '關閉 USB 唯讀' : '開啟 USB 唯讀') : null));
    },

    async trust(el) {
      const rows = await P.get('drive_known');
      const tb = h('table', { class: 'grid' }, h('tr', {}, ['行動碟', '序號', '型號', '容量', '插入次數', '最近插入', '檢查', '狀態', '備註', ''].map((t) => h('th', {}, t))));
      rows.forEach((r) => {
        const note = h('input', { value: r.note, placeholder: '保管人、用途', style: { width: '140px' } });
        const sel = h('select', {}, [[1, '✅ 信任'], [0, '未設定'], [-1, '⛔ 不信任']].map(([v, t]) => h('option', { value: v, selected: r.trusted === v }, t)));
        tb.append(h('tr', {}, h('td', {}, r.label || '（沒有名稱）'), h('td', { class: 'small' }, r.serial), h('td', { class: 'small' }, r.model), h('td', { class: 'num' }, F.size(r.total)), h('td', { class: 'num' }, r.times),
          h('td', { class: 'small' }, r.last_seen || ''), h('td', {}, r.last_check ? F.pill({ clean: 'clean', warn: 'suspicious', danger: 'infected' }[r.last_check]) : ''), h('td', {}, sel), h('td', {}, note),
          h('td', {}, P.can('PROT', 2) ? [h('button', { class: 'small', onclick: async () => { try { await P.api('drive_trust', { serial: r.serial, trusted: Number(sel.value), note: note.value }); UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '儲存'),
            h('button', { class: 'small', onclick: async () => { if (await UI.confirm('忘記這支行動碟的紀錄？', '忘記')) { await P.api('drive_forget', { serial: r.serial }); this.show('trust'); } } }, '✕')] : null)));
      });
      el.append(h('div', { class: 'card' }, h('h2', {}, '✅ 認識的行動碟'), h('p', { class: 'hint' }, '用磁碟區序號辨認行動碟（格式化後序號會改變）。設為「信任」的行動碟插入時不再提醒、略過自動檢查；「不信任」的會警告並建議退出。'),
        rows.length ? h('div', { class: 'tbl-wrap' }, tb) : h('div', { class: 'empty' }, '還沒有插入過行動碟')));
    },

    async log(el) {
      const rows = await P.get('drive_log', { limit: 400 });
      el.append(h('div', { class: 'card' }, h('h2', {}, '📋 行動碟事件紀錄'), rows.length ? h('div', { class: 'tbl-wrap', style: { maxHeight: '65vh' } }, h('table', { class: 'grid' },
        h('tr', {}, ['時間', '事件', '行動碟', '序號', '內容', '使用者'].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', { class: r.level === 'danger' ? 'bad' : '' }, h('td', { class: 'small' }, r.at), h('td', {}, global.EVN[r.event] || r.event), h('td', {}, r.label), h('td', { class: 'small' }, r.serial), h('td', { class: 'small' }, r.detail), h('td', { class: 'small' }, r.uid || '自動')))))
        : h('div', { class: 'empty' }, '沒有紀錄')));
    },

    async activity(el) {
      const rows = await P.get('activity', { limit: 500 });
      const K = { created: '➕ 新增', modified: '✏️ 修改', deleted: '🗑️ 刪除', moved: '🔀 改名／搬移' };
      el.append(h('div', { class: 'card' }, h('h2', {}, '📝 行動碟檔案活動'), h('p', { class: 'hint' }, '插著的行動碟上每一個新增、修改、刪除、改名都會記錄（最多保留 5 萬筆）。10 秒內大量修改會跳出勒索軟體警示。'),
        rows.length ? h('div', { class: 'tbl-wrap', style: { maxHeight: '62vh' } }, h('table', { class: 'grid' }, h('tr', {}, ['時間', '動作', '檔案', '改名後'].map((t) => h('th', {}, t))),
          rows.map((r) => h('tr', {}, h('td', { class: 'small' }, r.at), h('td', {}, K[r.kind] || r.kind), h('td', { class: 'small' }, r.path), h('td', { class: 'small' }, r.dest)))))
          : h('div', { class: 'empty' }, '還沒有檔案活動')));
    },
  };
  App.register('protect', page);
})(window);
