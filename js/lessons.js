/* 語音動態教學的內容（tools/make_voice.py 也會讀這個檔，產生每一句的真人語音 MP3）。
 * sel：聚光框指出的地方；do：講這一句之前先做的動作
 *   go:頁面[:參數]、sub:子分頁、click:選擇器 */
window.UD_LESSONS = [
  { id: 'start', only: 'desktop', title: '認識畫面', desc: '行動碟卡片、分頁、常用功能', steps: [
    { sel: '.brand', do: 'go:home', say: '歡迎使用資料助秘行動碟管家線上版！我是小柯，接下來用語音一步一步帶你認識，怎麼管理你的隨身碟和記憶卡。' },
    { sel: '#homeDrives', do: '', say: '首頁會列出插著的每一支行動碟，看得到容量、檔案系統，還有防駭檢查的結果。按開啟就能進到行動碟總管。' },
    { sel: '#tabs', do: '', say: '最上面是分頁：行動碟總管、搜尋資料、批次改名、防駭保護、保險箱、格式化，還有壓縮、掃毒和系統。' },
    { sel: '.quick-grid', do: '', say: '下面是常用功能的捷徑。插入行動碟時，系統會自動做防駭檢查，發現問題會立刻跳出提醒。' },
  ] },
  { id: 'explorer', only: 'desktop', title: '行動碟總管', desc: '瀏覽、複製、改名、刪除、隱藏檔', steps: [
    { sel: '.ex-side', do: 'go:explorer', say: '這是行動碟總管。左邊選行動碟或電腦裡的資料夾，右邊就會列出裡面的檔案。' },
    { sel: '#exBar', do: '', say: '上面的工具列可以新增資料夾、複製、剪下、貼上、改名、刪除，也可以直接壓縮、解壓縮或掃毒。' },
    { sel: '.ex-list', do: '', say: '在檔案上按右鍵有更多功能，例如設為隱藏、設為唯讀、看內容。從 Windows 把檔案拖進來，就會複製到這個資料夾。' },
    { sel: '#exBar', do: '', say: '提醒你，行動碟沒有資源回收筒，刪除前請看清楚。勾選顯示隱藏檔，可以看到被藏起來的檔案。' },
  ] },
  { id: 'search', only: 'desktop', title: '搜尋資料', desc: '找檔名、找內容、找重複檔', steps: [
    { sel: '#findQ', do: 'go:search', say: '搜尋資料可以找檔名，也可以找文件裡面的文字，包括 Word、Excel、PowerPoint 和 PDF。' },
    { sel: '#findGo', do: '', say: '還可以依類型、大小和修改日期篩選。按找重複檔案，會把內容完全一樣的檔案找出來，幫你省下空間。' },
  ] },
  { id: 'rename', only: 'desktop', title: '批次改名', desc: '編號、日期、取代，先預覽可復原', steps: [
    { sel: '#main .card', do: 'go:rename', say: '批次改名可以一次幫很多檔案改名字。先選檔案、資料夾或整支行動碟。' },
    { sel: '#renRules', do: '', say: '再加上規則，例如加編號、加日期、取代文字、去掉多餘的空白。也可以直接選常用範本，像是照片改成日期加編號。' },
    { sel: '#main', do: '', say: '右邊會即時預覽改名前後的樣子，名字重複會標成紅色。改完覺得不對，在最近的改名按復原，就能改回來。' },
  ] },
  { id: 'protect', only: 'desktop', title: '防駭保護', desc: 'autorun、捷徑病毒、免疫、唯讀', steps: [
    { sel: '#main .card', do: 'go:protect', say: '防駭保護專門對付行動碟常見的病毒手法，例如自動執行的 autorun、把資料夾藏起來換成捷徑的捷徑病毒，還有偽裝成照片的程式。' },
    { sel: '#protGo', do: '', say: '選好行動碟，按開始防駭檢查。發現問題，勾選後按修復，可疑的檔案會放進隔離區，被藏起來的資料夾會救回來。' },
    { sel: '#main .card', do: '', say: '按 autorun 免疫，病毒就沒辦法在這支行動碟放自動執行檔。按唯讀保護，行動碟就不能寫入，病毒也寫不進去。' },
    { sel: '.subtabs', do: '', say: '在自動保護可以設定插入時要不要自動檢查、自動掃毒，還有監看檔案活動，短時間大量修改檔案會跳出勒索軟體警示。' },
  ] },
  { id: 'box', only: 'desktop', title: '保險箱與手機人臉解鎖', desc: '加密資料夾、Face ID 解鎖', steps: [
    { sel: '#main .card', do: 'go:box', say: '保險箱是行動碟上的一個加密資料夾。行動碟就算掉了，別人也看不到裡面的檔案。' },
    { sel: '#boxNew', do: '', say: '按建立保險箱，設定密碼，選加密方式。建好以後會給你一組復原碼，請抄下來另外保管，忘記密碼時要用。' },
    { sel: '#main', do: '', say: '解鎖以後，保險箱會變成一個磁碟機，像一般的行動碟一樣使用。按鎖上，就會寫回行動碟，並清除電腦上的暫存。' },
    { sel: '#main', do: '', say: '最方便的是配對手機：解鎖後按配對手機，用手機掃 QR 碼，再用手機內建的 Face ID 或臉部解鎖確認，就配對好了。' },
    { sel: '#main', do: '', say: '以後要開保險箱，選手機人臉解鎖，手機掃一下 QR 碼、看一下手機，就打開了。手機不會拍照，也不會保存你的臉部資料。' },
  ] },
  { id: 'format', only: 'desktop', title: '格式化', desc: 'exFAT、FAT32、NTFS 怎麼選', steps: [
    { sel: '#main .card', do: 'go:format', say: '格式化會清除行動碟上所有的檔案，為了安全，只會列出 USB 行動碟和記憶卡。' },
    { sel: '.fsgrid', do: '', say: '一般建議選 exFAT，電腦、手機和相機都能用。要給車用音響或老電視，選 FAT32。只在 Windows 用，可以選 NTFS。' },
    { sel: '#fmtGo', do: '', say: '按格式化以後，要再輸入一次磁碟機代號確認，才會真的開始，不會一不小心就清掉資料。' },
  ] },
  { id: 'compress', title: '壓縮與自動產生密碼', desc: '格式、等級、密碼、分卷', steps: [
    { sel: '#main .card', do: 'go:compress', say: '壓縮頁面先選要壓縮的檔案或資料夾，再選格式。ZIP 最通用，七Z 壓得最小，還可以連檔名一起加密。' },
    { sel: '#main .card', do: '', say: '要加密，可以自己打密碼，按產生強密碼，或從密碼庫選。也可以勾選每個壓縮檔自動產生不同的新密碼，完成後會顯示，並存進密碼庫。' },
    { sel: '#main .card', do: '', say: '檔案太大寄不出去，就設定分卷大小。壓縮前會先掃描病毒和木馬，乾淨才壓縮，做好之後還會自動測試一次。' },
  ] },
  { id: 'antivirus', only: 'desktop', title: '防毒中心', desc: '壓縮與解壓縮前後掃毒', steps: [
    { sel: '#main .card', do: 'go:antivirus', say: '防毒中心使用微軟 Defender、開源的 KicomAV，加上內建規則，一起檢查病毒和木馬。' },
    { sel: '.sw', do: '', say: '公司的掃毒政策在這裡設定：壓縮前先掃，解壓縮前先掃，解壓縮後再掃一次。發現病毒會問你要刪除、隔離還是保留。' },
  ] },
  { id: 'vault', title: '密碼庫', desc: '常用密碼、自動收錄、匯出匯入', steps: [
    { sel: '#main .card', do: 'go:vault', say: '密碼庫存放常用的密碼，解壓縮時會自動一個一個試。打星號的常用密碼會優先試。' },
    { sel: '#main .card', do: '', say: '密碼可以分類，也看得到每個密碼試過幾次、成功幾次。換電腦的時候，用加密匯出，再到另一台電腦匯入就好。' },
  ] },
  { id: 'system', only: 'desktop', title: '右鍵選單、AI 助理與虛擬範例', desc: '右鍵選單、MCP、練習用的虛擬行動碟', steps: [
    { sel: '.subtabs', do: 'go:admin:shell', say: '在系統的右鍵選單與捷徑，可以啟用檔案總管的右鍵選單。以後對隨身碟按右鍵，就會看到資料助秘行動碟管家。' },
    { sel: '.subtabs', do: 'sub:mcp', say: '在 AI 助理，可以把行動碟管家接到 Claude，用一句話請它幫你檢查隨身碟、找檔案或批次改名。' },
    { sel: '.subtabs', do: 'sub:demo', say: '想先練習，可以建立虛擬範例，有中毒的隨身碟、保險箱隨身碟，還有一支虛擬手機，可以練習人臉解鎖。' },
    { sel: '#btnGuide', do: '', say: '右上角的語音教學按鈕，隨時可以再點開，選想聽的主題。祝你使用愉快！' },
  ] },
  { id: 'w-face', only: 'web', title: '手機人臉解鎖', desc: '用手機的臉打開行動碟保險箱', steps: [
    { sel: '.ud-face', do: 'go:home', say: '手機可以當成行動碟保險箱的鑰匙。先在電腦版打開保險箱，按配對手機，電腦會顯示一個 QR 碼。' },
    { sel: '.ud-face button', do: '', say: '用手機相機掃描 QR 碼，就會打開手機解鎖頁，看一下手機，用 Face ID 或臉部解鎖確認。以後要開保險箱，在電腦選手機人臉解鎖，再掃一次、看一下手機就打開了。' },
  ] },
  { id: 'w-browse', only: 'web', title: '壓縮包瀏覽', desc: '像資料夾一樣打開、預覽、提取', steps: [
    { sel: '#main .card', do: 'go:browse', say: '壓縮包瀏覽可以把壓縮檔當成資料夾打開，雙擊進入資料夾，點一下檔案就能預覽文字和圖片。' },
    { sel: '#main .card', do: '', say: '勾選需要的檔案，按提取所選就會存到這台裝置。ZIP 檔還能直接加入、刪除或改名裡面的檔案，再另外儲存。' },
  ] },
  { id: 'w-special', only: 'web', title: '特殊壓縮', desc: '批次縮小照片', steps: [
    { sel: '#main .card', do: 'go:special', say: '特殊壓縮可以一次把很多張照片縮小，選寄信、一般或網頁，品質和尺寸就會自動設定好。' },
    { sel: '#main', do: '', say: '每張照片都會列出結果，失敗的會寫出原因，可以單獨重試。影片和 PDF 的壓縮，請用電腦版。' },
  ] },
  { id: 'w-antivirus', only: 'web', title: '防毒中心', desc: '內建規則檢查', steps: [
    { sel: '#main .card', do: 'go:antivirus', say: '線上版用內建規則檢查，例如防毒測試碼、偽裝成照片的程式、含巨集的文件。解壓縮後和壓縮前都會自動檢查。' },
    { sel: '#main .card', do: '', say: '可以按用測試碼試試看，看看發現威脅時會怎麼提醒你。需要每天更新病毒碼的完整掃毒，請用電腦版。' },
  ] },
  { id: 'w-privacy', only: 'web', title: '線上版與手機版', desc: '檔案不上傳、離線也能用', steps: [
    { sel: '.brand', do: 'go:home', say: '線上版和手機版可以壓縮、解壓縮、用內建規則掃毒，檔案就在這台裝置裡處理，不會上傳。讀寫真的行動碟，像總管、防駭、保險箱和格式化，請用電腦版。' },
    { sel: '#btnGuide', do: '', say: '工作流程、右鍵選單和多人權限是電腦版的功能。右上角的語音教學按鈕，隨時可以再點開。祝你使用愉快！' },
  ] },
];
