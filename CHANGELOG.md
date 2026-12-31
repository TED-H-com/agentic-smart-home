# 版本紀錄 / Changelog

版本號對應探索整合的 `manifest.json` 與 GitHub Release。側邊欄 App 是獨立的 Preview，有自己的版本號。

Version numbers follow the discovery integration's `manifest.json` and the GitHub Release. The sidebar App is a separate Preview with its own version.

## 0.16.0 — 2026-12-31

### 從口語排程到七日回測

- 修正 HA 非同步載入期間可能誤報編輯成功的問題。等到實際載入的規則和已存設定一致才回報成功。
- 「每週一、三、五晚上六點半開玄關燈」可產生草稿。在對話中改時間、日期與星期，試算後再確認。套用用燈分析的建議時間會保留原先指定的日期。
- 試算列出重疊星期或單次日期。若重疊只涉及每週重複規則，可以先核對剩餘的星期，再重新試算。
- 草稿和已存規則可回測 24 小時或 7 天。查看全部事件統計和最近 12 筆原因，包含資料不足、已開燈和剛關燈。各分頁共用同一個歷史讀取限制。

### Spoken schedules and seven-day replay

- Verify the loaded and saved configuration before reporting success after an asynchronous HA automation reload.
- Use explicit weekday lists, Chinese clock expressions or AM and PM in local chat. Edit drafts before saving. Time suggestions keep the selected dates.
- Review specific overlapping days or dates. For recurring conflicts, try the remaining days without changing existing automations.
- Replay drafts and saved rules over 24 hours or seven days. Inspect totals and the latest twelve estimates. Concurrent tabs share a single history reader.

## 0.15.0 — 2026-12-31

### 平日開燈，週末換個時間

- 透過側邊欄本機對話安排開燈，或在表單自選星期。儲存前可檢查未來三次時刻、回測和重疊規則。逾時保留表單，同名燈需依 ID 選擇。原有每日規則和上一版還原格式沿用。
- 「昨晚玄關燈怎麼沒亮？」只查 HA 當地昨晚的紀錄。依當時儲存的設定與步驟說明哪個條件未成立。
- 「檢查燈光規則」列出需核對的規則，包括重疊、感測器和燈具異常、過期日期及外部變動。健檢本身不會操作裝置或修改排程。

### Choose when lights turn on

- Draft a rule in local chat, select days in the form, preview upcoming times and compare overlapping schedules before saving. Expiry preserves edits. Existing daily rules and the previous version remain readable.
- Filter by last night, yesterday or today in HA local time. Explain a failed condition from the saved run configuration when available.
- Check loaded light rules for shared triggers, device or sensor problems, elapsed dates and external edits. Review paused rules separately. All checks are read-only.

## 0.14.0 — 2026-12-30

### 在側邊欄直接問管家

- 開啟 **Agentic Home → 開始本機對話**。可以用按鈕列出裝置、掃描或查核狀態，也可以輸入「列出印表機」或「昨晚玄關燈怎麼沒亮？」。單台流程先比對編號與末碼，再選擇核准或取消。
- 對話固定交給這個整合的本機 Assist 代理。每個回覆只能用一次，綁定原管理員、連線和登入工作階段，90 秒失效。請勿輸入密碼或配對碼。外部模型仍須單獨核對。
- 在隔離的三版 Core 測試非管理員拒絕、逾時、換人與換連線、鍵盤取消和批准後的 IPP 回讀。延續 0.13.0 的安裝與還原、房間、燈光規則、試算和執行診斷。裝置、燈具和模型測試使用模擬資料。

### Local chat inside the HA sidebar

Open **Agentic Home → Start local chat**. Choose a device by number, check the suffix and approve or cancel. Ask about an existing light rule in the same panel. Only this integration’s local Assist agent handles the request. Single-use replies are bound to the requesting admin, connection and session for 90 seconds. Keep passwords and pairing codes out of chat.

The isolated Core and Chromium checks cover non-admin denial, expiry, replaced sessions, cancellation, duplicate replies and native driver readback from a simulated IPP printer. The previous release’s installer, rollback, rooms, native light rules, replay and diagnostic features remain available. Hardware pairing and external tools remain Preview.

## 0.13.0 — 2026-12-30

### 選一台裝置，完成第一條燈光規則

- 新增 HAOS 手動安裝工具，支援逐檔核對、重複安裝略過及還原前版。請先完整備份 HA。原有 ZIP 與終端機安裝方式仍可用。
- 管理員可在 Agentic Home 側邊欄或本機 Assist 只選一台，90 秒內確認。核對載入、裝置狀態與房間，無須長期授權整個類別。
- 在側邊欄試算日落、指定時間、單日或同房間感測器開燈，核對相關規則後再儲存。可選擇本機 24 小時回測與七天時段分析，支援暫停、繼續、修改、還原上一版和移除。可從側邊欄或 Assist 查看最近的執行證據。
- **Preview 行為變更**　即使早已開啟外部工具，`connect_home` 也只會提議。原管理員必須在側邊欄核對並批准。舊自動呼叫流程請改讀取 `pending_approval`。
- 512 筆模擬探索，同一次本機測試在 Core 2026.12.4 各取 21 次中位數。送出前核對單筆由 3.561 ms 降至 0.364 ms。數據不含裝置連線或網路時間。

### Choose a device and create a native light rule

The manual HAOS installer verifies files and can undo its last installation. Back up HA first. Choose a single device in Assist or the admin sidebar without a lasting grant. Check its room and reported state. Preview a light rule, optionally replay 24 hours or review seven days of recorded patterns, then save explicitly. Pause, resume, edit, restore one revision or remove. Ask Assist about the latest trace evidence.

**Preview migration** — `connect_home` now returns a proposal even for existing opt-ins. Read `pending_approval` and have the requesting administrator confirm in the sidebar within 90 seconds. Models cannot approve. Median pre-submit recheck for one identity among 512 simulated flows fell from 3.561 to 0.364 ms across 21 local samples on Core 2026.12.4. Device and network time are excluded.

Test scope includes isolated Core 2026.12.2, 2026.12.3 and 2026.12.4, Chromium, native IPP with an emulator, demo lights, simulated model calls and amd64 app containers. Physical pairing and the separate read-only status app remain Preview. This release does not claim Marketplace listing or hardware certification.

## 0.12.5 — 2026-12-29

### 新增 Core 2026.12.4 支援 / Core 2026.12.4 support

- Core 2026.12.4 現在可加入裝置。繼續支援 2026.12.2 與 2026.12.3。權限與確認流程不變。測試版及未列入清單的版本仍只開放盤點與核對。
- 發布檢查新增 2026.12.4 的離線整合與 Chromium 驗收，前端固定為 20261125.7。新增啟用指令的版本邊界測試。新版使用模擬設備驗證，實體 IPP 印表機的驗收紀錄來自 2026.12.3。

Device enrollment now supports Core 2026.12.4 alongside 2026.12.2 and 2026.12.3. Existing permissions and confirmation rules still apply. Prereleases and unlisted versions remain read-only.

The release gate adds offline and Chromium checks for Core 2026.12.4 with frontend 20261125.7. New CLI tests cover exact version matching. Tests on 2026.12.4 use simulated hardware. The physical IPP printer was tested on 2026.12.3.

## 0.12.4 — 2026-12-24

### Assist 文字對話 / Assist text chat

- 修正快速回覆可能在瀏覽器收到訂閱確認前結束的問題。原生聊天視窗雖會顯示答案，取消訂閱時卻可能出錯。對會合併訊息的 WebSocket 連線，本機代理在登記本次對話後讓出 10 毫秒，再核對管理員與最新要求。其他連線沒有這項等待。
- 瀏覽器驗收在全新 Core 建立測試管線，連續三次核對「先確認訂閱，再收到回答」。保留原來的 90 秒確認、逐筆授權核對及 Preview 邊界。

A fast reply could reach the native Assist chat before its subscription was ready, causing a JavaScript error when the browser tried to unsubscribe. For WebSockets that batch messages, the local agent now yields for 10 ms after claiming the turn and before checking access and supersession. The Chromium test creates a pipeline on a fresh Core and checks the subscription order on three consecutive answers. The 90-second confirmation, per-device checks and Preview scope are unchanged.

## 0.12.3 — 2026-12-24

### 本機對話與實機驗收 / Local Assist and hardware

- 「全部加入，OK 嗎？」、「直接全部加入就好了吧」改為說明規則。「掃描並全部加入？」、常見的完成狀態與範圍不明的要求不再產生提議。仍需在同一對話中於 90 秒內明確確認。
- Core 2026.12.3 實機測試先確認追問會撤銷原提議，再透過新提議加入一台 IPP 印表機，讀回一台關聯裝置及 10 個實體。已移除並撤權，沒有列印。另三類裝置僅通過模擬驗證。
- **Preview** 外部工具在隔離的 MCP 測試介面以付費模型驗證。掃描、加入兩筆模擬探索、再掃描，可加入數由 2 降到 0。配對引導與側邊欄 App 也維持 Preview。

Agreement questions now explain the safeguards. A question such as “Discover and add all?”, common completion reports and ambiguous scope changes no longer propose enrollment. Confirm explicitly within 90 seconds in the same conversation. On Core 2026.12.3 a follow-up question withdrew the proposal. A fresh, confirmed request added one physical IPP printer with 10 entities. The test removed the entry and grant without printing. The other three families were simulated. A paid model used an isolated MCP adapter to scan, add two simulated entries and rescan with zero ready. External tools, pairing guidance and the sidebar remain **Preview**.

### 驗證與相容性 / Verification and compatibility

- 本機比較 0.12.2 與 0.12.3，2,282 句去重測試語料每輪分類中位數為 483.8 → 471.3 毫秒（交替執行，暖機後各 9 輪）。與「不應提議」標註衝突的提議由 89 降到 28，漏提議維持 38。部分標註與產品規則不同，複合句仍可能誤判。請核對類別與筆數再確認。
- CI 使用固定 commit 的 Node 24 Actions，核對寫入清單、測試矩陣、Core 版本及前端套件。只在 Core 2026.12.2 與 2026.12.3 開放加入。其他版本可盤點及核對。

On 2,282 distinct local test phrases, median classification time per pass was 483.8 ms in 0.12.2 and 471.3 ms in 0.12.3 (nine alternating runs each after warm-up). Proposals conflicting with non-request labels dropped from 89 to 28. Missed proposals held at 38. Some labels differ from product rules. Mixed sentences can still be misread, so check counts and families. CI now pins Node 24 actions and checks the allowlists, test matrices, Core versions and frontend dependencies. Only Core 2026.12.2 and 2026.12.3 allow adding devices. Other versions retain scanning and verification.

## 0.12.2 — 2026-12-23

修正 0.12.1 記載的三項已知限制。擔心或詢問要不要、怎麼加入的句子不再產生提議，改為說明加入規則。否定的是做法而不是加入本身的要求（例如「不要一台一台加，全部加入」、「我不會手動設定，幫我全部加入」）不再被取消。Preview 外部工具 `scan_home` 以獨立欄位回報開啟過的探索。本機對話代理改為只在單純的加入要求時提議。

Fixes the three known limitations of 0.12.1. Worry and questions about whether or how to add no longer propose; they get the rules for adding. A request whose negation is about the way rather than about adding (“don’t add them one by one, add them all”, “I can’t set them up by hand, so add them all”) is no longer cancelled. The Preview tool `scan_home` reports opened discoveries in a field of its own. The local agent now proposes only for a plain request.

### 這一版修正的行為 / Fixed in this release

- 本機對話代理只在單純的加入要求時提議：要加入全部或已授權的裝置，其他字只有客氣話、語助詞，或「直接」、「一次」、「不要一台一台加」這類說法。其他句子都不會提議。拒絕、禁止與延後說法，以及要先考慮或自己動手的說法（「先不管了」、「讓我考慮一下」、「我會自己加」），會取消，相反的要求只得到操作說明。說已經加入了（「我已經全部加入了」）、只打「全部加入？」、「全部加入嗎？」或「全部加入對不對」反問，或沒有說全部（「加入裝置」、“add my device”），也只得到操作說明。句子還提到房間、裝置類型、數量、時間、條件、其他人或其他事情，或用了代理不認得的說法，也只得到操作說明，因為對話一次只能加入全部已授權的裝置。0.12.1 會提議的「停車場的裝置全部加入」、「全部加入好嗎？」、「我已經全部加入了」、“add all devices to my dashboard” 這類句子，現在改得到操作說明。
- 擔心或詢問要不要、怎麼加入（例如「全部加入太危險了」、「我該全部加入嗎？」、「要不要全部加入」、“should I add all devices?”）會得到加入規則的說明：只處理已授權類別中不需要帳號密碼的裝置，先說明筆數與類別，90 秒內回覆「確認加入」才開始，回覆「取消」或不回覆就不會加入，也可以先說「掃描家裡的設備」。在支援範圍外的 Core 上，說明後面會加上不開放加入的提示。
- 否定的是做法時（一台一台、手動、再問一次、不只某一台、不知道怎麼設定），其他子句仍算加入要求。否定和「全部加入」在同一個子句時仍會取消（例如「別自己把所有裝置加進來」、“don’t connect everything manually”），中間沒有標點時也一樣。「別自己…」、「不要自己…」是叫代理不要自己動手，會取消。
- Preview 外部工具 `scan_home` 新增 `opened` 欄位，回報 `manual` 之中屬於已授權類別、曾在 Home Assistant 開啟過、須手動完成的筆數，工具說明也提到這個欄位。其他欄位不變。

### 驗證 / Verification

- 單元測試新增擔心與詢問、否定做法的要求、拒絕的近似說法，以及五輪對抗測試找到的例句；0.12.1 的分類器在這些測試中有 329 項不通過。五輪對抗測試共約 5,700 句中英文（含簡體、台灣口語與中英夾雜），涵蓋拒絕、延後、排除、相反要求、故事、狀態、引用、對其他助理說話、自己動手、先核准、反問與限定範圍的要求。仍會得到提議的非加入要求只剩下已知限制所列的說法。
- 兩版 Core（2026.12.2、2026.12.3）的離線整合情境新增並通過：擔心與詢問只得到說明，不留下提議；否定做法的要求（「我不會手動設定，幫我全部加入」、“why not add them all”）得到提議，取消後不寫入任何裝置；開啟過的探索讓 `scan_home` 的 `opened` 加一；在不支援的 Core 上，說明後面加上不開放加入的提示。
- 住家網路上的測試機（Core 2026.11.1，不在支援範圍內）以文件的離線安裝指令安裝這一版，對話代理、Assist 管線、Preview 外部工具、診斷資料與中英文設定頁都檢查通過，沒有加入任何裝置。

### 已知限制 / Known limitations

- 尚未在實體設備上加入裝置，也尚未在付費模型帳戶驗證。住家網路上的測試機只做了唯讀驗收。
- 帶有房間、裝置類型、數量或其他內容的加入要求、只打「全部加入？」或「全部加入嗎？」的反問，以及代理不認得的說法，只會得到操作說明，請改說「全部加入」。否定做法的要求若沒有標點（例如語音輸入），整句會取消，請在否定和「全部加入」之間加逗號。
- 「全部加入，OK 嗎？」、「直接全部加入就好了吧」這類建議式問句仍會得到提議。少數先說狀態再提出要求的句子（例如「剛才找到的都能加入，那就幫我先把新的加進來」）和描述狀態的句子（例如「剛剛掃到的裝置都自動連到 HA 囉」）也可能得到提議。沒有明確回覆「確認加入」就不會加入任何裝置。
- 尚未選定開源授權，保留所有權利。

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
