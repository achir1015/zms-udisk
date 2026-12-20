/* 格式化：選行動碟 → 選檔案系統、名稱、配置單位、快速／完整 → 檢查（列出會被清掉的檔案數、保險箱）→ 輸入磁碟機代號確認 → 格式化。 */
(function (global) {
  'use strict';
  const { h } = UI;
  const P = Platform;
  const st = { id: '', fs: 'exFAT', label: '', unit: '預設', quick: true };

  const page = {
    async render(main) {
      if (!P.can('DRV', 2)) { main.append(h('div', { class: 'card' }, '你沒有格式化的權限，請洽管理員。')); return; }
      const r = await P.get('fmt_options');
      const ds = r.drives;
      if (!ds.find((d) => d.id === st.id)) st.id = ds.length ? ds[0].id : '';
      const d = ds.find((x) => x.id === st.id);
      if (d && !st.label) st.label = d.label;
      const fsBox = h('div', { class: 'fsgrid' }, Object.entries(r.fs).map(([k, v]) => h('label', { class: 'fsopt' + (st.fs === k ? ' on' : '') },
        h('input', { type: 'radio', name: 'fs', checked: st.fs === k, onchange: () => { st.fs = k; st.unit = '預設'; App.go('format'); } }), h('b', {}, v.name), h('small', {}, v.desc))));
      const unit = h('select', { onchange: (e) => { st.unit = e.target.value; } }, r.fs[st.fs].units.map((u) => h('option', { selected: st.unit === u }, u)));
      const label = h('input', { value: st.label, placeholder: '磁碟區名稱', oninput: (e) => { st.label = e.target.value; } });
      main.append(h('div', { class: 'card' }, h('h2', {}, '🧹 格式化行動碟'),
        h('p', { class: 'warnbox' }, '⚠️ 格式化會清除行動碟上的「所有」檔案（包括加密保險箱），無法復原。請先把需要的資料複製出來。'),
        h('div', { class: 'small muted' }, '1. 選擇行動碟（為了安全，只會列出 USB 行動碟與記憶卡）'),
        ds.length ? h('div', { class: 'dlist row' }, ds.map((x) => Disk.card(x, { on: x.id === st.id, onclick: () => { st.id = x.id; st.label = x.label; App.go('format'); } }))) : h('div', { class: 'empty' }, '沒有偵測到行動碟'),
        h('div', { class: 'small muted', style: { marginTop: '12px' } }, '2. 檔案系統'), fsBox,
        h('div', { class: 'row-flex', style: { marginTop: '10px' } }, '3. 名稱 ', label, '　配置單位 ', unit,
          h('label', {}, h('input', { type: 'radio', name: 'q', checked: st.quick, onchange: () => { st.quick = true; } }), ' 快速格式化'),
          h('label', { title: '會檢查壞軌並把資料完全覆寫，8 GB 約要 10～30 分鐘' }, h('input', { type: 'radio', name: 'q', checked: !st.quick, onchange: () => { st.quick = false; } }), ' 完整格式化（較久，資料救不回來）')),
        h('div', { class: 'acts' }, h('button', { class: 'danger big', id: 'fmtGo', disabled: !d, onclick: () => this.confirm() }, '🧹 格式化…'))));
    },
    async confirm() {
      let c;
      try { c = await P.api('fmt_check', { id: st.id, fs: st.fs, label: st.label, unit: st.unit }); } catch (e) { UI.toast(e.message, 'err'); return; }
      const d = c.drive;
      const letter = h('input', { placeholder: d.virtual ? d.letter : '例如 ' + d.letter, style: { width: '160px' } });
      UI.dialog({ title: '⚠️ 最後確認', width: '540px', modal: true, body: h('div', {},
        h('p', {}, '要格式化 ', h('b', {}, Disk.name(d)), '（' + F.size(d.total) + '）成 ', h('b', {}, st.fs), '，名稱「' + (st.label || '無') + '」，' + (st.quick ? '快速' : '完整') + '格式化。'),
        h('p', { class: 'warnbox' }, '上面有 ' + c.files + ' 個檔案會全部清除' + (c.boxes.length ? '，包括 ' + c.boxes.length + ' 個加密保險箱（' + c.boxes.map((b) => b.name).join('、') + '）' : '') + '。'),
        d.virtual ? h('p', { class: 'hint' }, '這是虛擬行動碟：只會清空練習用的資料夾。') : h('p', { class: 'hint' }, 'Windows 會跳出「使用者帳戶控制」視窗，請按「是」。'),
        h('p', {}, P.mac && !d.virtual ? '請輸入要格式化的行動碟名稱「' : '請輸入要格式化的磁碟機代號「', h('b', {}, d.letter), '」確認：'), letter),
      buttons: [{ text: '取消' }, { text: '確定格式化', cls: 'danger', onclick: async () => {
        try { await P.api('fmt_run', { id: st.id, fs: st.fs, label: st.label, unit: st.unit, quick: st.quick, confirm_letter: letter.value }); UI.toast('開始格式化，可以在任務中心看進度', 'ok'); App.go('tasks'); } catch (e) { UI.toast(e.message, 'err'); return false; }
      } }] });
    },
  };
  App.register('format', page);
})(window);
