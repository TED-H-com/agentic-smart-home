# 版本紀錄 / Changelog

版本號對應探索整合的 `manifest.json` 與 GitHub Release。側邊欄 App 是獨立的 Preview，有自己的版本號。

Version numbers follow the discovery integration's `manifest.json` and the GitHub Release. The sidebar App is a separate Preview with its own version.

## 0.12.0 — 2026-12-23

第一個正式版本。安裝檔是 Release 附件 `agentic-discovery.zip`，由標籤所在的 commit 產生。封裝指令固定時區、換行轉換與大檔門檻，這些設定不同的電腦仍會從同一個 commit 重建出相同的位元組。

First formal release. Install from the release asset `agentic-discovery.zip`. It is built from the tagged commit. The packaging command fixes the time zone, line-ending conversion and the large-file threshold, so computers that differ in those settings rebuild the same bytes from one commit.

### 正式功能 / Released

- **Agentic Home Discovery 整合**：盤點 Home Assistant 已發現但尚未設定的裝置，由管理員授權類別（IPP、WLED、Shelly、Yeelight），再交給 Home Assistant 原生流程完成加入。設定頁一次最多選 16 台。
- **Agentic Home 本機對話代理**：中文與英文，在 Home Assistant 內執行，不需要模型金鑰。提議後須在同一對話 90 秒內回覆「確認加入」，一次最多 128 筆。
- **核對與診斷**：「驗證設定」與診斷檔區分已載入的設定與關聯的裝置，不含裝置名稱或識別碼。
- **一行啟用指令**：`scripts/enable-discovery.py` 先建立備份，以未授權任何類別的狀態加入整合，再做唯讀檢查。檢查失敗時會嘗試移除這次加入的整合，並回報是否成功。
- 加入裝置僅在 Home Assistant Core 2026.12.2 與 2026.12.3 啟用。其他版本若能載入此整合，仍可盤點與核對，但不會提交裝置加入流程。

### Preview（已通過模擬測試，尚未經實機驗證）

- **外部 AI 模型工具**：`scan_home` 只回傳統計。`connect_home` 預設關閉。須在整合設定開啟「Preview：允許外部 AI 模型加入裝置」，並且已授權至少一個類別，才會提供。提供後每次最多 16 筆，沒有第二次確認。
- **Matter、Zigbee、藍牙配對引導**：只提供前往原生配對畫面的指引，回覆會標示 Preview。
- **側邊欄 App 0.1.1**：唯讀狀態頁，沒有裝置權限，不保存資料。

### 這一版修正的行為 / Fixed in this release

- 問句（例如「確認加入？」）不再被當成同意。能辨識的拒絕或相反要求（例如「請勿全部加入」、「移除所有裝置」）會撤回提議，不會再開一個新的。
- 同一段對話中若有其他助理插話，先前的提議失效。
- 送出每一台裝置前，重新確認提出要求的管理員仍然有效。要求經由登入的連線送達時（瀏覽器、App 或存取權杖），也會確認該登入未被登出或撤銷。關閉設定對話框會停止尚未送出的裝置。
- 批次進行中重新載入整合，會回報已完成與未送出的筆數，不再顯示成權限錯誤。
- 逾時後才成功的設定會解除重送保護，裝置日後移除時可以再次被發現。
- 同一台裝置以大小寫不同的識別碼重複公告時，不會被加入兩次。第二次公告在批次進行中才出現也一樣，該裝置會留待人工檢視。
- 裝置統計納入子裝置（例如多通道 Shelly）。
- 外部工具呼叫 `connect_home` 時只接受空的參數物件。帶任何參數，或送出 `null`、`false`、`0`、空陣列，都會被拒絕，不會被當成整批加入。
- 設定頁的開關只接受真正的布林值。經 API 送出文字 `"false"` 不會被當成開啟。
- 啟用指令不跟隨轉址，權杖不會被送到其他位址。格式不對的權杖在送出任何要求前就會被拒絕，也不會顯示在畫面上。Home Assistant 重啟期間最多等待 5 分鐘。檢查結果無法讀取時，同樣會移除這次加入的整合。

### 驗證 / Verification

- 兩版 Core（2026.12.2、2026.12.3）皆通過：離線整合情境（兩組）、全新帳號的 Chromium 驗收、隔離網路上的虛擬 IPP 印表機、重啟後讀回同一感測器、啟用指令的備份、狀態檢查與復原。
- 邊界：外部工具 17 筆只送出 16 筆，設定頁拒絕 17 筆並接受 16 筆，本機對話 129 筆只提議 128 筆。
- 在本機把 19 項修正逐一還原，新增的回歸測試每一項都會失敗。發布前複審補上的修正也驗證過：還原三支腳本或三處元件修正中的任何一項，對應的測試都會失敗。
- `main` 的必要檢查 `check` 現在包含兩版 Core 驗收、Lint 與型別檢查。任何一項失敗或未執行都不會通過。

### 本機量測 / Local measurements

| 量測 | 原始中位數 | 目前中位數 |
| --- | ---: | ---: |
| 512 筆模擬探索流程產生設定表單，31 次 | 13.946 ms | 7.035 ms |
| 側邊欄 App（Preview）：另一條連線停滯 250 ms 時的健康檢查，7 次 | 253.488 ms | 1.583 ms |
| 試演工具（Preview）：從同一份七檔投影收集 Git 內容，31 次 | 50.139 ms | 33.076 ms |

### 已知限制 / Known limitations

- 尚未在實體設備、住家網路或付費模型帳戶驗證。
- 若曾在 Home Assistant 原生畫面開啟某筆探索，之後裝置離線，該筆流程仍留在待設定清單，可能隨批次加入。設定項目若已建立但未載入，本機對話會列在「尚未載入」，設定頁列入需核對的筆數，Preview 外部工具回報在 `created_not_loaded`。加入前請先略過不要的探索，或加入後到「裝置與服務」移除。
- 本機對話代理只辨識常見的拒絕語句。沒有辨識出來的句子可能被當成新的加入要求，代理會重新提議。沒有明確回覆「確認加入」就不會加入任何裝置。
- 尚未選定開源授權，保留所有權利。
