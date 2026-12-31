# Agentic Home Discovery 安裝、授權與復原手冊

適用 v0.16.0。這個 Core 自訂整合與內建的 **Agentic Home** 對話代理是正式功能。外部 AI 模型工具、配對引導與側邊欄 App 是 **Preview**：已通過模擬測試，尚未在實體設備驗證。下列步驟使用管理員帳號。

加入裝置僅在 Home Assistant Core 2026.12.2、2026.12.3 與 2026.12.4 啟用。其他版本若能載入此整合，仍可盤點與核對，但不會提交裝置加入流程，對話回覆與整合設定頁會說明這一點。

## 安裝與盤點

### 不用終端機的安裝方式

先做 HA 完整備份。在 HAOS 的「設定 → Apps → 安裝 App」開啟右上選單的儲存庫，加入 `https://github.com/TED-H-com/agentic-smart-home`。安裝 **Agentic Home Installer**，執行 `check` 後看紀錄。將動作改為 `install`、儲存並啟動，成功後重啟 HA。到「裝置與服務 → 新增整合」選 Agentic Home Discovery，先留空類別。重新整理側邊欄開啟 **Agentic Home**。工具需讀寫 HA 設定目錄，手動啟動後自行停止。[還原與限制](../agentic_installer/DOCS.md)。「Agentic Smart Home (Preview)」是另一個唯讀 App。

### 從選一台到查看第一次執行

直接在 **Agentic Home → 開始本機對話** 按「列出裝置」，選一個編號，核對末碼後按「核准以上裝置」或「取消要求」。支援鍵盤送出。對話固定使用本整合的本機代理，無須切換預設助理。畫面保留最近六輪文字，離開即清空畫面。HA 本身的對話與記錄設定仍適用。重新載入、換連線或逾時，請重新列出裝置。請勿輸入密碼或配對碼。

1. 在側邊欄核對名稱與末碼，或在本機 Assist 說「列出裝置」「列出印表機」或「列出 WLED」。對照標籤說「選第1台」，在同一對話 90 秒內「確認加入」或「取消」。清單最多唸八台。無法唯一辨認時，請到 HA 原生介面核對，不要猜。
2. 查看已連結裝置與最新狀態，指定房間後看回讀結果。調整房間可能影響既有自動化。選一盞有裝置識別碼、在線的燈，設定日落、每日時間、單一日期或同房間動作感測器。HA 需啟用自動化並能在原生介面管理規則。
3. 先試算。連續關閉至少 60 秒才會開燈，不自動關燈。可自願讀取所選設備的本機 24 小時或 7 天紀錄或分析燈具七天的開燈時段。後者需在至少三個不同日期落於同一個 15 分鐘區間且沒有並列，可能含自動操作。回測不推演連鎖反應。查看直接引用這盞燈的規則，動態目標可能漏列。
4. **儲存並在 HA 啟用**後，符合條件就會真的開燈。可暫停、繼續、編輯、試算上一版後還原，或移除本工具建立的規則。遇到外部編輯請使用原生編輯器。移除規則或還原檔案不會逆轉實體動作。
5. 在側邊欄選規則，或問「昨晚玄關燈怎麼沒亮？」「檢查規則 automation.entry」。燈名需唯一。最多列出三條直接相關規則，每條列最近五筆可用紀錄，請核對時間。沒有保存的紀錄時不推斷原因。流程結束仍要檢查燈具回報。

### 從一句話到每週排程

1. 在 **開始本機對話 → 安排開燈** 選燈，輸入「每週一、三、五晚上六點半開玄關燈」「週末日落開玄關燈」或「明天 09:00 開 light.entry」。換成家中實際名稱或 ID。同名時請核對 ID。單次排程需固定時刻。獨立 Assist 會提示如何操作，試算和儲存請用側邊欄。
2. 按 **修改草稿** 可調整時間、日期與星期，再次試算。取消修改可返回對話。平日為週一到五，含國定假日。試算依 HA 當地時間列出未來 22 天內最多三次預計時間，單次則顯示指定日期。感測器無法預報。超過 90 秒需重新試算。存檔後會比對 HA 已儲存和實際載入的設定，兩者一致且規則已啟用才回報成功。若未能確認，請先到原生自動化頁查看，避免重送。
3. 若相同燈具的觸發條件重疊，先看重疊的是星期幾或哪個單次日期。只有週期規則撞期且還有其他可用日期時，才會提供 **核對未重疊的日期**。核對新草稿並重新試算，原規則維持不變。
4. 在草稿或已存規則按 **回測 24 小時** 或 **回測 7 天**。依選定燈具和觸發來源在 HA 的本機紀錄估算，包含暫停規則。會統計全部符合排程的事件，列出最近 12 筆時間和原因。燈已亮或關閉未滿 60 秒就略過，缺資料標為未知。日期在未來時沒有過去事件可比對。回測不會開燈。要看實際執行，請開啟執行紀錄。
5. 點 **檢查燈光規則** 或在本機詢問同一句。健檢只讀取已載入的管家規則，將暫停項分開，標出排程重疊、燈具身分不符、感測器或房間異常與已過期的單次規則。點 **查看規則** 核對。外部修改過的規則請開啟 HA 編輯器。健檢不會自動修復或暫停規則。
6. 在執行紀錄選「昨晚」，範圍是 HA 當地時間昨天 18:00 起到今天 06:00 前。先篩時段再取最近五筆。只有保留了當次管家設定和失敗步驟時，才會指出是哪個條件擋下動作。沒有紀錄不代表沒有執行。

### 終端機與離線安裝

1. 在 Home Assistant 的終端機（Terminal & SSH App）執行下方指令，或手動下載 [agentic-discovery.zip](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.16.0/agentic-discovery.zip) 解壓到 HA 設定目錄。確認有 `/config/custom_components/agentic_discovery/manifest.json`，再重新啟動 Core。若在 HA 終端機用 `unzip` 解壓，重新啟動前請同樣執行下方指令中的兩個 `chmod`。升級時重跑同一行即可。
2. 在「設定 → 裝置與服務 → 新增整合」搜尋 **Agentic Home Discovery**。類別先留空。也可以改用下一節的一行啟用指令。
3. 在語音助理設定中選擇 **Agentic Home** 作為對話代理。用 Assist 輸入「掃描家裡的設備」。內建中英文意圖分類在本機執行，文字操作無需外部模型或付費金鑰。
4. 啟用 HA 的 Zeroconf 後，可要求「重新探索」。它用共用 mDNS 服務查詢 2 秒，每 30 秒可要求一次。回覆只反映當下已收到的結果。不同網段、睡眠中或尚未進入配對模式的裝置可能無法被發現。

```sh
cd /tmp && curl -fsSL -O https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.16.0/agentic-discovery.zip -O https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.16.0/SHA256SUMS && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && chmod go-w /config/custom_components && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart
```

這一行會移除 `custom_components` 資料夾本身與 `agentic_discovery` 資料夾的群組與其他使用者寫入權限：HAOS 終端機的 BusyBox `unzip` 會把解出的資料夾設成所有人可寫。其他整合的資料夾不變。

若 Home Assistant 無法從 GitHub 下載（例如網路只擋住 GitHub 的檔案下載伺服器），請在另一台電腦下載 [agentic-discovery.zip](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.16.0/agentic-discovery.zip) 與 [SHA256SUMS](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.16.0/SHA256SUMS)，用 Samba share App 放到 `/share`，再在終端機貼上這一行：

```sh
cd /share && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && chmod go-w /config/custom_components && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart
```

`SHA256SUMS` 與安裝檔來自同一個 Release，用來確認下載完整。安裝檔由標籤所在的 commit 產生，ZIP 註解就是那個 commit。封裝指令固定時區、換行轉換與大檔門檻，這些設定不同的電腦仍會從同一個 commit 重建出相同的位元組，可以自己重建比對：

```sh
git checkout v0.16.0
scripts/package-discovery.sh v0.16.0 | sha256sum
```

## 用一行指令啟用

適合想先備份、再由指令完成加入與檢查的情況。在任何能連到 Home Assistant 的電腦取得這個專案：

```sh
cp .env.example .env    # 填入 HA_URL 與管理員的長效存取權杖 HA_TOKEN
python3 scripts/enable-discovery.py
```

長效存取權杖在 Home Assistant 的「個人資料 → 安全性」建立。指令依序執行：

1. 確認權杖有效、Core 正在執行、整合檔案已安裝。檔案還沒安裝時，會印出安裝指令（下載最新的 Release）後停止。
2. 建立備份並等候完成。HAOS 由 Supervisor 建立完整備份，其他安裝方式使用 Home Assistant 的備份服務。
3. 以未授權任何類別的狀態加入整合。這時無法加入任何裝置。
4. 唯讀檢查：整合已載入、沒有任何授權、本機助理能回答「scan home」。檢查失敗會移除剛加入的整合。

指令不會重新啟動或升級 Core，不會授權類別，也不會更動其他整合。`.env` 已被 Git 忽略，請勿提交或分享。

| 指令 | 作用 |
| --- | --- |
| `python3 scripts/enable-discovery.py` | 備份、加入、檢查。已加入時不重複備份，只做檢查。 |
| `python3 scripts/enable-discovery.py --status` | 唯讀檢查並列出目前的授權與統計。 |
| `python3 scripts/enable-discovery.py --rollback` | 移除整合。經由它加入的裝置屬於各自的整合，不會被移除。 |

## 選擇如何加入

僅在可信網路勾選類別。支援免憑證確認的 IPP、WLED、Shelly、Yeelight 流程。勾選後也涵蓋日後出現的同類陌生裝置。

| 入口 | 狀態 | 操作 | 一次可送出 |
| --- | --- | --- | --- |
| 原生整合設定 | 正式 | 儲存類別後重新開啟。核對裝置識別碼末六碼，再勾選裝置。重新探索須單獨送出。 | 16 筆 |
| 側邊欄或 Assist 選一台 | 正式 | 不授權整類，90 秒有效。 | 1 筆 |
| 內建 Assist | 正式 | 「全部加入」使用現有清單。「掃描並全部加入」會先重新探索，受 30 秒間隔限制。核對數量和類別後，在同一對話 90 秒內回覆「確認加入」或「取消」。 | 128 筆 |
| 外部 AI 模型 | Preview | 在代理的工具設定啟用「Agentic Home Discovery (Preview)」。`scan_home` 回傳統計，`opened` 是已授權類別中曾在 HA 開啟過、須手動完成的探索筆數。`connect_home` 須另外在整合設定開啟「Preview：允許外部 AI 模型提議加入裝置」，並且已授權至少一個類別、Core 為 2026.12.2、2026.12.3 或 2026.12.4 才會提供。不接受參數，只回報提議筆數。原管理員須在側邊欄核對，90 秒內批准才會送出。 | 16 筆 |

內建代理只處理提議當下列出的裝置。提議之後才出現的裝置需要另一個要求。系統在每次提交前重新核對類別授權、提出要求的管理員、工作階段、裝置身分和設定步驟。

下列情況會讓提議或尚未送出的裝置停止：

- 回覆不是明確的「確認加入」。問句、拒絕、相反的要求都會撤回提議。拒絕、禁止與延後說法（例如「不要」、「禁止全部加入」、「晚點再說」、「先不管了」、「讓我考慮一下」），以及要自己動手的說法（「我會自己加」），會取消。相反的要求（清除、重設、停用等）只會得到操作說明。擔心，或詢問要不要、怎麼加入，會得到加入規則的說明。只有單純的加入要求會產生新的提議：要加入全部或已授權的裝置，其他字只有客氣話、語助詞，或「直接」、「一次」、「不要一台一台加」這類說法。否定做法的部分要用逗號或句號和加入要求隔開，沒有標點時（例如語音輸入）整句會取消。「能不能」、「可不可以」這類問法也算。句子還提到房間、裝置類型、數量、時間、條件、其他人或其他事情，或用了代理不認得的說法，只會得到操作說明。說已經加入了（「我已經全部加入了」）、只打「全部加入？」、「全部加入嗎？」或「全部加入對不對」反問，或沒有說全部（「加入裝置」），也一樣。「全部加入，OK 嗎？」與「直接全部加入就好了吧」會得到規則說明。混合多個要求或描述狀態的句子仍可能誤判，請核對提議範圍。沒有明確回覆「確認加入」就不會加入任何裝置。
- 其他助理在同一段對話回覆。
- 超過 90 秒。
- 清空類別、關閉外部工具開關、關閉設定對話框，或重新載入整合。
- 提出要求的管理員被停用，或送出要求的登入（瀏覽器、App 或存取權杖）被登出或撤銷。

已送交 Core 的作業仍可完成。清空類別不會移除既有裝置。

## 從偵測到核對

以一台 IPP 印表機為例。未授權時，設定頁與「掃描家裡的設備」會顯示「IPP × 1」。這是待設定流程的數量，可能有重複公告。確認來源可信任後，勾選 IPP 並儲存。向 Agentic Home 說「全部加入」，確認只有預期的類別及筆數，再說「確認加入」。也可以重開設定，只選擇這台印表機。

如有兩筆相同類別與識別碼的公告（大小寫不同也視為相同），請先在 HA 核對。若確認前裝置消失或步驟改變，回覆會將它計入「需核對」。同一對話中途取消時，尚未完成的探索不會重新提出加入要求。曾在 Home Assistant 開啟過的探索不會自動加入：Core 會把它留在待設定清單，裝置離線後也一樣，而 IPP 不聯繫印表機就會建立設定項目。本機對話、設定頁與 Preview 外部工具都不會送出這類流程，而是計入手動處理的筆數。本機對話會列出已授權類別中這類探索的筆數，請在「裝置與服務」完成或略過。提議之後才被開啟的探索，確認時不會送出，計入「需核對」。

## 查核與復原

- 在整合選單下載診斷檔。管理員可在 `data` 查看 `approved_families`、`external_tools`（外部模型目前是否可以提議加入裝置）、`mdns_available`、`setup_in_progress`、`discovery.unapproved` 和 `verification`。此整合只提供類別、統計與運作狀態，不含裝置名稱或識別碼。HA 的外層檔案另含系統資訊。分享前請先檢查內容。
- 要求「驗證設定」可查看四個支援類別與 Zigbee（ZHA）、Matter、藍牙整合中已載入與未載入的設定筆數，以及關聯的啟用裝置數（含子裝置）。登錄資料不能證明實機在線。請到裝置頁核對。
- 每筆最多等候 15 秒，整批共用 30 秒。先檢查回覆中「結果不確定」與「尚未載入」的筆數，確認實際狀態後再處理「尚未送出」的部分。設定頁只顯示已載入的筆數與其餘需核對的筆數。Preview 工具只回傳提議，請到側邊欄核對。結果未知的流程在同次整合載入期間不會自動重送。逾時後才成功的設定會自動解除這項保護。
- 若要停用，先清空授權並關閉外部工具開關，從代理移除工具，再從「裝置與服務」移除此整合，或執行 `scripts/enable-discovery.py --rollback`。要完全移除檔案，刪除 `/config/custom_components/agentic_discovery` 後重新啟動 Core。已加入的其他整合需分別管理。

### 已知限制

- 0.12.4 加入 Assist 文字對話的訂閱順序測試。0.12.3 在 Home Assistant OS 18.4 測試機（Core 2026.12.3）上，透過本機 Assist 加入了一台實體 IPP 印表機。核對一台關聯裝置與 10 個實體後，已移除測試項目並撤銷授權，沒有列印。WLED、Shelly、Yeelight 只用模擬設備驗證。外部模型透過隔離的 MCP 測試介面呼叫 Core 工具，使用的是模擬探索資料。
- 本機對話代理只在單純的加入要求時提議。帶有房間、裝置類型、數量或其他內容的要求、只打「全部加入？」、「全部加入嗎？」或「全部加入對不對」的反問，以及代理不認得的說法，只會得到操作說明，請改說「全部加入」。「全部加入，OK 嗎？」與「直接全部加入就好了吧」會得到規則說明。混合多個要求或描述狀態的句子仍可能誤判，請核對提議範圍。可辨識「不要一台一台加全部加入」「我不會手動設定幫我全部加入」兩類無標點說法。

### Preview：配對引導

「配對 Matter」、「配對 Zigbee」和「配對藍牙」會提供依目前狀態調整的指引，回覆會標示 Preview。可從整合設定進到原生配對介面。請只在 HA 的配對畫面掃描 QR 碼或輸入密碼。

## English quick start

#### Install from the HAOS Apps screen

Back up HA. In Settings → Apps → Install app, open Repositories and add `https://github.com/TED-H-com/agentic-smart-home`. Install **Agentic Home Installer**. Start with `check`, read the log, save `install` and start again. Restart HA after success. In Devices & services add Agentic Home Discovery with no families selected. Refresh the sidebar and open **Agentic Home**. The manual installer needs read/write access to HA configuration. [Rollback instructions](../agentic_installer/DOCS.md). The read-only status App is separate.

#### First light rule

In **Agentic Home → Start local chat**, click List devices, select a number and check the suffix. Approve or cancel in place, or use the keyboard. Only this integration’s local agent handles these turns. The panel shows up to six turns and clears the display when you leave. HA’s own log and conversation settings still apply. Start again after a reload, reconnection or timeout. Keep passwords and pairing codes out of chat.

1. Check the device label in the sidebar or say “list devices”, “list printers” or “list WLED” in local Assist. Of up to eight spoken options, “choose 1” selects one. Reply “confirm add” or “cancel” in the same conversation within 90 seconds. If ambiguous, check HA directly.
2. Check the reported state and verify the assigned room. Changing a room can affect other rules. Choose a registered, online light. Preview sunset, daily time, one date or a motion sensor in that area. Native, editable Automations must be available.
3. The rule turns on a light only after at least 60 seconds off and never turns it off. Check direct references. Dynamic targets may be missed. Opt into a local 24-hour or seven-day replay for selected entities or a seven-day analysis for this light. Suggestions require a unique leading quarter-hour with off-to-on changes on at least three different dates. They may include automation activity.
4. **Save and enable in HA** allows real actions when conditions match. Pause, resume, edit, restore the previous version or remove a managed rule. Use the native editor for externally edited rules. Removing rules or restoring files cannot undo physical changes.
5. Ask “why didn't light.entry turn on?” or “explain automation.entry”. An exact light name or ID returns up to three direct references and up to five recent runs per rule. Check timestamps and the device response. Missing traces cannot establish a cause.

#### From a sentence to a weekly schedule

1. Open **Start local chat → Plan a light rule**. Try “Turn on light.entry at 6:30 pm every Monday and Friday”, “Turn on light.entry at sunset on weekends” or “Turn on light.entry at 09:00 tomorrow”. Use an actual name or ID and check IDs for namesakes. One-off dates require a fixed time. Standalone Assist gives guidance. Use the sidebar to preview and save.
2. Choose **Edit draft** to change the time, date or days. Cancel edits to return to the conversation. Weekdays include public holidays from Monday through Friday. Preview lists up to three times over 22 days in HA local time or the selected one-off date. Sensor activity cannot be forecast. Preview again after 90 seconds. After saving, the sidebar checks that the stored and loaded configurations match and the rule is enabled. If the result is uncertain, check Automations before retrying.
3. Check warnings for the exact shared weekdays or one-off date. **Review remaining days** opens a smaller draft only when all conflicts repeat weekly and there are days left. Preview it before saving. Existing rules stay intact.
4. Choose **Replay 24 hours** or **Replay 7 days** on a draft or saved rule, including paused rules. HA uses local history for the selected light and trigger. See totals for all matching events and reasons for the latest twelve. An already lit or recently switched off light would be skipped. Missing observations are unknown. Future one-time dates have no historical events. Replay never switches on a light. See run history for actual activity.
5. Open **Check light rules** or ask the local agent the same question. This read-only check covers loaded Agentic Home rules. It separates paused rules and flags overlapping days for the same light and trigger, changed lights, sensor or area problems and expired dates. Choose **Inspect rule** to review. Use the HA editor for external changes. The check never pauses or repairs rules.
6. Ask “Why didn't light.entry turn on last night?” or select **Last night** in run history. HA local time covers yesterday at 18:00 up to, but excluding, 06:00 today. The newest five retained runs in that period are eligible. A specific guard is named only when the saved configuration and step support it. Missing history cannot prove that nothing ran.

#### Terminal or offline installation

Version 0.12.4 adds a browser check for Assist text subscription order. On a Home Assistant OS 18.4 test system running Core 2026.12.3, the 0.12.3 local agent added a physical IPP printer. We verified one linked device and 10 entities, removed the test entry and revoked the grant. Nothing was printed. WLED, Shelly and Yeelight were simulated. An external model called Core tools through an isolated MCP test adapter with synthetic discoveries.


v0.16.0. The integration and its local **Agentic Home** agent are released. External AI model tools, pairing guidance and the sidebar App are **Preview**: they passed simulated tests and are not yet verified on physical devices. Adding devices is enabled only on Core 2026.12.2, 2026.12.3 and 2026.12.4. On other versions the replies and the integration settings say so.

Paste the install line above into the Home Assistant terminal. Its two `chmod` commands remove the group and other write permission that BusyBox `unzip` on HAOS leaves on the extracted folders. Other integrations’ folders stay as they are. To install by hand, extract the ZIP into the HA configuration directory, run the same two `chmod` commands if you used `unzip` in the HA terminal, and restart Core. If Home Assistant cannot download from GitHub, download [agentic-discovery.zip](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.16.0/agentic-discovery.zip) and [SHA256SUMS](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.16.0/SHA256SUMS) on another computer, copy both to `/share` with the Samba share App and run the `cd /share` line above. Add **Agentic Home Discovery** in Settings → Devices & services with no families selected, or run `python3 scripts/enable-discovery.py` after filling in `.env`. It makes a backup, adds the integration with nothing approved, runs a read-only check and, if the check fails, tries to remove the entry it added and reports whether that worked. Choose **Agentic Home** as the conversation agent in your assistant. The local English and Chinese classifier needs no model key.

As an administrator, try “scan home” for current counts or “refresh discovery” for a two-second Zeroconf request. Refreshes share one 30-second cooldown, which also applies to “discover and add all”. Right after a refresh, say “add approved devices” instead. On a trusted network, enable IPP, WLED, Shelly or Yeelight. This grants access to matching future discoveries, including unknown devices.

Check the count and families, then reply “confirm add” or “cancel” in the same thread within 90 seconds. Only the proposed targets qualify, up to 128. A question, a refusal, the opposite request or another assistant answering in the thread withdraws the proposal. Refusals, prohibitions and deferrals (for example “don’t”, “forbid adding all devices”, “later”) cancel, and so does saying you will do it yourself. The opposite request (clear, reset, disable and so on) gets help. Worry or a question about whether or how to add gets the rules. Only a plain request proposes again: adding all or the approved devices, with nothing else but polite words or phrases such as “now”, “at once” or “not one by one”. Keep a comma or full stop between a negated way and the request: without one, as voice input often gives, the whole sentence cancels. Chinese questions such as 能不能 (“can you”) count as requests too. A sentence that also names a room, a device type, a number, a time, a condition, another person or something else, or uses wording the agent does not know, gets help. So does a statement that the devices are already added, a bare question asked back such as “add all devices?” or 「全部加入嗎？」, or a request that does not say all, such as “add my device”. “Add them all, OK?” and 「全部加入，OK 嗎？」 explain the rules. Mixed requests and status reports can still be misread. Check the proposed scope. Nothing is added without a clear “confirm add”. To pick up to 16 individual devices, reopen the integration settings after saving permissions.

Each setup gets at most 15 seconds within a 30-second batch wait. Before each device the integration rechecks the grant and the administrator. When the request arrives over a signed-in connection (browser, app or access token), that sign-in must not have been revoked. Clearing permissions, closing the settings dialog or reloading the integration stops devices that were not submitted yet and leaves existing entries in place. Submitted work can still finish. Check uncertain results in Devices & services before continuing. “Verify setup” checks registry counts. Confirm connectivity on the device page.

Preview: the tool API “Agentic Home Discovery (Preview)” gives external agents `scan_home` counts, including `opened` for discoveries in approved families that someone already opened in Home Assistant, which must be finished by hand. `connect_home` appears only when “Preview: let external AI models propose devices” is on, at least one family is approved and Core is 2026.12.2, 2026.12.3 or 2026.12.4. It takes no arguments and proposes up to 16 eligible entries. Only the requesting administrator can approve in the sidebar within 90 seconds. The tool returns pending_approval. Review the actual result in HA. Use “pair Matter”, “pair Zigbee” or “pair Bluetooth” for native setup guidance. Keep pairing codes out of chat.

If a scan shows “IPP × 1” under unapproved families, review the source before granting IPP. Check the count again after saving. Conflicting identifiers block automatic setup. If a discovery disappears, Assist counts it for manual review. An administrator can download diagnostics from the integration menu. Compare `data.discovery.unapproved` with `data.verification.loaded` and `data.verification.linked`. Inspect HA’s system metadata before sharing the file. A discovery that someone opened in Home Assistant is never added automatically. Core keeps it pending even after its device goes offline, and IPP would create the entry without contacting the printer. The local agent, the settings dialog and the Preview tool count it as manual, and the local agent says how many approved discoveries are in this state. Finish or ignore them in Devices & services. A discovery opened after a proposal is not submitted on confirmation and is counted for manual review.

## 離線驗證與瀏覽器驗收

在 Linux 測試機準備 Docker、Git、unzip 和測試用 Python 環境。先下載官方 Core 映像、Playwright 與 Chromium。瀏覽器驗收會建立一次性的內部 Docker 網路和合成帳號，不對外發布連接埠。封裝與瀏覽器驗收使用已提交的整合內容，整合目錄有未提交的修改時，封裝指令會拒絕執行。下面的離線指令直接掛載工作目錄，會包含尚未提交的修改。

```sh
python3 -m venv /tmp/discovery-browser
/tmp/discovery-browser/bin/pip install playwright==1.66.1
/tmp/discovery-browser/bin/playwright install --only-shell chromium
lab=candidates/haos_discovery/acceptance
for v in 2026.12.2 2026.12.3 2026.12.4; do
  docker pull "ghcr.io/home-assistant/home-assistant:$v"
  docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    -v "$PWD/candidates/haos_discovery:/candidate:ro" --entrypoint python3 \
    "ghcr.io/home-assistant/home-assistant:$v" /candidate/verify.py
  CORE_VERSION="$v" "$lab/serve.sh" /tmp/discovery-browser/bin/python "$lab/browser.py"
done
```

`verify.py` 依序執行兩組情境，各自使用全新的 Core：`core`（四類裝置、權限、隱私、批次、重送與撤權）與 `release`（外部工具開關、確認規則、16／128 邊界、中止與登出、重新載入、子裝置）。加上情境名稱可以只跑一組。

瀏覽器測試使用真正的 Core、前端、WebSocket 和設定 API。內容包含一行啟用指令與備份、虛擬印表機的網路公告、原生 IPP 驅動讀取、未授權檢查、兩輪對話、重送拒絕、重啟後的同一感測器讀回，以及狀態檢查與復原。測試在內部網路使用獨立容器，會停用該測試帳號首次設定時建立的網路電台目錄。其他裝置、藍牙廣播與模型串流使用模擬資料。驗收範圍不含住宅設備、外部模型帳戶或廠商配對憑證。

0.12.1 與 0.12.2 發布前另在一台接上住家網路的 Home Assistant OS 18.4 測試機（Core 2026.11.1）安裝，唯讀驗收中英文對話回覆、Assist、中英文介面的整合設定頁、診斷與 MCP 工具清單。這個 Core 版本不在支援範圍內，所以沒有加入任何裝置。細節見[版本紀錄](../CHANGELOG.md)。

Lint 與型別檢查的規則在 [pyproject.toml](../pyproject.toml)，工具版本取自 Core 2026.12 的開發環境：

```sh
scripts/check-python.sh <已備妥虛擬環境的 Core 原始碼目錄>
```

## 發佈流程

1. 更新 `manifest.json` 的 `version`、[CHANGELOG.md](../CHANGELOG.md)，以及 README、本手冊與網站的下載連結。測試會核對這些地方一致。 變更整合後先加入追蹤，執行 `python3 scripts/pin-installer.py`，同步 `agentic_installer/config.yaml` 版本並提交 `payload.json`。使用 `docker build -t agentic-installer:ci agentic_installer && scripts/check-installer.sh` 離線演練。
2. 以 PR 合併到 `main`。必要檢查 `check` 包含所有支援版本的 Core 驗收、Lint 與型別檢查。
3. 在合併後的 commit 建立 `vX.Y.Z` 標籤並推送。同一道檢查會在標籤上再跑一次，並確認標籤與 `manifest.json` 的版本相同。
4. 下載該次執行的 `agentic-discovery` 產物，確認與本機 `scripts/package-discovery.sh vX.Y.Z` 的 SHA-256 相同，再把 `agentic-discovery.zip` 與 `SHA256SUMS` 附加到 GitHub Release。


## 驗證新版 Core / Qualifying a Core release

1. 先核對上游正式標籤的 commit 與 `homeassistant/components/frontend/manifest.json` 的前端版本。只在候選分支更新 `SUPPORTED_CORES`、`WRITE_CORES`、`core-discovery.yml`、`core-marketplace-candidate.yml`、`stock-haos-candidate.yml` 的選項與前端版本、`acceptance/serve.sh` 和 `verify.py` 的版本提示與文件。不要開放整個月份或預覽版。
2. 執行 `python3 -m unittest discover -s tests -p test_core_matrix.py`，再對每個版本跑上方的容器及 Chromium 驗收。在隔離測試機備份後核對加入與撤權。所有版本的 Release gate 通過才合併。未列入版本繼續只盤點與核對。

Resolve the upstream stable tag to a commit and check the frontend manifest. On a candidate branch, update both allowlists, both CI matrices, the stock HAOS workflow choices and frontend pins, the acceptance launcher, the expected messages in `verify.py` and the docs together. Run the matrix test above, then container and Chromium acceptance for every version. Back up a test system before verifying enrollment and revocation. Require a green release gate across all pins. Keep unlisted versions read-only.
