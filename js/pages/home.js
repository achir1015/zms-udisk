/* 首頁：插著的行動碟、快速動作、開著的保險箱、最近事件 */
(function (global) {
  'use strict';
  const { h } = UI;
  const P = Platform;

  const page = {
    async render(main) {
      if (!P.desktop) return renderOnline(main);
      this.main = main;
      const list = h('div', { class: 'dlist', id: 'homeDrives' }, h('div', { class: 'muted' }, '偵測行動碟中…'));
      const side = h('div', { class: 'card' });
      main.append(h('div', { class: 'grid2' },
        h('div', { class: 'card' }, h('div', { class: 'row-flex' }, h('h2', { class: 'grow', style: { margin: 0 } }, '💾 插著的行動碟'),
          h('button', { class: 'small', onclick: () => this.refresh() }, '🔄 重新偵測')), h('div', { style: { marginTop: '10px' } }, list)),
        side));
      const q = (ic, t, d, fn, func, id) => (func && !P.can(func, 1) ? null : h('button', { class: 'qbtn', id, onclick: fn }, h('span', { class: 'ic' }, ic), h('div', {}, h('b', {}, t), h('small', {}, d))));
      main.append(h('div', { class: 'card' }, h('h2', {}, '常用功能'), h('div', { class: 'quick-grid' },
        q('💾', '行動碟總管', '瀏覽、複製、刪除、改名、壓縮、掃毒', () => App.go('explorer'), 'DRV'),
        q('🔍', '搜尋資料', '找檔名、找內容、找重複檔、找大檔案', () => App.go('search'), 'DRV'),
        q('✏️', '批次改名', '編號、日期、取代文字，先預覽、可復原', () => App.go('rename'), 'DRV'),
        q('🛡️', '防駭保護', 'autorun、捷徑病毒、隱藏資料夾、免疫、唯讀', () => App.go('protect'), 'PROT'),
        q('🔐', '保險箱與人臉解鎖', '加密資料夾，用手機 Face ID／臉部解鎖', () => App.go('box'), 'BOX'),
        q('🦠', '病毒掃描', 'Defender＋KicomAV＋內建規則', () => App.go('antivirus'), 'SCAN'),
        q('🗜️', '壓縮與解壓縮', 'ZIP、7Z、RAR、TAR…，密碼庫自動試', () => App.go('compress'), 'ARC'),
        q('🧹', '格式化', 'FAT32／exFAT／NTFS，多重確認不會誤刪', () => App.go('format'), 'DRV'))));
      const ev = h('div');
      main.append(h('div', { class: 'card' }, h('div', { class: 'row-flex' }, h('h2', { class: 'grow', style: { margin: 0 } }, '📋 最近的行動碟事件'),
        P.can('PROT', 1) ? h('button', { class: 'small', onclick: () => App.go('protect', { tab: 'log' }) }, '全部紀錄') : null), ev));
      this.side = side; this.list = list; this.ev = ev;
      this.onDisk = () => this.refresh();
      App.diskListeners.add(this.onDisk);
      await this.refresh();
    },
    leave() { App.diskListeners.delete(this.onDisk); },
    async refresh() {
      if (!this.list || !document.body.contains(this.list)) return;
      let ds = [];
      try { ds = await Disk.list(true); } catch (e) { this.list.textContent = e.message; return; }
      this.list.innerHTML = '';
      if (!ds.length) {
        this.list.append(h('div', { class: 'empty' }, h('div', { style: { fontSize: '40px' } }, '🔌'), '請插入行動碟（USB 隨身碟、記憶卡、外接硬碟）。',
          h('br'), P.can('SYS', 2) ? h('button', { class: 'small', style: { marginTop: '8px' }, onclick: () => App.go('admin', 'demo') }, '🧪 建立虛擬行動碟練習') : null));
      }
      ds.forEach((d) => this.list.append(Disk.card(d, {
        onclick: d.empty ? null : () => App.go('explorer', { path: d.root }),
        actions: (x) => (x.empty ? null : [
          h('button', { class: 'small', onclick: () => App.go('explorer', { path: x.root }) }, '📂 開啟'),
          P.can('PROT', 1) ? h('button', { class: 'small', onclick: () => App.go('protect', { root: x.root }) }, '🛡️ 檢查') : null,
          (x.boxes || []).length && P.can('BOX', 1) ? h('button', { class: 'small', onclick: () => Disk.unlockDialog(x.boxes[0]) }, x.boxes[0].unlocked ? '🔓 已解鎖' : '🔐 解鎖') : null,
          h('button', { class: 'small', onclick: () => Disk.eject(x) }, '⏏️ 退出')]),
      })));
      const open = Disk.open || [];
      this.side.innerHTML = '';
      this.side.append(h('h2', {}, '👋 ' + (P.user ? P.user.name : '') + '，歡迎使用'),
        h('div', { class: 'kpis' }, kp(ds.filter((d) => !d.empty).length, '插著的行動碟'), kp(ds.reduce((n, d) => n + (d.boxes || []).length, 0), '保險箱'),
          kp(open.length, '解鎖中'), kp(ds.filter((d) => d.last_check === 'danger').length, '發現病毒手法')),
        h('h3', {}, '🔓 解鎖中的保險箱'),
        open.length ? open.map((b) => h('div', { class: 'srcitem' }, '🔓', h('span', { class: 'grow' }, b.name + (b.letter ? '（' + b.letter + ':）' : '')),
          h('button', { class: 'small', onclick: () => P.api('box_browse', { id: b.id }) }, '開啟'),
          h('button', { class: 'small', onclick: async () => { try { await P.api('box_lock', { id: b.id }); UI.toast('已鎖上', 'ok'); this.refresh(); } catch (e) { UI.toast(e.message, 'err'); } } }, '🔒 鎖上')))
          : h('div', { class: 'muted small' }, '沒有'),
        Disk.usbReadonly ? h('p', { class: 'warnbox' }, '🔒 這台電腦已開啟「所有 USB 行動碟唯讀」保護') : null,
        h('p', { class: 'hint small' }, '插入行動碟時會自動做防駭檢查；發現 autorun、捷徑病毒或隱藏的資料夾會立刻提醒。也可以在檔案總管對磁碟按右鍵，選「資料助秘：行動碟管家」。'));
      if (P.can('PROT', 1)) {
        try {
          const rows = await P.get('drive_log', { limit: 8 });
          this.ev.innerHTML = '';
          if (!rows.length) this.ev.append(h('div', { class: 'empty' }, '還沒有紀錄'));
          else this.ev.append(h('table', { class: 'grid' }, rows.map((r) => h('tr', { class: r.level === 'danger' ? 'bad' : '' }, h('td', { class: 'small' }, r.at), h('td', {}, EVN[r.event] || r.event), h('td', {}, r.label), h('td', { class: 'small' }, r.detail)))));
        } catch (e) { /* 略過 */ }
      }
    },
  };
  const EVN = { insert: '💾 插入', remove: '🔌 拔出', check: '🛡️ 檢查', fix: '🩹 修復', eject: '⏏️ 退出', format: '🧹 格式化', alert: '🚨 警示', readonly: '🔒 唯讀', immunize: '🧬 免疫', label: '🏷️ 改名' };
  global.EVN = EVN;
  const kp = (n, t) => h('div', { class: 'kpi' }, h('b', {}, n), h('small', {}, t));

  function renderOnline(main) {
    main.append(h('div', { class: 'hero' }, h('div', {},
      h('h1', {}, '資料助秘行動碟管家線上版'),
      h('p', {}, '行動碟的檔案總管：掃毒、防駭（autorun、捷徑病毒）、加密保險箱與手機人臉解鎖、搜尋資料、批次改名、壓縮與解壓縮、格式化。'),
      h('p', {}, '目前先完成 Windows 11 電腦版；MacBook Pro、線上版、iPhone／iPad／Android 版會陸續推出。用手機人臉解鎖保險箱，請在手機打開「手機頁」。'),
      h('div', { class: 'acts' }, h('button', { class: 'primary big', onclick: () => P.openUrl('https://github.com/achir1015/zms-udisk/releases/latest') }, '⬇️ 下載 Windows 版'),
        h('button', { class: 'big', onclick: () => { location.href = 'phone/'; } }, '📱 手機人臉解鎖頁')))));
  }

  if (P.desktop) App.register('home', page);      // 線上版／手機版的首頁在 js/online/pages.js
})(window);
