# 資料助秘行動碟管家線上版 https://achir1015.github.io/zms-udisk/
<img width="1919" height="1079" alt="image" src="https://github.com/user-attachments/assets/8334a222-46e8-4b00-87c4-7bd6d5f0a5b9" />
說明


https://github.com/user-attachments/assets/c8f76522-68d2-409b-9b3b-e47d92d59703


USB 隨身碟、記憶卡、外接硬碟的管家：行動碟總管、防駭、加密保險箱（手機 Face ID／臉部解鎖）、搜尋、批次改名、格式化，加上壓縮與解壓縮、掃毒。全繁體中文。

- **行動碟總管**：插入／拔出自動偵測（USB 匯流排判斷），容量、檔案系統、型號；瀏覽、複製、剪下、貼上、改名、刪除、隱藏與唯讀屬性、從 Windows 拖檔案進來；安全退出。
- **防駭保護**：插入時自動檢查 autorun.inf、捷徑病毒（資料夾被藏起來換成 .lnk）、根目錄腳本與程式、偽裝副檔名（照片.jpg.exe）、假資源回收筒；一鍵修復（可疑檔進隔離區可還原、被藏的資料夾取消隱藏）；autorun 免疫資料夾；單支行動碟唯讀、整台電腦 USB 唯讀政策；信任／不信任的行動碟；檔案活動紀錄與勒索軟體警示。
- **加密保險箱**：行動碟上的加密資料夾（AES-256-GCM、AES-128-GCM、ChaCha20-Poly1305、國密 SM4-GCM，1 MB 分塊）；解鎖後對應成磁碟機代號，鎖上時寫回並清除暫存；密碼、24 碼復原碼、手機三種鑰匙。
- **手機人臉解鎖**：電腦顯示 QR 碼 → 手機頁（iPhone、iPad、Android 免安裝）→ 手機內建 Face ID／臉部解鎖（WebAuthn 平台驗證器，支援 PRF 時用它加密手機鑰匙）→ PeerJS 點對點加上一次性 AES-GCM 金鑰傳回電腦。手機不拍照、不保存臉部資料；可配對多支、隨時撤銷；也可設成只能手機解鎖。內建「虛擬手機」可以練習整個流程。
- **搜尋資料**：檔名（一般、萬用字元、正規表示式）、內容（txt、csv、Word、Excel、PowerPoint、PDF）、類型、大小、日期、壓縮檔內檔名；重複檔、大檔案、空間分析。
- **批次改名**：取代、前後置文字、編號、日期、大小寫、刪字、去空白、副檔名，規則可疊加；即時預覽與衝突檢查；兩階段改名失敗會還原；可復原。
- **格式化**：exFAT、FAT32、NTFS 與配置單位；只允許 USB 行動碟，輸入磁碟機代號確認，有保險箱會提醒；系統管理員權限由 Windows 使用者帳戶控制確認。
- **壓縮與解壓縮、掃毒、密碼庫**：沿用資料助秘壓縮與解壓縮管理（ZIP、7Z、RAR、TAR…、Defender＋KicomAV＋內建規則）。
- **AI 助理（MCP）**：`ZMSUDiskMCP.exe`（stdio）讓 Claude 等 AI 助理列行動碟、搜尋、防駭檢查與修復、掃毒、複製、批次改名；不能刪除、格式化或解鎖保險箱。
- **其他**：檔案總管右鍵選單（磁碟、資料夾、資料夾空白處：「資料助秘：行動碟管家」）、桌面捷徑、程式內更新、真人語音動態教學、MariaDB 帳號權限（單一公司）、一鍵虛擬範例（三支虛擬行動碟：業務資料、中毒的隨身碟、保險箱隨身碟＋虛擬 iPhone）。

## 平台

| 平台 | 下載 | 內容 |
|---|---|---|
| Windows 11 | [ZMSUDisk-Setup-1.0.0.exe](https://github.com/achir1015/zms-udisk/releases/latest) | 全部功能、檔案總管右鍵選單 |
| MacBook（macOS 12 以上） | ZMSUDisk-1.0.0-mac.dmg（已公證） | 全部功能、Finder 右鍵「快速動作」；格式化 exFAT／FAT32／APFS／Mac OS 擴充格式 |
| 線上版 | https://achir1015.github.io/zms-udisk/ | 壓縮與解壓縮、病毒規則、密碼庫、手機人臉解鎖頁 |
| iPhone／iPad | https://achir1015.github.io/zms-udisk/ios/ （線上安裝，限登記裝置） | 手機版：人臉解鎖入口、壓縮與解壓縮、病毒規則、密碼庫 |
| Android | ZMSUDisk-1.0.0-android.apk | 同上 |

讀寫真的行動碟（總管、防駭、保險箱、格式化）要用電腦版；手機是保險箱的「臉部鑰匙」。

開發：吳玉柱 先生 與 Claude AI Opus 5.5

## 開發

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py              # 電腦版視窗
.venv\Scripts\python main.py --web 9010   # 只開伺服器，瀏覽器開 http://127.0.0.1:9010/?k=dev（UD_KEY=dev）
.venv\Scripts\python tools\build_windows.py   # 安裝檔 dist-installer\ZMSUDisk-Setup-<版本>.exe
```

資料庫使用內建 MariaDB（連接埠 3958，資料庫 `zms_udisk`）。教學語音：`python tools/make_voice.py`（IndexTTS，需要自己的 Hugging Face 權杖放在 `data/hf_token.txt`）。手機人臉解鎖頁在 `phone/`（線上版網址 `/phone/`，Face ID 需要 https）。

## 參考與授權

MIT。概念參考（沒有使用它們的程式碼）：

- [iSUDisk](https://github.com/wecooperate/iSUDisk)（AGPL-3.0）：加密行動碟、多種演算法（AES、SM4）、SDK 介面 → 本專案的保險箱與 MCP 介面是自己重寫的。
- [FacePass](https://github.com/Xposed-Modules-Repo/io.github.axiom_fn.facepass)（LSPosed 模組）：人臉解鎖的提示流程 → 本專案改用手機內建 Face ID／臉部解鎖（WebAuthn），不需要 root。

使用的元件：cryptography（Apache-2.0／BSD）、watchdog（Apache-2.0）、qrcode（BSD）、PeerJS（MIT，`vendor/peerjs/`）、py7zr（LGPL-2.1+）、pyzipper（MIT）、KicomAV（MIT）、rarfile（ISC）、pikepdf（MPL-2.0）、imageio-ffmpeg（BSD）、pywebview（BSD）、MariaDB（GPL-2.0，獨立程式）。

線上版的壓縮引擎是 [7z-wasm](https://github.com/use-strict/7z-wasm)（7-Zip 的 WebAssembly 版，GNU LGPL；RAR 解壓縮受 unRAR 授權限制），未經修改放在 `vendor/7z/`，授權全文見 `vendor/7z/License.txt` 與 `unRarLicense.txt`。
