/* 搜尋資料：檔名、內容、類型、大小、日期；找重複檔、找大檔案、空間分析。 */
(function (global) {
  'use strict';
  const { h } = UI;
  const P = Platform;
  const st = { roots: [], q: '', content: '', kind: '', match: 'text', min: '', max: '', after: '', before: '', mode: 'text', res: null };
  const KINDS = [['', '全部類型'], ['doc', '📄 文件'], ['image', '🖼️ 圖片'], ['video', '🎞️ 影片'], ['audio', '🎵 音樂'], ['archive', '🗜️ 壓縮檔'], ['program', '⚙️ 程式']];

  const page = {
    async render(main, arg) {
      if (arg && arg.root) st.roots = [arg.root];
      if (!st.roots.length) { const d = (await Disk.list(true)).find((x) => !x.empty); if (d) st.roots = [d.root]; }
      const ds = Disk.drives.filter((d) => !d.empty);
      const rootsBox = h('div', { class: 'row-flex' });
      const paintRoots = () => {
        rootsBox.innerHTML = '';
        ds.forEach((d) => rootsBox.append(h('label', { class: 'chip' + (st.roots.includes(d.root) ? ' on' : '') }, h('input', { type: 'checkbox', checked: st.roots.includes(d.root), onchange: (e) => { e.target.checked ? st.roots.push(d.root) : (st.roots = st.roots.filter((x) => x !== d.root)); paintRoots(); } }), ' ', Disk.icon(d), ' ', Disk.name(d))));
        st.roots.filter((r) => !ds.some((d) => d.root === r)).forEach((r) => rootsBox.append(h('span', { class: 'chip on' }, '📁 ' + r, h('button', { class: 'small', onclick: () => { st.roots = st.roots.filter((x) => x !== r); paintRoots(); } }, '✕'))));
        rootsBox.append(h('button', { class: 'small', onclick: async () => { const p = await P.pickFolder(); if (p) { st.roots.push(p); paintRoots(); } } }, '📁 加入資料夾'));
      };
      paintRoots();
      const inp = (k, ph, type) => { const i = h('input', { placeholder: ph, value: st[k], type: type || 'text', oninput: (e) => { st[k] = e.target.value; } }); return i; };
      const q = inp('q', '檔名：例如 報價單、*.jpg、IMG_48??（空白分開＝都要有）');
      q.classList.add('wide');
      q.id = 'findQ';
      q.addEventListener('keydown', (e) => { if (e.key === 'Enter') go('text'); });
      const sel = (k, opts) => h('select', { onchange: (e) => { st[k] = e.target.value; } }, opts.map(([v, t]) => h('option', { value: v, selected: st[k] === v }, t)));
      const res = h('div');
      main.append(h('div', { class: 'card' }, h('h2', {}, '🔍 搜尋資料'),
        h('div', { class: 'small muted' }, '搜尋範圍'), rootsBox,
        h('div', { class: 'form', style: { marginTop: '10px' } }, q,
          h('div', { class: 'row-flex' }, inp('content', '內容包含（txt、csv、Word、Excel、PowerPoint、PDF）'), sel('kind', KINDS),
            sel('match', [['text', '一般文字'], ['wild', '萬用字元 * ?'], ['regex', '正規表示式']])),
          h('div', { class: 'row-flex small' }, '大小 ', inp('min', '最小 MB', 'number'), '～', inp('max', '最大 MB', 'number'), '　修改日期 ', inp('after', '', 'date'), '～', inp('before', '', 'date'))),
        h('div', { class: 'acts' }, h('button', { class: 'primary', id: 'findGo', onclick: () => go('text') }, '🔍 搜尋'),
          h('button', { onclick: () => go('dupes') }, '👯 找重複檔案'), h('button', { onclick: () => go('big') }, '🐘 找最大的檔案'),
          h('button', { onclick: () => usage() }, '📊 空間分析'))),
      h('div', { class: 'card' }, res));
      if (st.res) paint(st.res);
      else res.append(h('div', { class: 'empty' }, '輸入檔名或內容後按「搜尋」。也可以在檔案總管對資料夾按右鍵「資料助秘：行動碟管家 → 搜尋這裡」。'));

      async function go(mode) {
        if (!st.roots.length) { UI.toast('請選擇搜尋範圍', 'err'); return; }
        res.innerHTML = '';
        res.append(h('div', { class: 'muted' }, '搜尋中…'));
        try {
          const r = await P.api('find', { roots: st.roots, mode, q: st.q, content: st.content, kind: st.kind, match: st.match, min_mb: st.min, max_mb: st.max, after: st.after, before: st.before });
          st.res = Object.assign({ mode }, r);
          paint(st.res);
        } catch (e) { res.innerHTML = ''; res.append(h('div', { class: 'card err' }, e.message)); }
      }
      async function usage() {
        res.innerHTML = '';
        const d = Disk.drives.find((x) => st.roots.includes(x.root));
        if (!d) { UI.toast('空間分析請選一個行動碟', 'err'); return; }
        const u = await P.api('drive_usage', { id: d.id });
        const names = { doc: '📄 文件', image: '🖼️ 圖片', video: '🎞️ 影片', audio: '🎵 音樂', archive: '🗜️ 壓縮檔', program: '⚙️ 程式', other: '📦 其他' };
        const tot = Object.values(u.size).reduce((a, b) => a + b, 0) || 1;
        res.append(h('h2', {}, '📊 ' + Disk.name(d) + ' 空間分析'), Object.keys(names).sort((a, b) => u.size[b] - u.size[a]).map((k) =>
          h('div', { class: 'ubar' }, h('span', { class: 'ul' }, names[k]), h('div', { class: 'cap' }, h('i', { style: { width: Math.round((u.size[k] * 100) / tot) + '%' } })), h('span', { class: 'small' }, F.size(u.size[k]) + '（' + u.count[k] + ' 個）'))));
      }
      function row(x) {
        return h('tr', {}, h('td', {}, F.icon(x.name, x.dir), ' ', h('b', {}, x.name), x.snippet ? h('div', { class: 'small muted' }, '…' + x.snippet + '…') : null),
          h('td', { class: 'small' }, x.where || ''), h('td', { class: 'small', title: x.path }, F.dir(x.path)), h('td', { class: 'num' }, x.dir ? '' : F.size(x.size)), h('td', { class: 'small' }, x.mtime),
          h('td', {}, h('button', { class: 'small', onclick: () => App.go('explorer', { path: x.dir ? x.path : F.dir(x.path) }) }, '📂'), h('button', { class: 'small', onclick: () => P.reveal(x.path) }, '🗂️')));
      }
      function paint(r) {
        res.innerHTML = '';
        if (r.mode === 'dupes') {
          const waste = r.groups.reduce((n, g) => n + g.size * (g.files.length - 1), 0);
          res.append(h('h2', {}, '👯 重複檔案：' + r.groups.length + ' 組，可以省下 ' + F.size(waste)));
          if (!r.groups.length) { res.append(h('div', { class: 'empty' }, '沒有內容完全相同的檔案')); return; }
          r.groups.slice(0, 300).forEach((g) => res.append(h('div', { class: 'dupe' }, h('div', { class: 'small muted' }, F.size(g.size) + ' × ' + g.files.length),
            g.files.map((f, i) => h('div', { class: 'row-flex' }, i ? '　' : '⭐', h('span', { class: 'grow small' }, f.path), h('span', { class: 'small muted' }, f.mtime),
              i && P.can('DRV', 2) ? h('button', { class: 'small', onclick: async (e) => { if (!(await UI.confirm('刪除重複的檔案？\n' + f.path, '刪除'))) return; try { await P.api('ex_delete', { paths: [f.path] }); e.target.closest('.row-flex').remove(); } catch (er) { UI.toast(er.message, 'err'); } } }, '🗑️') : null)))));
          return;
        }
        const rows = r.rows || [];
        res.append(h('div', { class: 'row-flex' }, h('h2', { class: 'grow', style: { margin: 0 } }, r.mode === 'big' ? '🐘 最大的 ' + rows.length + ' 個檔案' : '找到 ' + rows.length + ' 個' + (r.truncated ? '（太多了，只列前面的）' : '')),
          r.scanned ? h('span', { class: 'small muted' }, '檢查了 ' + r.scanned + ' 個檔案，' + r.seconds + ' 秒') : null,
          rows.length && P.can('DRV', 1) ? h('button', { class: 'small', onclick: () => App.go('rename', { files: rows.filter((x) => !x.inner && !x.dir).map((x) => x.path) }) }, '🔤 批次改名這些') : null,
          rows.length ? h('button', { class: 'small', onclick: () => P.saveText('名稱,位置,大小,修改日期\n' + rows.map((x) => [x.name, x.path, x.size, x.mtime].map((v) => '"' + String(v).replace(/"/g, '""') + '"').join(',')).join('\n'), '搜尋結果.csv') }, '⬇️ 匯出 CSV') : null));
        if (!rows.length) { res.append(h('div', { class: 'empty' }, '沒有找到')); return; }
        res.append(h('div', { class: 'tbl-wrap', style: { maxHeight: '60vh' } }, h('table', { class: 'grid' }, h('tr', {}, ['名稱', '找到的地方', '位置', '大小', '修改日期', ''].map((t) => h('th', {}, t))), rows.map(row))));
      }
    },
  };
  App.register('search', page);
})(window);
