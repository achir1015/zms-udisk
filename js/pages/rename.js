/* 批次改名：選檔案或資料夾 → 疊加規則 → 即時預覽（衝突標紅）→ 一次改名 → 可復原。 */
(function (global) {
  'use strict';
  const { h } = UI;
  const P = Platform;
  const st = { files: [], folder: '', recursive: false, filter: '', sort: 'name', rules: [{ type: 'number', start: 1, step: 1, digits: 3, pos: 'prefix', sep: '_' }] };
  const TYPES = { replace: '🔁 取代文字', prefix: '⬅️ 加前置文字', suffix: '➡️ 加後置文字', number: '🔢 編號', date: '📅 加日期', case: '🔠 大小寫', remove: '✂️ 刪除幾個字', trim: '🧽 去除多餘空白', ext: '🏷️ 副檔名' };
  const PRESETS = [
    ['📷 照片：日期＋編號', [{ type: 'number', start: 1, step: 1, digits: 3, pos: 'replace' }, { type: 'date', source: 'mtime', format: 'YYYYMMDD', pos: 'prefix', sep: '_' }, { type: 'ext', mode: 'lower' }]],
    ['🔢 只留編號（001、002…）', [{ type: 'number', start: 1, step: 1, digits: 3, pos: 'replace' }]],
    ['🧽 整理檔名（去空白、去「 - 複製」）', [{ type: 'trim' }, { type: 'replace', find: '\\s*-\\s*複製(\\s*\\(\\d+\\))?$', to: '', regex: true }, { type: 'replace', find: '\\s*\\(\\d+\\)$', to: '', regex: true }]],
    ['📁 加上專案名稱', [{ type: 'prefix', text: '專案A_' }]],
  ];
  let timer = 0;

  const page = {
    async render(main, arg) {
      if (arg && arg.files && arg.files.length) { st.files = arg.files; st.folder = ''; }
      else if (arg && (arg.folder || arg.root)) { st.folder = arg.folder || arg.root; st.files = []; }
      const src = h('div', { class: 'card' });
      const rules = h('div', { class: 'card', id: 'renRules' });
      const prev = h('div', { class: 'card' });
      main.append(h('div', { class: 'grid2 ren' }, h('div', {}, src, rules), prev));
      this.src = src; this.rulesEl = rules; this.prev = prev;
      this.paintSrc(); this.paintRules(); this.preview();
    },
    paintSrc() {
      const el = this.src;
      el.innerHTML = '';
      el.append(h('h2', {}, '✏️ 批次改名'),
        h('div', { class: 'row-flex' },
          h('button', { onclick: async () => { const r = await P.pickFiles('any', true); if (r.length) { st.files = r; st.folder = ''; this.paintSrc(); this.preview(); } } }, '➕ 選擇檔案'),
          h('button', { onclick: async () => { const r = await P.pickFolder(st.folder); if (r) { st.folder = r; st.files = []; this.paintSrc(); this.preview(); } } }, '📁 選擇資料夾'),
          h('button', { onclick: async () => { const d = await Disk.pick('要改哪一支行動碟的檔案？'); if (d) { st.folder = d.root; st.files = []; this.paintSrc(); this.preview(); } } }, '💾 選行動碟')),
        st.files.length ? h('p', { class: 'small' }, '已選 ' + st.files.length + ' 個檔案（' + F.dir(st.files[0]) + (st.files.length > 1 ? ' 等' : '') + '）')
          : st.folder ? h('div', {}, h('p', { class: 'small' }, '📁 ' + st.folder),
            h('div', { class: 'row-flex small' }, h('label', {}, h('input', { type: 'checkbox', checked: st.recursive, onchange: (e) => { st.recursive = e.target.checked; this.preview(); } }), ' 包含子資料夾'),
              h('input', { placeholder: '只改這些，例如 *.jpg *.png', value: st.filter, oninput: (e) => { st.filter = e.target.value; this.preview(); } })))
            : h('p', { class: 'hint' }, '先選擇要改名的檔案或資料夾。也可以在行動碟總管勾選檔案後按「批次改名」。'),
        h('div', { class: 'row-flex small' }, '編號順序 ', h('select', { onchange: (e) => { st.sort = e.target.value; this.preview(); } },
          [['name', '依名稱（自然排序）'], ['mtime', '依修改時間'], ['size', '依大小']].map(([v, t]) => h('option', { value: v, selected: st.sort === v }, t)))));
    },
    paintRules() {
      const el = this.rulesEl;
      el.innerHTML = '';
      el.append(h('div', { class: 'row-flex' }, h('h3', { class: 'grow', style: { margin: 0 } }, '規則（由上往下套用）'),
        h('button', { class: 'small', onclick: (e) => UI.menu(e.currentTarget, PRESETS.map(([t, rs]) => ({ text: t, run: () => { st.rules = JSON.parse(JSON.stringify(rs)); this.paintRules(); this.preview(); } }))) }, '⭐ 常用範本'),
        h('button', { class: 'small', onclick: (e) => UI.menu(e.currentTarget, Object.entries(TYPES).map(([k, t]) => ({ text: t, run: () => { st.rules.push(defaults(k)); this.paintRules(); this.preview(); } }))) }, '➕ 加規則')));
      if (!st.rules.length) el.append(h('div', { class: 'empty' }, '還沒有規則，按「加規則」或「常用範本」'));
      st.rules.forEach((r, i) => el.append(ruleBox(r, i, () => { this.paintRules(); this.preview(); }, () => this.preview())));
    },
    preview() {
      clearTimeout(timer);
      timer = setTimeout(() => this.doPreview(), 250);
    },
    async doPreview() {
      const el = this.prev;
      el.innerHTML = '';
      el.append(h('h2', {}, '👀 預覽'));
      if (!st.files.length && !st.folder) { el.append(h('div', { class: 'empty' }, '選好檔案後，這裡會即時顯示改名前後的對照')); return; }
      let r;
      try { r = await P.api('rename_preview', body()); } catch (e) { el.append(h('div', { class: 'card err' }, e.message)); return; }
      el.append(h('div', { class: 'row-flex' }, h('span', { class: 'grow' }, '共 ' + r.rows.length + ' 個，會改 ' + r.changed + ' 個', r.bad ? h('b', { class: 'bad-t' }, '，' + r.bad + ' 個衝突') : null),
        h('button', { class: 'primary', id: 'renGo', disabled: !r.changed || r.bad || !P.can('DRV', 2), onclick: () => this.apply(r) }, '✅ 開始改名')));
      el.append(h('div', { class: 'tbl-wrap', style: { maxHeight: '62vh' } }, h('table', { class: 'grid' }, h('tr', {}, h('th', {}, '原本'), h('th', {}, ''), h('th', {}, '改成')),
        r.rows.slice(0, 1500).map((x) => h('tr', { class: x.status === 'bad' ? 'bad' : x.status === 'same' ? 'demo' : '' }, h('td', { class: 'small' }, x.old), h('td', {}, '→'),
          h('td', {}, h('b', {}, x.new), x.msg ? h('div', { class: 'small bad-t' }, '⚠️ ' + x.msg) : null))))));
      const hist = h('div');
      el.append(h('h3', {}, '🕘 最近的改名（可以復原）'), hist);
      const hs = await P.get('rename_history');
      if (!hs.length) hist.append(h('div', { class: 'muted small' }, '沒有紀錄'));
      hs.slice(0, 8).forEach((x) => hist.append(h('div', { class: 'srcitem' }, h('span', { class: 'grow small' }, x.at + '　' + F.base(x.folder) + '　' + x.cnt + ' 個'),
        x.undone ? h('span', { class: 'pill' }, '已復原') : h('button', { class: 'small', onclick: async () => { if (!(await UI.confirm('把這一批 ' + x.cnt + ' 個檔案改回原本的名稱？', '復原'))) return; try { const u = await P.api('rename_undo', { id: x.id }); UI.toast('已復原 ' + u.n + ' 個', 'ok'); this.doPreview(); } catch (e) { UI.toast(e.message, 'err'); } } }, '↩️ 復原'))));
    },
    async apply(r) {
      if (!(await UI.confirm('確定把 ' + r.changed + ' 個檔案改名？（之後可以按「復原」改回來）', '改名'))) return;
      try {
        const x = await P.api('rename_apply', body());
        UI.toast('已改名 ' + x.n + ' 個', 'ok');
        if (st.files.length) st.files = [];
        this.paintSrc(); this.doPreview();
      } catch (e) { UI.toast(e.message, 'err'); }
    },
  };

  function body() { return { files: st.files, folder: st.folder, recursive: st.recursive, filter: st.filter, rules: st.rules, sort: st.sort }; }
  function defaults(k) {
    return { replace: { type: k, find: '', to: '', regex: false, case: false }, prefix: { type: k, text: '' }, suffix: { type: k, text: '' },
      number: { type: k, start: 1, step: 1, digits: 3, pos: 'prefix', sep: '_' }, date: { type: k, source: 'mtime', format: 'YYYYMMDD', pos: 'prefix', sep: '_' },
      case: { type: k, mode: 'lower' }, remove: { type: k, start: 1, count: 1 }, trim: { type: k }, ext: { type: k, mode: 'lower', text: '' } }[k];
  }
  function ruleBox(r, i, repaint, changed) {
    const set = (k, v) => { r[k] = v; changed(); };
    const inp = (k, ph, type, w) => h('input', { value: r[k] ?? '', placeholder: ph, type: type || 'text', style: { width: w || '' }, oninput: (e) => set(k, type === 'number' ? Number(e.target.value) : e.target.value) });
    const sel = (k, opts) => h('select', { onchange: (e) => set(k, e.target.value) }, opts.map(([v, t]) => h('option', { value: v, selected: r[k] === v }, t)));
    const chk = (k, t) => h('label', { class: 'small' }, h('input', { type: 'checkbox', checked: !!r[k], onchange: (e) => set(k, e.target.checked) }), ' ' + t);
    const body = {
      replace: () => [inp('find', '找'), '→', inp('to', '換成（空白＝刪掉）'), chk('regex', '正規表示式'), chk('case', '分大小寫')],
      prefix: () => [inp('text', '要加在前面的文字')], suffix: () => [inp('text', '要加在後面的文字')],
      number: () => ['從', inp('start', '', 'number', '70px'), '每次加', inp('step', '', 'number', '60px'), '位數', inp('digits', '', 'number', '60px'),
        sel('pos', [['prefix', '放前面'], ['suffix', '放後面'], ['replace', '取代整個檔名']]), '分隔', inp('sep', '', 'text', '40px')],
      date: () => [sel('source', [['mtime', '檔案修改日期'], ['now', '今天']]), sel('format', [['YYYYMMDD', '20261220'], ['YYYY-MM-DD', '2026-12-20'], ['YYYYMMDD_hhmmss', '20261220_093000'], ['YYYY年MM月DD日', '2026年12月20日']]),
        sel('pos', [['prefix', '放前面'], ['suffix', '放後面']]), '分隔', inp('sep', '', 'text', '40px')],
      case: () => [sel('mode', [['lower', '全部小寫'], ['upper', '全部大寫'], ['title', '字首大寫']])],
      remove: () => ['從第', inp('start', '', 'number', '60px'), '個字開始，刪除', inp('count', '', 'number', '60px'), '個字'],
      trim: () => [h('span', { class: 'small muted' }, '去掉頭尾空白，連續空白（含全形）變成一個')],
      ext: () => [sel('mode', [['keep', '不變'], ['lower', '改成小寫'], ['upper', '改成大寫'], ['set', '改成…']]), r.mode === 'set' ? inp('text', '例如 jpg') : null],
    }[r.type];
    return h('div', { class: 'rule' }, h('div', { class: 'row-flex' }, h('b', { class: 'grow' }, (i + 1) + '. ' + TYPES[r.type]),
      i > 0 ? h('button', { class: 'small', title: '往上', onclick: () => { st.rules.splice(i - 1, 0, st.rules.splice(i, 1)[0]); repaint(); } }, '↑') : null,
      h('button', { class: 'small', title: '刪除規則', onclick: () => { st.rules.splice(i, 1); repaint(); } }, '✕')),
    h('div', { class: 'row-flex small', onchange: r.type === 'ext' ? repaint : null }, body()));
  }
  App.register('rename', page);
})(window);
