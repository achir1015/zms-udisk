/* 系統：關於與更新、右鍵選單、虛擬範例、壓縮引擎、使用者與權限、公司與備份、操作紀錄。 */
(function (global) {
  'use strict';
  const { h } = global.UI;
  const P = global.Platform;
  const UI = global.UI;

  const Page = {
    async render(main, arg) {
      this.main = main;
      const tabs = [['about', '關於與更新']];
      if (P.desktop) tabs.push(['shell', '右鍵選單與捷徑'], ['mcp', 'AI 助理（MCP）'], ['engine', '壓縮引擎']);
      if (P.desktop && P.can('SYS', 2)) tabs.push(['demo', '虛擬範例']);
      if (P.desktop && P.can('SYS', 1)) tabs.push(['users', '使用者與權限'], ['company', '公司與備份'], ['audit', '操作紀錄']);
      this.bar = h('div', { class: 'subtabs' }, tabs.map(([k, t]) => h('button', { 'data-s': k, onclick: () => this.show(k) }, t)));
      this.body = h('div');
      main.append(this.bar, this.body);
      this.show(tabs.some((t) => t[0] === arg) ? arg : 'about');
    },
    show(k) {
      UI.$$('button', this.bar).forEach((b) => b.classList.toggle('on', b.dataset.s === k));
      this.body.innerHTML = '';
      this[k]();
    },
    card(title, ...kids) { const c = h('div', { class: 'card' }, h('h2', {}, title), ...kids); this.body.append(c); return c; },

    about() {
      this.card('資料助秘行動碟管家線上版',
        h('div', { class: 'about' }, h('img', { src: 'icons/icon-192.png', alt: '' }), h('div', {},
          h('p', {}, '版本 ', h('b', {}, global.UD_VERSION), '　', P.desktop ? '電腦版（內建 MariaDB 資料庫）' : P.mobileApp ? '手機版' : '線上版'),
          h('p', {}, '開發：吳玉柱 先生 與 Claude AI Opus 5.5'),
          h('p', { class: 'muted small' }, '壓縮引擎：Python zipfile／pyzipper（AES）／py7zr／tarfile、Windows 內建 bsdtar（libarchive），可選用 7-Zip。掃毒：Microsoft Defender、KicomAV（開源防毒，MIT）與內建規則。密碼庫概念參考 long_Decompress。線上版／手機版引擎：7z-wasm（7-Zip WebAssembly，LGPL；RAR 依 unRAR 授權）。教學語音以 IndexTTS 依真人聲音樣本產生。'))),
        h('div', { class: 'acts' },
          h('button', { class: 'primary', onclick: () => global.App.checkUpdate(true) }, '🔄 檢查更新'),
          P.desktop ? h('button', { onclick: async () => { try { await P.api('shortcut'); UI.toast('已在桌面建立捷徑', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '🖥 建立桌面捷徑') : null,
          h('button', { onclick: () => { Object.keys(localStorage).filter((k) => k.startsWith('ud.guideSeen')).forEach((k) => localStorage.removeItem(k)); if (global.Guide) global.Guide.menu(); } }, '🔊 播放語音教學'),
          !P.desktop ? h('button', { onclick: () => P.openUrl('https://github.com/achir1015/zms-udisk/releases/latest') }, '⬇ 下載電腦版') : null));
      const c = this.card('支援的格式');
      const fm = ((global.App.engines || {}).formats) || [];
      if (fm.length) {
        c.append(h('table', { class: 'grid' }, h('tr', {}, h('th', {}, '格式'), h('th', {}, '解壓縮'), h('th', {}, '建立'), h('th', {}, '密碼'), h('th', {}, '說明')),
          fm.map((f) => h('tr', {}, h('td', {}, h('b', {}, f.name), ' ', h('span', { class: 'muted small' }, f.ext)), h('td', {}, '✅'), h('td', {}, f.create ? '✅' : '—'), h('td', {}, f.encrypt ? '✅' : '—'), h('td', { class: 'small' }, f.desc)))),
          h('p', { class: 'hint small' }, '分卷（.001、.z01、.part1.rar、.7z.001）會自動合併；Big5／GBK／日文舊壓縮檔的亂碼檔名會自動修正；ZIPX 的 Zstandard、XZ、Deflate64 也能解開。'));
      } else c.append(h('p', { class: 'muted' }, 'ZIP、ZIPX、7Z、RAR、TAR 系列、GZ、BZ2、XZ、ZST、LZ4、WIM、CAB、ISO、ARJ、LZH、ALZ、EGG。'));
    },

    async shell() {
      const s = await P.get('shell_status');
      if (P.mac) {
        this.card('Finder 右鍵「快速動作」',
          h('p', {}, '開啟後，在 Finder 對行動碟、資料夾或檔案按右鍵 →「快速動作」會出現：'),
          h('ul', { class: 'small' }, h('li', {}, '行動碟管家：開啟、防駭檢查、病毒掃描、加密保險箱、搜尋這裡、批次改名、安全退出'),
            h('li', {}, '行動碟管家：解壓縮（壓縮檔）、壓縮成 ZIP')),
          h('p', { class: 'hint small' }, '第一次開啟程式時會自動安裝。沒看到的話：系統設定 → 鍵盤 → 鍵盤快速鍵 → 服務，勾選「行動碟管家：…」。'),
          h('div', { class: 'acts' }, s.installed ? h('span', { class: 'pill ok' }, '✅ 已啟用') : h('span', { class: 'pill' }, '未啟用'),
            h('button', { class: s.installed ? '' : 'primary', onclick: async () => { try { const r = await P.api('shell_install', { on: !s.installed }); UI.toast(r.installed ? '快速動作已啟用' : '快速動作已移除', 'ok'); this.show('shell'); } catch (e) { UI.toast(e.message, 'err'); } } }, s.installed ? '移除快速動作' : '啟用快速動作')));
        this.card('Dock 與桌面', h('p', {}, '在桌面建立「資料助秘行動碟管家線上版」的替身。也可以把程式拖到 Dock 固定。'),
          h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('shortcut'); UI.toast('已在桌面建立替身', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '🖥 建立桌面替身')));
        return;
      }
      this.card('檔案總管右鍵選單',
        h('p', {}, '開啟後，在檔案總管按右鍵會出現行動碟管家的圖示：'),
        h('ul', { class: 'small' }, h('li', {}, '對行動碟、記憶卡（磁碟）：「資料助秘：行動碟管家」→ 開啟、防駭檢查、病毒掃描、保險箱（手機人臉解鎖）、搜尋、批次改名、格式化、安全退出'),
          h('li', {}, '對資料夾或資料夾空白處：「資料助秘：行動碟管家」→ 開啟、搜尋這裡、批次改名這裡、解鎖保險箱'),
          h('li', {}, '對壓縮檔：「資料助秘：解壓縮」；對一般檔案：「資料助秘：壓縮與掃毒」')),
        h('p', { class: 'hint small' }, 'Windows 11 的新式右鍵選單要先按「顯示其他選項」（或 Shift＋右鍵）才看得到。選單只裝在目前登入的使用者，不需要系統管理員權限。'),
        h('div', { class: 'acts' }, s.installed ? h('span', { class: 'pill ok' }, '✅ 已啟用') : h('span', { class: 'pill' }, '未啟用'),
          h('button', { class: s.installed ? '' : 'primary', onclick: async () => { try { const r = await P.api('shell_install', { on: !s.installed }); UI.toast(r.installed ? '右鍵選單已啟用' : '右鍵選單已移除', 'ok'); this.show('shell'); } catch (e) { UI.toast(e.message, 'err'); } } }, s.installed ? '移除右鍵選單' : '啟用右鍵選單')));
      this.card('桌面捷徑', h('p', {}, '在桌面建立「資料助秘行動碟管家線上版」的捷徑。也可以把壓縮檔直接拖到捷徑上打開。'),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('shortcut'); UI.toast('已在桌面建立捷徑', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '🖥 建立桌面捷徑')));
    },

    async mcp() {
      const r = await P.get('mcp_info');
      const copy = (t) => { navigator.clipboard && navigator.clipboard.writeText(t); UI.toast('已複製', 'ok'); };
      this.card('AI 助理（MCP）',
        h('p', {}, '用 MCP 把行動碟管家接到 Claude 等 AI 助理，就能用一句話管理行動碟，例如：「幫我檢查 E 槽隨身碟有沒有捷徑病毒」「把照片資料夾的檔案改成 日期_001 的格式」「找出隨身碟裡重複的檔案」。'),
        h('p', { class: 'hint small' }, '概念參考 iSUDisk 的 SDK 介面。為了安全，AI 助理不能刪除、格式化或解鎖保險箱；防駭修復會先問你、可疑檔放隔離區可以還原；批次改名可以復原。所有動作都記在操作紀錄（使用者 mcp）。'),
        h('h3', {}, 'Claude Code（命令列）'), h('pre', { class: 'notes' }, r.claude_cmd), h('button', { class: 'small', onclick: () => copy(r.claude_cmd) }, '📋 複製'),
        h('h3', {}, 'Claude Desktop 等（設定檔 mcpServers）'), h('pre', { class: 'notes' }, r.config), h('button', { class: 'small', onclick: () => copy(r.config) }, '📋 複製'),
        h('h3', {}, '提供的工具（' + r.tools.length + ' 個）'),
        h('table', { class: 'grid' }, r.tools.map((t) => h('tr', {}, h('td', {}, h('code', {}, t.name)), h('td', { class: 'small' }, t.desc)))));
    },

    async engine() {
      const e = await P.get('engines');
      global.App.engines = e;
      const c = await P.get('company').catch(() => null);
      const en = e.engine;
      const row = (ok, name, desc) => h('tr', {}, h('td', {}, ok ? '✅' : '⚪'), h('td', {}, h('b', {}, name)), h('td', { class: 'small' }, desc));
      const card = this.card('壓縮引擎',
        h('table', { class: 'grid' },
          row(true, 'Python 內建引擎', 'ZIP（含 AES-256 加密）、ZIPX、7Z（含加密檔名）、TAR、GZ、BZ2、XZ、ZST、LZ4 的建立與解壓縮'),
          row(!!en.bsdtar, 'Windows bsdtar（libarchive）', en.bsdtar ? 'RAR、CAB、ISO、LZH 等解壓縮：' + en.bsdtar : '找不到（Windows 10 1803 以後內建）'),
          row(!!en.sevenzip, '7-Zip', en.sevenzip ? en.sevenzip : 'WIM、ARJ、自解壓縮 EXE 需要。安裝 7-Zip（7-zip.org）後會自動找到'),
          row(!!(en.rar || en.unrar), 'WinRAR', en.rar ? '可以建立 RAR：' + en.rar : en.unrar ? '有 UnRAR：' + en.unrar : '建立 RAR 需要 WinRAR（RAR 是專利格式）'),
          row(!!en.kicom_alz, 'KicomAV 外掛', 'ALZ、EGG（韓國舊格式）解壓縮'),
          row(e.special.ffmpeg, 'FFmpeg', '影片壓縮（H.264）'),
          row(e.special.pdf, 'pikepdf', 'PDF 壓縮')));
      if (c && P.can('SYS', 2)) {
        const p7 = h('input', { value: c.options.sevenzip_path || '', placeholder: '7z.exe 的位置（空白＝自動尋找）' });
        const wk = h('input', { type: 'number', min: 1, max: 8, value: c.options.workers || 2, style: { width: '80px' } });
        const auto = h('input', { type: 'checkbox', checked: c.options.auto_save_password !== false });
        const tryv = h('input', { type: 'checkbox', checked: c.options.try_vault !== false });
        card.append(h('h3', {}, '設定'), h('div', { class: 'form' },
          h('label', {}, '7-Zip 位置', h('div', { class: 'row-flex' }, p7, h('button', { class: 'small', onclick: async () => { const r = await P.pickFiles('any', false); if (r.length) p7.value = r[0]; } }, '選擇'))),
          h('label', {}, '同時執行的任務數', wk),
          h('label', { class: 'small' }, tryv, ' 遇到有密碼的壓縮檔，自動試密碼庫'),
          h('label', { class: 'small' }, auto, ' 手動輸入正確的密碼，自動收錄到密碼庫')),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => {
          try { await P.api('company', { name: c.name, out_dir: c.out_dir, options: Object.assign({}, c.options, { sevenzip_path: p7.value.trim(), workers: +wk.value || 2, auto_save_password: auto.checked, try_vault: tryv.checked }) }); UI.toast('已儲存', 'ok'); this.show('engine'); } catch (er) { UI.toast(er.message, 'err'); }
        } }, '儲存')));
      }
    },

    async demo() {
      const out = h('div', { class: 'hint msg' });
      const vlist = h('div');
      const paintV = async () => {
        vlist.innerHTML = '';
        const vs = (await P.api('drives', { all: false })).drives.filter((d) => d.virtual);
        const all = await P.get('vdrives').catch(() => []);
        (all.length ? all : vs).forEach((d) => vlist.append(h('div', { class: 'srcitem' }, '🧪', h('span', { class: 'grow' }, (d.label || d.id) + (d.ejected ? '（已退出）' : '（插著）')),
          d.ejected ? h('button', { class: 'small', onclick: async () => { await P.api('vdrive_insert', { id: d.id }); UI.toast('已重新插入「' + d.label + '」，會跳出插入提醒', 'ok'); paintV(); } }, '💾 重新插入')
            : h('button', { class: 'small', onclick: async () => { await P.api('drive_eject', { id: d.id }); paintV(); } }, '⏏️ 退出'))));
      };
      this.card('虛擬範例（練習與測試用）',
        h('p', {}, '一鍵建立三支「虛擬行動碟」（在程式資料夾裡模擬，不會動到真的隨身碟）和練習用的檔案：'),
        h('ul', {},
          h('li', {}, '🧪 業務資料：文件、照片（練習批次改名）、重複檔、檔名有多餘空白的檔案、影片、壓縮檔'),
          h('li', {}, '🧪 中毒的隨身碟：無害的「假病毒」——autorun.inf、捷徑病毒（資料夾被藏起來換成捷徑）、照片.jpg.exe、假資源回收筒（練習防駭檢查與修復）'),
          h('li', {}, '🧪 保險箱隨身碟：加密保險箱「人事機密」，密碼 ', h('code', {}, 'demo1234'), '，並已配對「虛擬 iPhone」（練習手機人臉解鎖）'),
          h('li', {}, '壓縮檔範例（ZIP、7Z、密碼包、分卷…）放在「文件\\資料助秘行動碟管家\\虛擬範例」'),
          h('li', {}, '範例帳號：demo_mgr（主管）、demo_user（一般使用者）、demo_guest（訪客），密碼都是 ', h('code', {}, 'demo123'))),
        h('div', { class: 'acts' },
          h('button', { class: 'primary', id: 'demoMake', onclick: async (e) => {
            e.currentTarget.disabled = true; out.textContent = '建立中，大約 15 秒…';
            try {
              const r = await P.api('demo_make');
              if (r.disk && r.disk.phone && global.VPhone) VPhone.add(Object.assign({}, r.disk.phone));
              out.textContent = '✅ 已建立 3 支虛擬行動碟、' + r.files + ' 個壓縮範例、' + (Array.isArray(r.users) ? r.users.length : r.users) + ' 個範例帳號。\n保險箱密碼 demo1234；復原碼 ' + ((r.disk && r.disk.phone && r.disk.phone.recovery) || '') + '\n虛擬 iPhone 已配對好，到「保險箱與人臉解鎖」按「解鎖 → 用虛擬手機練習」。';
              global.App.engines = await P.get('engines'); Disk.last = 0; paintV();
            } catch (er) { out.textContent = ''; UI.toast(er.message, 'err'); }
            e.currentTarget.disabled = false;
          } }, '建立／重建虛擬範例'),
          h('button', { onclick: async () => { if (!(await UI.confirm('清除虛擬行動碟、範例檔案、範例帳號、範例密碼與範例工作流程？（真正的資料不會被刪）', '清除'))) return; try { const r = await P.api('demo_clear'); if (global.VPhone) localStorage.removeItem('ud.vphone.records'); out.textContent = '已清除 ' + r.users + ' 個範例帳號與範例資料。'; paintV(); } catch (e) { UI.toast(e.message, 'err'); } } }, '清除虛擬範例')),
        out, h('h3', {}, '虛擬行動碟（練習插拔）'), h('p', { class: 'hint small' }, '按「退出」再「重新插入」，可以練習插入行動碟時的自動防駭檢查與保險箱解鎖提醒。'), vlist);
      paintV();
    },

    async users() {
      const st = P.state || {};
      const list = h('div');
      this.card('使用者與權限', h('div', { class: 'acts' }, P.can('SYS', 2) ? h('button', { class: 'primary', onclick: () => this.editUser({ is_new: true, role: '一般使用者', perms: st.roles['一般使用者'], active: 1 }) }, '＋ 新增使用者') : null), list);
      const rows = await P.get('users');
      list.append(h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['帳號', '姓名', '角色', '部門', '狀態', '最近登入', ''].map((t) => h('th', {}, t))),
        rows.map((u) => h('tr', { class: u.demo ? 'demo' : '' }, h('td', {}, u.uid), h('td', {}, u.name + (u.demo ? '（範例）' : '')), h('td', {}, u.is_admin ? '系統管理員' : u.role), h('td', {}, u.dept),
          h('td', {}, u.active ? '啟用' : '停用'), h('td', {}, u.last_login), h('td', {}, P.can('SYS', 2) ? h('button', { class: 'small', onclick: () => this.editUser(u) }, '修改') : null))))));
    },
    editUser(u) {
      const st = P.state;
      const uid = h('input', { value: u.uid || '', placeholder: '帳號', disabled: !u.is_new });
      const name = h('input', { value: u.name || '', placeholder: '姓名' });
      const dept = h('input', { value: u.dept || '', placeholder: '部門' });
      const pw = h('input', { type: 'password', placeholder: u.is_new ? '密碼（至少 6 個字）' : '新密碼（不改請留白）' });
      const role = h('select', {}, Object.keys(st.roles).map((r) => h('option', { selected: r === (u.is_admin ? '系統管理員' : u.role) }, r)));
      const active = h('input', { type: 'checkbox', checked: u.active !== 0 });
      const perms = Object.assign({}, u.perms || st.roles[role.value]);
      const grid = h('table', { class: 'grid small' });
      const drawPerms = () => {
        grid.innerHTML = '';
        grid.append(h('tr', {}, h('th', {}, '功能'), ['無', '使用', '維護'].map((t) => h('th', {}, t))), st.funcs.map((f) => h('tr', { title: f.desc }, h('td', {}, f.name, h('div', { class: 'muted small' }, f.desc)),
          [0, 1, 2].map((l) => h('td', {}, h('input', { type: 'radio', name: 'p_' + f.id, checked: Number(perms[f.id] || 0) === l, onchange: () => { perms[f.id] = l; } }))))));
      };
      role.onchange = () => { Object.assign(perms, st.roles[role.value]); drawPerms(); };
      drawPerms();
      UI.dialog({ title: u.is_new ? '新增使用者' : '修改使用者', width: '640px', body: h('div', { class: 'form' }, uid, name, dept, pw, h('label', {}, '角色範本 ', role), h('label', { class: 'chk' }, active, '啟用'), grid),
        buttons: [!u.is_new ? { text: '刪除', onclick: async () => { if (!(await UI.confirm('刪除帳號 ' + u.uid + '？', '刪除'))) return false; try { await P.api('user_delete', { uid: u.uid }); this.show('users'); } catch (e) { UI.toast(e.message, 'err'); return false; } } } : null,
          { text: '取消' }, { text: '儲存', cls: 'primary', onclick: async () => {
            try { await P.api('user_save', { uid: uid.value, name: name.value, dept: dept.value, pw: pw.value, role: role.value, is_admin: role.value === '系統管理員', active: active.checked ? 1 : 0, perms, is_new: !!u.is_new }); UI.toast('已儲存', 'ok'); this.show('users'); }
            catch (e) { UI.toast(e.message, 'err'); return false; }
          } }].filter(Boolean) });
    },

    async company() {
      const c = await P.get('company');
      const name = h('input', { value: c.name, placeholder: '公司名稱' });
      const out = h('input', { value: c.out_dir, placeholder: c.default_out });
      this.card('公司設定', h('div', { class: 'form' }, h('label', {}, '公司名稱 ', name), h('label', {}, '匯出檔案資料夾（密碼庫匯出、報表、範例） ', out)),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { await P.api('company', { name: name.value, out_dir: out.value }); P.state.company = { name: name.value }; UI.toast('已儲存', 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '儲存'),
          h('button', { onclick: async () => { const d = await P.pickFolder(out.value || c.default_out); if (d) out.value = d; } }, '選資料夾…')));
      this.card('備份與還原', h('p', {}, '備份會把帳號、權限、密碼庫（加密狀態）、任務與掃毒紀錄、工作流程存成一個 .sql.gz 檔。注意：密碼庫要在同一台電腦（同一把金鑰）才能解開；要帶到別台電腦請用「密碼庫 → 加密匯出」。'),
        h('div', { class: 'acts' }, h('button', { class: 'primary', onclick: async () => { try { const r = await P.api('backup'); UI.toast('已備份：' + r.paths[0], 'ok'); } catch (e) { UI.toast(e.message, 'err'); } } }, '💾 立即備份'),
          h('button', { onclick: async () => {
            const paths = await P.pickFiles('backup', false);
            if (!paths || !paths[0]) return;
            if (!(await UI.confirm('還原會用備份檔的內容取代目前的資料，確定嗎？', '還原'))) return;
            try { await P.api('restore', { path: paths[0] }); UI.toast('還原完成，請重新登入', 'ok'); setTimeout(() => location.reload(), 1500); } catch (e) { UI.toast(e.message, 'err'); }
          } }, '♻ 從備份還原')));
    },

    async audit() {
      const rows = await P.get('audit');
      this.card('操作紀錄（最近 400 筆）', h('div', { class: 'tbl-wrap' }, h('table', { class: 'grid' }, h('tr', {}, ['時間', '帳號', '動作', '對象', '內容'].map((t) => h('th', {}, t))),
        rows.map((r) => h('tr', {}, h('td', {}, r.at), h('td', {}, r.uid), h('td', {}, r.action), h('td', {}, r.target), h('td', { class: 'small' }, (r.detail || '').slice(0, 120)))))));
    },
  };
  global.App.register('admin', Page);
})(window);
