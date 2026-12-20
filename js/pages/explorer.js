/* 行動碟總管：左邊行動碟清單、右邊檔案清單；複製、剪下、貼上、改名、刪除、壓縮、解壓縮、掃毒、批次改名、顯示隱藏檔、屬性。
 * 從 Windows 檔案總管拖檔案進來＝複製到目前的資料夾。 */
(function (global) {
  'use strict';
  const { h } = UI;
  const P = Platform;
  const st = { path: '', hidden: false, sel: new Set(), clip: null, items: [], sort: 'name', filter: '' };

  const page = {
    async render(main, arg) {
      if (arg && (arg.path || arg.root)) st.path = arg.path || arg.root;
      this.main = main;
      const side = h('div', { class: 'card ex-side' });
      const body = h('div', { class: 'card ex-main' });
      main.append(h('div', { class: 'ex-wrap' }, side, body));
      this.side = side; this.body = body;
      this.onDisk = (e) => { if (e.kind === 'insert' || e.kind === 'remove') { this.paintSide(); if (e.kind === 'remove' && st.path.toLowerCase().startsWith(e.drive.root.toLowerCase())) { st.path = ''; this.load(); } } };
      App.diskListeners.add(this.onDisk);
      await this.paintSide();
      if (!st.path) { const d = Disk.drives.find((x) => !x.empty); if (d) st.path = d.root; }
      await this.load();
    },
    leave() { App.diskListeners.delete(this.onDisk); },
    refresh() { return this.load(); },
    onDrop(paths) {
      if (!st.path) { UI.toast('請先打開一個行動碟或資料夾', 'err'); return true; }
      copyTo(paths, st.path, false);
      return true;
    },

    async paintSide() {
      const ds = await Disk.list(true);
      this.side.innerHTML = '';
      this.side.append(h('h3', { style: { marginTop: 0 } }, '💾 行動碟'));
      if (!ds.filter((d) => !d.empty).length) this.side.append(h('div', { class: 'muted small' }, '沒有偵測到行動碟'));
      ds.filter((d) => !d.empty).forEach((d) => this.side.append(h('button', { class: 'ex-drive' + (st.path.toLowerCase().startsWith(d.root.toLowerCase()) ? ' on' : ''), onclick: () => { st.path = d.root; this.load(); this.paintSide(); } },
        h('span', {}, Disk.icon(d)), h('div', {}, h('b', {}, Disk.name(d)), h('small', {}, '可用 ' + F.size(d.free))))));
      this.side.append(h('h3', {}, '💻 這台電腦'));
      const home = P.state && P.state.home;
      [['🖥️', '桌面', 'Desktop'], ['📄', '文件', 'Documents'], ['⬇️', '下載', 'Downloads'], ['🖼️', '圖片', 'Pictures']].forEach(([ic, t, k]) =>
        this.side.append(h('button', { class: 'ex-drive', onclick: async () => { const r = await P.api('fs_list', { path: '' }); const f = r.items.find((x) => x.path.endsWith(k)); st.path = f ? f.path : (home || ''); this.load(); } }, h('span', {}, ic), h('div', {}, h('b', {}, t)))));
      this.side.append(h('button', { class: 'ex-drive', onclick: async () => { const p = await P.pickFolder(st.path); if (p) { st.path = p; this.load(); } } }, h('span', {}, '📁'), h('div', {}, h('b', {}, '選擇資料夾…'))));
    },

    async load() {
      const b = this.body;
      st.sel.clear();
      if (!st.path) { b.innerHTML = ''; b.append(h('div', { class: 'empty' }, '請從左邊選一個行動碟或資料夾')); return; }
      let r;
      try { r = await P.api('ex_list', { path: st.path, hidden: st.hidden }); } catch (e) { b.innerHTML = ''; b.append(h('div', { class: 'card err' }, e.message)); return; }
      st.items = r.items; st.drive = r.drive; st.parent = r.parent;
      b.innerHTML = '';
      const crumbs = h('div', { class: 'crumbs' });
      const root = r.drive ? r.drive.root : '';
      const parts = [];
      let acc = '';
      const rel = root && st.path.toLowerCase().startsWith(root.toLowerCase()) ? st.path.slice(root.length) : st.path;
      if (root) parts.push([Disk.icon(r.drive) + ' ' + Disk.name(r.drive), root]);
      acc = root;
      rel.split(/[\\/]/).filter(Boolean).forEach((x) => { acc = acc ? F.join(acc, x) : x + F.BS; parts.push([x, acc]); });
      parts.forEach(([t, p], i) => { crumbs.append(h('button', { class: 'crumb', onclick: () => { st.path = p; this.load(); } }, t)); if (i < parts.length - 1) crumbs.append(h('span', { class: 'muted' }, '›')); });
      const tb = (ic, t, fn, opt = {}) => (opt.need && !P.can(opt.need[0], opt.need[1]) ? null : h('button', { class: 'small' + (opt.cls ? ' ' + opt.cls : ''), title: opt.title || t, id: opt.id, onclick: fn }, ic + ' ' + t));
      const bar = h('div', { class: 'ex-bar', id: 'exBar' },
        tb('⬆️', '上一層', () => { if (st.parent) { st.path = st.parent; this.load(); } }),
        tb('➕', '新資料夾', () => this.mkdir()),
        tb('📥', '從電腦複製進來', async () => { const fs = await P.pickFiles('any', true); if (fs.length) copyTo(fs, st.path, false); }),
        tb('📋', '複製', () => this.setClip(false)), tb('✂️', '剪下', () => this.setClip(true), { need: ['DRV', 2] }),
        tb('📌', '貼上', () => this.paste(), { id: 'exPaste' }),
        tb('📤', '複製到電腦…', () => this.exportSel()),
        tb('✏️', '改名', () => this.renameOne(), { need: ['DRV', 2] }),
        tb('🗑️', '刪除', () => this.del(), { need: ['DRV', 2], cls: 'danger-t' }),
        tb('🗜️', '壓縮', () => this.withSel((ps) => App.go('compress', { sources: ps }))),
        tb('📦', '解壓縮', () => this.withSel((ps) => App.go('tasks', { add: ps.filter((p) => st.items.find((x) => x.path === p && x.type === 'archive')) }))),
        tb('🦠', '掃毒', () => this.scan()),
        tb('🔤', '批次改名', () => this.withSel((ps) => App.go('rename', { files: ps }), true), { need: ['DRV', 1] }),
        tb('🔍', '搜尋這裡', () => App.go('search', { root: st.path })),
        h('label', { class: 'small chk' }, h('input', { type: 'checkbox', checked: st.hidden, onchange: (e) => { st.hidden = e.target.checked; this.load(); } }), ' 顯示隱藏檔'));
      const filt = h('input', { placeholder: '🔎 篩選這個資料夾', value: st.filter, class: 'ex-filter', oninput: (e) => { st.filter = e.target.value; paint(); } });
      const list = h('div', { class: 'tbl-wrap ex-list' });
      const info = h('div', { class: 'small muted' });
      b.append(h('div', { class: 'row-flex' }, crumbs, h('span', { class: 'grow' }), filt), bar, list, info);
      const self = this;
      function paint() {
        list.innerHTML = '';
        const flt = st.filter.toLowerCase();
        let items = st.items.filter((x) => !flt || x.name.toLowerCase().includes(flt));
        const key = { name: (x) => x.name.toLowerCase(), size: (x) => x.size, mtime: (x) => x.mtime }[st.sort.replace('-', '')];
        items = items.slice().sort((a, c) => (a.type === 'dir' || a.type === 'box') - (c.type === 'dir' || c.type === 'box') ? ((c.type === 'dir' || c.type === 'box') - (a.type === 'dir' || a.type === 'box')) : (key(a) > key(c) ? 1 : key(a) < key(c) ? -1 : 0) * (st.sort.startsWith('-') ? -1 : 1));
        const all = h('input', { type: 'checkbox', onchange: (e) => { items.forEach((x) => (e.target.checked ? st.sel.add(x.path) : st.sel.delete(x.path))); paint(); } });
        const th = (t, k) => h('th', { class: 'sortable', onclick: () => { st.sort = st.sort === k ? '-' + k : k; paint(); } }, t + (st.sort.replace('-', '') === k ? (st.sort.startsWith('-') ? ' ▼' : ' ▲') : ''));
        const tbl = h('table', { class: 'grid ex' }, h('tr', {}, h('th', {}, all), th('名稱', 'name'), th('修改日期', 'mtime'), th('大小', 'size'), h('th', {}, '')));
        if (!items.length) tbl.append(h('tr', {}, h('td', { colspan: 5, class: 'empty' }, st.filter ? '沒有符合的項目' : '這個資料夾是空的。可以把檔案從 Windows 拖進來複製到這裡。')));
        items.forEach((x) => {
          const tr = h('tr', { class: (st.sel.has(x.path) ? 'sel ' : '') + (x.hidden ? 'hid' : ''), ondblclick: () => self.openItem(x), oncontextmenu: (e) => { e.preventDefault(); if (!st.sel.has(x.path)) { st.sel.clear(); st.sel.add(x.path); paint(); } self.ctx(e, x); } },
            h('td', {}, h('input', { type: 'checkbox', checked: st.sel.has(x.path), onchange: (e) => { e.target.checked ? st.sel.add(x.path) : st.sel.delete(x.path); tr.classList.toggle('sel', e.target.checked); upd(); } })),
            h('td', { class: 'nm', onclick: (e) => { if (e.ctrlKey) { st.sel.has(x.path) ? st.sel.delete(x.path) : st.sel.add(x.path); } else { st.sel.clear(); st.sel.add(x.path); } paint(); } },
              h('span', { class: 'fi' }, x.type === 'box' ? '🔐' : F.icon(x.name, x.type === 'dir')), x.name,
              x.hidden ? h('span', { class: 'pill' }, '隱藏') : null, x.system ? h('span', { class: 'pill warn' }, '系統') : null, x.readonly ? h('span', { class: 'pill' }, '唯讀') : null,
              x.type === 'box' ? h('span', { class: 'pill ok' }, '加密保險箱') : null),
            h('td', { class: 'small' }, x.mtime), h('td', { class: 'num' }, x.type === 'dir' || x.type === 'box' ? '' : F.size(x.size)),
            h('td', {}, h('button', { class: 'small ghost-d', title: '更多', onclick: (e) => { st.sel.clear(); st.sel.add(x.path); paint(); self.ctx(e, x); } }, '⋯')));
          tbl.append(tr);
        });
        list.append(tbl);
        upd();
      }
      function upd() {
        const n = st.items.length;
        info.textContent = n + ' 個項目' + (st.sel.size ? '，已選 ' + st.sel.size + ' 個' : '') + (r.hidden_count && !st.hidden ? '，另有 ' + r.hidden_count + ' 個隱藏項目（勾選「顯示隱藏檔」可以看到）' : '') + (st.clip ? '　｜　剪貼簿：' + st.clip.paths.length + ' 個（' + (st.clip.move ? '剪下' : '複製') + '）' : '');
        const pb = document.getElementById('exPaste'); if (pb) pb.disabled = !st.clip;
      }
      this.paint = paint;
      paint();
      this.paintSide();
    },

    selPaths() { return Array.from(st.sel); },
    withSel(fn, allowFolder) {
      const ps = this.selPaths();
      if (!ps.length) { if (allowFolder) return App.go('rename', { folder: st.path }); UI.toast('請先勾選檔案', 'err'); return; }
      fn(ps);
    },
    openItem(x) {
      if (x.type === 'dir') { st.path = x.path; this.load(); return; }
      if (x.type === 'box') { P.api('box_list', { extra: [x.path] }).then((r) => { const b = r.boxes.find((y) => y.path.toLowerCase() === x.path.toLowerCase()); if (b) Disk.unlockDialog(b); }); return; }
      if (x.type === 'archive') { App.go('browse', { path: x.path }); return; }
      openFile(x.path);
    },
    ctx(e, x) {
      const anchor = e.currentTarget && e.currentTarget.getBoundingClientRect ? e.currentTarget : document.body;
      const m = UI.menu(anchor, [
        { text: x.type === 'dir' ? '📂 開啟' : x.type === 'box' ? '🔓 解鎖保險箱' : x.type === 'archive' ? '📂 瀏覽壓縮檔' : '▶️ 開啟', run: () => this.openItem(x) },
        x.type === 'archive' ? { text: '📦 解壓縮', run: () => App.go('tasks', { add: this.selPaths() }) } : { hidden: true },
        { text: '📋 複製', run: () => this.setClip(false) },
        P.can('DRV', 2) ? { text: '✂️ 剪下', run: () => this.setClip(true) } : { hidden: true },
        { text: '📤 複製到電腦…', run: () => this.exportSel() },
        null,
        P.can('DRV', 2) ? { text: '✏️ 改名', run: () => this.renameOne() } : { hidden: true },
        { text: '🔤 批次改名', run: () => App.go('rename', { files: this.selPaths() }) },
        { text: '🗜️ 壓縮', run: () => App.go('compress', { sources: this.selPaths() }) },
        { text: '🦠 掃毒', run: () => this.scan() },
        P.can('DRV', 2) ? { text: x.hidden ? '👁️ 取消隱藏' : '🙈 設為隱藏', run: () => this.attr({ hidden: !x.hidden }) } : { hidden: true },
        P.can('DRV', 2) ? { text: x.readonly ? '🔓 取消唯讀' : '🔒 設為唯讀', run: () => this.attr({ readonly: !x.readonly }) } : { hidden: true },
        { text: 'ⓘ 內容', run: () => this.props(x) },
        null,
        P.can('DRV', 2) ? { text: '🗑️ 刪除', run: () => this.del() } : { hidden: true },
      ].filter((it) => it !== undefined));
      if (e.clientX) { m.style.left = Math.min(innerWidth - m.offsetWidth - 6, e.clientX) + 'px'; m.style.top = Math.min(innerHeight - m.offsetHeight - 6, e.clientY) + 'px'; }
    },
    setClip(move) { const ps = this.selPaths(); if (!ps.length) { UI.toast('請先勾選檔案', 'err'); return; } st.clip = { paths: ps, move }; UI.toast((move ? '已剪下 ' : '已複製 ') + ps.length + ' 個，到目的資料夾按「貼上」', 'ok'); this.paint(); },
    async paste() { if (!st.clip) return; await copyTo(st.clip.paths, st.path, st.clip.move); if (st.clip.move) st.clip = null; },
    async exportSel() { const ps = this.selPaths(); if (!ps.length) { UI.toast('請先勾選檔案', 'err'); return; } const d = await P.pickFolder(); if (d) copyTo(ps, d, false); },
    async mkdir() {
      const n = await UI.prompt('新資料夾的名稱', '新資料夾');
      if (!n) return;
      try { await P.api('ex_mkdir', { path: st.path, name: n }); this.load(); } catch (e) { UI.toast(e.message, 'err'); }
    },
    async renameOne() {
      const ps = this.selPaths();
      if (ps.length !== 1) { if (ps.length > 1) App.go('rename', { files: ps }); else UI.toast('請先勾選一個檔案', 'err'); return; }
      const n = await UI.prompt('新的名稱', F.base(ps[0]), '改名');
      if (!n || n === F.base(ps[0])) return;
      try { await P.api('ex_rename', { path: ps[0], name: n }); this.load(); } catch (e) { UI.toast(e.message, 'err'); }
    },
    async del() {
      const ps = this.selPaths();
      if (!ps.length) { UI.toast('請先勾選要刪除的檔案', 'err'); return; }
      const onUsb = st.drive && (st.drive.usb || st.drive.virtual);
      if (!(await UI.confirm('刪除 ' + ps.length + ' 個項目？\n' + ps.slice(0, 6).map(F.base).join('\n') + (ps.length > 6 ? '\n…' : '') + (onUsb ? '\n\n⚠️ 行動碟沒有資源回收筒，刪除後無法從資源回收筒救回。' : '\n\n會移到資源回收筒。'), '刪除', '請確認'))) return;
      try { const r = await P.api('ex_delete', { paths: ps }); UI.toast(r.msg, 'ok'); this.load(); } catch (e) { UI.toast(e.message, 'err'); }
    },
    async attr(o) { try { await P.api('ex_attr', Object.assign({ paths: this.selPaths() }, o)); this.load(); } catch (e) { UI.toast(e.message, 'err'); } },
    async scan() { const ps = this.selPaths(); const paths = ps.length ? ps : [st.path]; await P.api('job_submit', { kind: 'scan', spec: { paths } }); UI.toast('開始掃描 ' + paths.length + ' 項', 'ok'); App.go('tasks'); },
    async props(x) {
      const r = await P.api('ex_props', { path: x.path });
      const row = (k, v) => h('tr', {}, h('th', {}, k), h('td', {}, v));
      UI.dialog({ title: 'ⓘ ' + r.name, body: h('table', { class: 'grid' }, row('位置', r.path), row('大小', F.size(r.size) + (r.files != null ? '（' + r.files + ' 個檔案）' : '')),
        row('修改時間', r.mtime), row('建立時間', r.ctime), row('屬性', [r.hidden ? '隱藏' : '', r.system ? '系統' : '', r.readonly ? '唯讀' : ''].filter(Boolean).join('、') || '一般'),
        r.target ? row('捷徑目標', r.target) : null) });
    },
  };

  async function copyTo(paths, dest, move) {
    try {
      await P.api('ex_copy', { sources: paths, dest, move, conflict: 'rename' });
      UI.toast((move ? '搬移' : '複製') + ' ' + paths.length + ' 項中，完成後會自動重新整理（任務中心看得到進度）', 'ok');
      const t = setInterval(async () => {
        const js = await P.get('jobs');
        if (!js.some((j) => j.kind === 'copy' && ['queued', 'running'].includes(j.status))) { clearInterval(t); if (App.curName === 'explorer') page.load(); const last = js.find((j) => j.kind === 'copy'); if (last) UI.toast(last.message, last.status === 'done' ? 'ok' : 'err'); }
      }, 1000);
    } catch (e) { UI.toast(e.message, 'err'); }
  }

  async function openFile(path, force) {
    try { await P.api('ex_open', { path, force }); } catch (e) {
      if (e.message.startsWith('NEED_CONFIRM:')) { if (await UI.confirm(e.message.slice(13), '仍要執行', '⚠️ 行動碟上的程式')) openFile(path, true); } else UI.toast(e.message, 'err');
    }
  }

  App.register('explorer', page);
})(window);
