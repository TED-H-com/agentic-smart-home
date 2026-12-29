# Agentic Smart Home

在原版 Home Assistant OS 裡，讓內建的 AI 助理盤點家中還沒設定的裝置，經你核對後交給 Home Assistant 完成加入。不需要第二台 VM，文字操作不需要模型金鑰。

**目前版本 v0.12.5** · [下載安裝檔](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/agentic-discovery.zip) · [雙語操作示範](https://ted-h-com.github.io/agentic-smart-home/) · [版本紀錄](CHANGELOG.md) · [English](#english)

## 這個版本包含什麼

| 項目 | 狀態 | 說明 |
| --- | --- | --- |
| **Agentic Home Discovery** 整合 | 正式 | 盤點、類別授權、加入、核對與診斷。 |
| **Agentic Home** 本機對話代理 | 正式 | 中文與英文，在 Home Assistant 內執行，不需要模型金鑰。 |
| 外部 AI 模型工具 `scan_home`、`connect_home` | Preview | 加入功能預設關閉，須在整合設定手動開啟。 |
| Matter、Zigbee、藍牙配對引導 | Preview | 只指引你到原生配對畫面。 |
| 側邊欄 App（唯讀狀態頁） | Preview | 沒有裝置權限，不保存資料。[安裝步驟](agentic_smart_home/DOCS.md) |

**Preview** 表示功能仍在驗證中。外部模型僅以隔離的模擬裝置測試，配對指引仍需實機驗證。介面、對話回覆與文件都會標示 Preview。

**加入裝置僅在 Home Assistant Core 2026.12.2、2026.12.3 與 2026.12.4 啟用。** 其他版本若能載入此整合，仍可盤點與核對，但不會提交裝置加入流程，對話回覆與整合設定頁會說明這一點。

## 安裝

需要管理員帳號。在 Home Assistant 的終端機（Terminal & SSH App）貼上這一行。它會下載 v0.12.5、核對檔案完整、解壓到設定目錄、移除 `custom_components` 資料夾本身與本整合資料夾的群組與其他使用者寫入權限（其他整合的資料夾不變），並重新啟動 Core：

```sh
cd /tmp && curl -fsSL -O https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/agentic-discovery.zip -O https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/SHA256SUMS && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && chmod go-w /config/custom_components && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart
```

若 Home Assistant 無法從 GitHub 下載（例如網路只擋住 GitHub 的檔案下載伺服器），請在另一台電腦下載 [agentic-discovery.zip](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/agentic-discovery.zip) 與 [SHA256SUMS](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/SHA256SUMS)，用 Samba share App 放到 `/share`，再在終端機貼上這一行：

```sh
cd /share && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && chmod go-w /config/custom_components && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart
```

也可以手動安裝：把 `agentic-discovery.zip` 解壓到 HA 設定目錄，確認有 `/config/custom_components/agentic_discovery/manifest.json`，再重新啟動 Core。若在 HA 終端機用 `unzip` 解壓，重新啟動前請同樣執行上面兩個 `chmod`。

接著二選一：

- **在 Home Assistant 介面：**「設定 → 裝置與服務 → 新增整合」搜尋 **Agentic Home Discovery**，類別先留空。
- **用一行指令：** 在任何能連到 Home Assistant 的電腦取得這個專案，然後執行下列指令。它會先建立備份，以未授權任何類別的狀態加入整合，再做唯讀檢查。檢查失敗時會嘗試移除這次加入的整合，並回報是否成功。

  ```sh
  cp .env.example .env    # 填入 HA_URL 與管理員的長效存取權杖 HA_TOKEN
  python3 scripts/enable-discovery.py
  ```

  `--status` 只做唯讀檢查，`--rollback` 移除整合。已經加入的裝置不受影響。

最後在語音助理設定選擇 **Agentic Home** 作為對話代理。

## 使用

1. 問「掃描家裡的設備」，查看已登錄裝置與待設定流程。若顯示「未授權類別（IPP × 2）」，代表有兩筆 IPP 流程尚未取得類別授權。「重新探索」會透過 HA 的 Zeroconf 查詢 2 秒，兩次之間至少間隔 30 秒。
2. **僅在可信任網路授權。** 在整合設定勾選 IPP、WLED、Shelly 或 Yeelight。授權涵蓋同類別的合格流程，包含未來出現的陌生裝置。
3. 說「全部加入」，核對數量與類別，在同一對話 90 秒內回覆「確認加入」或「取消」。一次最多 128 筆。只有提議當下的裝置會被加入，之後才出現的需要另提要求。「掃描並全部加入」會先重新探索，剛探索過請改說「全部加入」。
4. 想自己挑選時，儲存授權後重新開啟整合設定，核對識別碼末六碼，再選取最多 16 台。也可以單獨勾選「只重新探索裝置」。
5. 說「驗證設定」，或在整合選單下載診斷檔，核對已載入的設定與關聯的裝置。實機是否連線請到裝置頁確認。

```text
HA 原生探索與 mDNS → 待設定流程 → 管理員與類別授權
                                     ↓
本機 Assist 提議與確認 ／ 設定頁逐台勾選 ／ 外部 AI 模型工具（Preview，加入功能預設關閉）
                                     ↓
逐筆核對授權、身分與步驟 → Core 建立設定項目 → 登錄核對
```

### 確認與停止的規則

- 只有明確的「確認加入」算同意。問句（「確認加入？」）、拒絕（「請勿全部加入」）或相反的要求（「移除所有裝置」）都會撤回提議。其他助理在同一段對話插話，提議也會失效。
- 只有單純的加入要求會產生提議：要加入全部或已授權的裝置，其他字只有客氣話、語助詞，或「直接」、「一次」、「不要一台一台加」這類說法，例如「全部加入」、「麻煩幫我把已授權的裝置全部加入」、「我不會手動設定，幫我全部加入」。否定做法的部分要用逗號或句號和加入要求隔開，沒有標點時（例如語音輸入）整句會取消。「能不能幫我全部加入」、「可不可以加入所有裝置」這類問法也算。
- 拒絕、禁止與延後說法（例如「不要」、「禁止全部加入」、「晚點再說」、「先不管了」、「讓我考慮一下」），以及要自己動手的說法（「我會自己加」），會取消。相反的要求（清除、重設、停用等）只會得到操作說明。擔心，或詢問要不要、怎麼加入（例如「全部加入太危險了」、「我該全部加入嗎？」、「要不要全部加入」），會得到加入規則的說明，不會產生提議。
- 句子還提到房間、裝置類型、數量、時間、條件、其他人或其他事情時（例如「把客廳的裝置全部加入」、「把燈泡全部加入」、「提醒我全部加入」），只會得到操作說明，因為對話一次只能加入全部已授權的裝置。要挑選個別裝置，請用整合設定頁。代理不認得的說法也一樣，請改說「全部加入」。說已經加入了（「我已經全部加入了」）、只打「全部加入？」、「全部加入嗎？」或「全部加入對不對」反問，或沒有說全部（「加入裝置」），也只會得到操作說明。「全部加入，OK 嗎？」與「直接全部加入就好了吧」會得到規則說明。混合多個要求或描述狀態的句子仍可能誤判，請核對提議範圍。沒有明確回覆「確認加入」就不會加入任何裝置。
- 送出每一台之前，會重新確認類別授權與提出要求的管理員仍然有效。要求經由登入的連線送達時（瀏覽器、App 或存取權杖），也會確認該登入未被登出或撤銷。清空類別、關閉設定對話框或重新載入整合，都會停止尚未送出的裝置。已送交 Core 的設定仍可完成。
- 每筆最多等候 15 秒，整批共用 30 秒。回覆若列出「結果不確定」或「尚未載入」的筆數，先到「裝置與服務」查核，再處理「尚未送出」的部分。Preview 外部工具回傳的對應欄位是 `uncertain`、`created_not_loaded` 和 `remaining`。

### Preview 功能

- **外部 AI 模型工具。** 相容的對話代理可啟用名為「Agentic Home Discovery (Preview)」的工具。`scan_home` 只回傳統計，其中 `opened` 是已授權類別中曾在 Home Assistant 開啟過、須手動完成的探索筆數。`connect_home` 預設不提供。須在整合設定開啟「Preview：允許外部 AI 模型加入裝置」，並且已授權至少一個類別、Core 為 2026.12.2、2026.12.3 或 2026.12.4，才會提供。提供後模型每次可直接送出最多 16 筆，沒有第二次確認，也不接受任何參數。設定頁與本機對話不受這個開關影響。
- **配對引導。** 問「配對 Matter」、「配對 Zigbee」或「配對藍牙」會得到前往原生配對畫面的指引。請只在 HA 的配對畫面輸入配對碼。
- **側邊欄 App。** 獨立的唯讀狀態頁，可與整合分開安裝，不是使用整合的前提。

[安裝、授權與復原手冊](docs/HAOS-DISCOVERY.md)

## 核對加入結果

管理員可在整合選單下載診斷檔。查看 `data.discovery.unapproved` 的未授權類別、`data.verification.loaded` 的已載入筆數、`data.verification.linked` 的關聯裝置數，以及 `data.external_tools`（外部模型目前是否真的可以加入裝置）。診斷檔不含裝置名稱或識別碼。兩個流程若共用識別碼（大小寫不同也算），系統會暫停自動加入。確認前消失的裝置會列入「需核對」。

曾在 Home Assistant 開啟過的探索不會自動加入。Core 會把開啟過的探索留在待設定清單，裝置離線後也一樣。本機對話、設定頁與 Preview 外部工具都不會送出這類流程，而是計入手動處理的筆數。本機對話會列出已授權類別中這類探索的筆數，請在「設定 → 裝置與服務」完成或略過。

## 驗證與量測

每個合併到 `main` 的變更與每個版本標籤，都要通過同一道[發佈檢查](https://github.com/TED-H-com/agentic-smart-home/actions/workflows/ci.yml)。三版 Core（2026.12.2、2026.12.3、2026.12.4）各自執行：

- 離線整合情境：模擬四類裝置、藍牙廣播與外部模型串流。單次確認加入 17 筆 IPP，排除提議後才出現的第 18 筆。邊界測試涵蓋外部工具 17 筆只送 16 筆、設定頁拒絕 17 筆、本機對話 129 筆只提議 128 筆。
- Chromium 驗收：全新帳號登入、一行啟用指令（含備份）、整合頁、雙語 Assist、設定與診斷。隔離網路上的虛擬印表機經 mDNS 被發現，由原生 IPP 驅動加入，重啟後同一感測器仍回報 `idle`。最後執行狀態檢查與復原。
- 所有 Python 檔的 Lint 與型別檢查，規則寫在 [pyproject.toml](pyproject.toml)。

0.12.4 加入 Assist 文字對話的訂閱順序測試。0.12.3 在 Home Assistant OS 18.4 測試機（Core 2026.12.3）上，透過本機 Assist 加入了一台實體 IPP 印表機。核對一台關聯裝置與 10 個實體後，已移除測試項目並撤銷授權，沒有列印。WLED、Shelly、Yeelight 只用模擬設備驗證。外部模型透過隔離的 MCP 測試介面呼叫 Core 工具，使用的是模擬探索資料。

| 本機量測 | 原始中位數 | 目前中位數 |
| --- | ---: | ---: |
| 512 筆模擬探索流程產生設定表單，31 次 | 13.946 ms | 7.035 ms |
| 側邊欄 App（Preview）：另一條連線停滯 250 ms 時，回環介面 GET /healthz，7 次 | 253.488 ms | 1.583 ms |
| 試演工具（Preview）：從同一份七檔投影收集 Git 內容，31 次 | 50.139 ms | 33.076 ms |

設定頁共用一份探索清單，免除 512 次逐項讀取。App 的 Ingress 最多同時處理 16 條連線。試演工具改用 Git 批次讀取，子程序從 9 個降到 3 個。以上是本機測試結果，不代表家庭網路延遲。

### 自己重跑

從專案根目錄執行。需要 Docker。

```sh
python3 -m unittest discover -s tests                   # 不需要 Core 的測試
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  -v "$PWD/candidates/haos_discovery:/candidate:ro" --entrypoint python3 \
  ghcr.io/home-assistant/home-assistant:2026.12.4 /candidate/verify.py
scripts/check-python.sh <已備妥虛擬環境的 Core 原始碼目錄>   # Lint 與型別
scripts/package-discovery.sh > agentic-discovery.zip    # 產生與 Release 相同的安裝檔
```

瀏覽器驗收與發佈步驟見[手冊](docs/HAOS-DISCOVERY.md#離線驗證與瀏覽器驗收)。

## 其他產品線

- **側邊欄 App（Preview）：** [安裝步驟](agentic_smart_home/DOCS.md)。已在隔離的原版 HAOS 18.4 以 0.1.0 驗證 [amd64 安裝與瀏覽器流程](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49011745412/job/150752434751) 及 [arm64 安裝、入口、重啟與移除](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49007619516/job/150738825753)。0.1.1 改為可同時處理多條連線，尚未在 HAOS 重跑這兩項驗收。
- **Hermes VM：** 舊版的部署檔已移出公開 repo，[MCP 權限說明](ha-mcp/README.md) 仍保留，不是新版的安裝前提。
- **更早的自製 Host OS：** 見[封存說明](docs/ARCHIVE.md)。

## 授權

保留所有權利，尚未開源授權。原始碼公開供閱讀與評估。在選定授權條款之前，未授予重製、修改或散布的權利。

## English

Agentic Smart Home lets the built-in AI assistant of stock Home Assistant OS review devices that Home Assistant has found but not set up, and add them after you confirm. No companion VM and no model key for text.

**Current release: v0.12.5** · [Download](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/agentic-discovery.zip) · [Live demo](https://ted-h-com.github.io/agentic-smart-home/?lang=en) · [Changelog](CHANGELOG.md)

| Part | Status | Notes |
| --- | --- | --- |
| **Agentic Home Discovery** integration | Released | Count, approve families, add, verify, diagnostics. |
| **Agentic Home** local conversation agent | Released | English and Chinese, runs inside Home Assistant, no model key. |
| External AI model tools `scan_home`, `connect_home` | Preview | Adding is off until you turn it on in the integration settings. |
| Matter, Zigbee and Bluetooth pairing guidance | Preview | Points you to the native pairing screens. |
| Sidebar App (read-only status page) | Preview | No device permissions, no stored data. [Steps](agentic_smart_home/DOCS.md) |

**Preview** features are still under evaluation. External model tests used simulated devices. Pairing guidance still needs hardware validation. The interface, replies and documents label it.

**Adding devices is enabled only on Home Assistant Core 2026.12.2, 2026.12.3 and 2026.12.4.** On other Core versions that can load the integration, counting and verifying remain available, but no device setup is submitted, and the replies and the integration settings say so.

### Install

As an administrator, paste this line into the Home Assistant terminal (Terminal & SSH App). It downloads v0.12.5, checks the file, extracts it into the configuration directory, removes group and other write permission from the `custom_components` folder itself and from this integration’s folder (other integrations’ folders stay as they are) and restarts Core:

```sh
cd /tmp && curl -fsSL -O https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/agentic-discovery.zip -O https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/SHA256SUMS && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && chmod go-w /config/custom_components && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart
```

If Home Assistant cannot download from GitHub (for example when only GitHub’s file download servers are blocked), download [agentic-discovery.zip](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/agentic-discovery.zip) and [SHA256SUMS](https://github.com/TED-H-com/agentic-smart-home/releases/download/v0.12.5/SHA256SUMS) on another computer, copy both to `/share` with the Samba share App and paste this line into the terminal:

```sh
cd /share && sha256sum -c SHA256SUMS && unzip -o agentic-discovery.zip -d /config && chmod go-w /config/custom_components && chmod -R go-w /config/custom_components/agentic_discovery && ha core restart
```

To install by hand, extract `agentic-discovery.zip` into the HA configuration directory so that `/config/custom_components/agentic_discovery/manifest.json` exists, then restart Core. If you extract it with `unzip` in the HA terminal, run the two `chmod` commands above before the restart.

Then add **Agentic Home Discovery** in Settings → Devices & services with no families selected. Or, from any computer that can reach Home Assistant, let one command do it. It makes a backup first, adds the integration with nothing approved, runs a read-only check and, if the check fails, tries to remove the entry it added and reports whether that worked:

```sh
cp .env.example .env    # set HA_URL and an administrator's long-lived token HA_TOKEN
python3 scripts/enable-discovery.py
```

Use `--status` for a read-only check and `--rollback` to remove the integration. Choose **Agentic Home** as the conversation agent in your assistant settings.

### Use

Say “scan home” to count pending discoveries, or “refresh discovery” for a two-second Zeroconf request. Allow 30 seconds between refreshes. On trusted networks only, approve IPP, WLED, Shelly or Yeelight in the integration settings. A grant also covers future unknown devices of that family. Say “add approved devices”, check the count and families, then reply “confirm add” or “cancel” in the same thread within 90 seconds. One confirmation covers up to 128 targets and only those proposed. “Discover and add all” refreshes first, so use “add approved devices” right after a refresh. To pick up to 16 devices yourself, reopen the integration settings after saving permissions.

Only a clear “confirm add” counts. A question, a refusal, the opposite request or another assistant answering in the same thread withdraws the proposal. Only a plain request proposes: adding all or the approved devices, with nothing else but polite words or phrases such as “now”, “at once” or “not one by one”, for example “add all devices”, “please add approved devices” or “I can’t set them up by hand, so add them all”. Keep a comma or full stop between the negated way and the request: without one, as voice input often gives, the whole sentence cancels. Chinese questions such as 能不能 (“can you”) count as requests too. Refusals, prohibitions and deferrals (for example “don’t”, “forbid adding all devices”, “later”) cancel, and so does saying you will do it yourself. The opposite request (clear, reset, disable and so on) gets help. Worry or a question about whether or how to add, such as “adding all devices is risky” or “should I add all devices?”, gets the rules and never a proposal. A sentence that also names a room, a device type, a number, a time, a condition, another person or something else, such as “add all devices in the garage”, “add just the lights” or “remind me to add all devices”, gets help, because chat can only add every approved device at once. Use the integration settings to pick devices. Wording the agent does not know gets help too, so say “add all devices”. So does a statement that the devices are already added, a bare question asked back such as “add all devices?” or 「全部加入嗎？」, or a request that does not say all, such as “add my device”. “Add them all, OK?” and 「全部加入，OK 嗎？」 explain the rules. Mixed requests and status reports can still be misread. Check the proposed scope. Nothing is added without a clear “confirm add”. Before each device the integration rechecks the grant and the administrator. When the request arrives over a signed-in connection (browser, app or access token), that sign-in must not have been revoked. Clearing grants, closing the settings dialog or reloading the integration stops devices that were not submitted yet. Submitted work can still finish. Each setup gets at most 15 seconds within a 30-second batch wait. When a reply counts entries as “uncertain” or “not loaded”, check them in Devices & services. The Preview tool returns them as `uncertain` and `created_not_loaded`. “Verify setup” and the diagnostics download report loaded entries and linked devices without device names. [Installation and recovery guide](docs/HAOS-DISCOVERY.md)

Preview: compatible agents can enable the tool API named “Agentic Home Discovery (Preview)”. `scan_home` returns counts. Its `opened` field counts discoveries in approved families that someone already opened in Home Assistant, which must be finished by hand. `connect_home` is offered only when “Preview: let external AI models add devices” is on, at least one family is approved and Core is 2026.12.2, 2026.12.3 or 2026.12.4. It then submits up to 16 eligible entries per request without a second prompt and takes no arguments. “Pair Matter”, “pair Zigbee” and “pair Bluetooth” give guidance to the native pairing screens. Keep pairing codes out of chat.

A discovery that someone opened in Home Assistant is never added automatically. Core keeps an opened discovery pending, even after its device goes offline. The local agent, the settings dialog and the Preview tool do not submit it and count it as manual. The local agent says how many approved discoveries are in this state. Finish or ignore them in Settings → Devices & services.

### Verification

Every change merged to `main` and every release tag passes the same [release gate](https://github.com/TED-H-com/agentic-smart-home/actions/workflows/ci.yml) on Core 2026.12.2, 2026.12.3 and 2026.12.4: offline scenarios with four simulated device families, boundary tests for the limits of 16 and 128, a fresh-owner Chromium run with the one-line enable command, a virtual printer found over mDNS and added through the native IPP driver, restart persistence, status check and rollback, plus lint and type checks from [pyproject.toml](pyproject.toml).

Version 0.12.4 adds a browser check for Assist text subscription order. On a Home Assistant OS 18.4 test system running Core 2026.12.3, the 0.12.3 local agent added a physical IPP printer. We verified one linked device and 10 entities, removed the test entry and revoked the grant. Nothing was printed. WLED, Shelly and Yeelight were simulated. An external model called Core tools through an isolated MCP test adapter with synthetic discoveries.

Local medians: preparing the form for 512 simulated flows fell from 13.946 to 7.035 ms over 31 runs. In the Preview sidebar App, the loopback health check behind a 250 ms stalled connection improved from 253.488 to 1.583 ms over 7 runs. In the Preview rehearsal tool, collecting 7 Git blobs fell from 50.139 to 33.076 ms over 31 runs.

### License

All rights reserved. No open-source license has been chosen yet. The source is public for reading and evaluation only.
