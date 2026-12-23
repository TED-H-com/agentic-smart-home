# 版本紀錄 / Changelog

版本號對應探索整合的 `manifest.json` 與 GitHub Release。側邊欄 App 是獨立的 Preview，有自己的版本號。

Version numbers follow the discovery integration's `manifest.json` and the GitHub Release. The sidebar App is a separate Preview with its own version.

## 0.12.1 — 2026-12-23

修正 0.12.0 記載的兩項已知限制：常見的拒絕與相反的要求不再被當成新的加入要求，曾開啟過的探索不再自動加入。在支援範圍外的 Core 上，對話回覆與整合設定頁會說明為什麼不加入裝置。安裝指令改為在重新啟動前，移除 `custom_components` 資料夾本身與本整合資料夾的群組與其他使用者寫入權限。

Fixes the two known limitations of 0.12.0. Common refusals and the opposite request are no longer read as a new request to add, and a discovery that was already opened is no longer added automatically. On a Core outside the supported set, the replies and the integration settings say why nothing is added. The install line now removes group and other write permission from the `custom_components` folder itself and from this integration’s folder.

### 這一版修正的行為 / Fixed in this release

- 本機對話代理把常見的拒絕、禁止與延後說法（例如「禁止全部加入」、「不允許全部加入」、「晚點再說」、「明天再全部加入」、“forbid adding all devices”）當成取消，不會產生新的提議。「能不能幫我全部加入」、「可不可以加入所有裝置」這類問法仍是加入要求。相反的要求（例如「清除」、「重設」、「停用」、“clear”、“reset”、“uninstall”）和「要不要全部加入」、「是否要全部加入」這類詢問只會得到操作說明。只有提到加入、連接、安裝或配對等字眼的句子才會產生提議。夾在中文句子裡的英文字詞（例如「請add approved devices」）也能辨識。分類器仍在本機執行，沒有新增相依套件。
- 曾在 Home Assistant 開啟過的探索不會自動加入。Core 會把開啟過的探索留在待設定清單，裝置離線後也一樣，而 IPP 不聯繫印表機就會建立設定項目。本機對話、設定頁與 Preview 外部工具都不會送出這類流程，而是計入手動處理的筆數。本機對話在掃描與要求「全部加入」時的回覆會列出已授權類別中這類探索的筆數，請管理員到「設定 → 裝置與服務」完成。提議之後才被開啟的探索，確認時不會送出，計入「需核對」。批次結束時，尚未送出的裝置若已被開啟、被取代或已消失，同樣計入「需核對」，不算「尚未送出」。因授權改變或重新載入而停止的批次，回報方式不變。
- 在 Core 2026.12.2 與 2026.12.3 以外的版本，「全部加入」與「掃描並全部加入」會回覆這個版本不開放加入裝置，並列出開放的版本。掃描回覆保留原本的統計與提示，最後加上同樣的說明。整合設定頁以紅色提示說明，文字跟隨使用者的介面語言。整合內支援的版本只定義在一處，每次判斷時讀取目前的 Core 版本。在支援的版本上，回覆與設定頁不變。
- 安裝指令在重新啟動 Core 前執行 `chmod go-w /config/custom_components` 與 `chmod -R go-w /config/custom_components/agentic_discovery`，移除 HAOS 終端機的 BusyBox `unzip` 留下的群組與其他使用者寫入權限。其他整合的資料夾不變。啟用指令印出的安裝指令也一樣。README 與手冊補上無法從 GitHub 下載時的離線安裝指令，以及手動解壓時同樣要執行的 `chmod`。

### 驗證 / Verification

- 兩版 Core（2026.12.2、2026.12.3）的離線整合情境新增三組並通過：有提議時，拒絕（「禁止全部加入」）與相反要求不留下提議，也不寫入任何裝置；開啟後裝置消失的 IPP 探索不寫入、計入手動處理並告知管理員，未開啟的探索仍可加入；把 Core 版本改成不支援的 2026.11.1 時，中英文回覆與兩種語言的設定頁提示都說明不開放加入。
- 單元測試新增中英文的拒絕、延後、相反要求、「能不能」問法與「要不要」詢問的分類案例，也涵蓋發布前審查提出的例句。
- 在本機逐一還原各項修正與版本說明，對應的單元測試或整合情境都會失敗。
- 發布前在一台接上住家網路的 Home Assistant OS 18.4 測試機（Core 2026.11.1）從 0.12.0 升級到這一版：先建立完整備份，再用離線安裝指令安裝。唯讀驗收包含中英文 27 句對話回覆、Assist 管線 5 句、英文與繁體中文介面的整合設定頁（版本提示跟隨介面語言）、Assist 對話框、診斷資料（只有統計）與 MCP 工具清單（只提供唯讀的 `scan_home`）。這個 Core 版本不在支援範圍內，所以沒有加入任何裝置。網路上的 IPP 印表機只計為未授權的探索。
- 同一台測試機安裝 0.12.0 時發現的四個問題都在這一版處理：網路擋住 GitHub 檔案下載伺服器時改用離線安裝、BusyBox `unzip` 留下的資料夾權限、不支援的 Core 沒有說明原因，以及「禁止全部加入」被當成加入要求。

### 已知限制 / Known limitations

- 尚未在實體設備上加入裝置，也尚未在付費模型帳戶驗證。住家網路上的測試機只做了唯讀驗收。
- 沒有否定字眼卻提到加入的句子（例如「全部加入太危險了」、「我該全部加入嗎？」、“should I add all devices?”）仍可能得到新的提議。沒有明確回覆「確認加入」就不會加入任何裝置。
- 含有其他否定字眼的加入要求（例如「我不會手動設定，幫我全部加入」、“why not add them all”）會被當成取消，請換個說法再要求一次。
- Preview 外部工具 `scan_home` 把開啟過的探索計入 `manual`，沒有另外的欄位。
- 尚未選定開源授權，保留所有權利。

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
