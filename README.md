# Agentic Smart Home

想在原版 Home Assistant OS 裡用 AI 管理家裡，不必先架第二台 VM。Agentic Smart Home 正朝這個方向開發：從 Home Assistant 開啟，先看懂連線狀態，再由你決定哪些設備可以讀取或操作。

**目前是開發預覽，尚未發佈正式版。** [雙語操作示範](https://ted-h-com.github.io/agentic-smart-home/) · [探索整合原始碼](candidates/haos_discovery/custom_components/agentic_discovery/)

 [HAOS 原生預覽 PR #150](https://github.com/TED-H-com/agentic-smart-home/pull/150) 只有安裝與唯讀狀態頁，不連設備、不接模型、不改設定。已在隔離的原版 HAOS 18.4 驗證 [amd64 從預設儲存庫安裝與瀏覽器流程](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49011745412/job/150752434751) 及 [arm64 安裝、入口、重啟與移除](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49007619516/job/150738825753)。arm64 的證據來自相同 App 程式的預覽分支；尚未驗證 arm64 的預設來源或版本升級。

### 我該從哪裡開始？

- **想協助測試：** 在隔離的 HAOS 測試機照 [開發預覽安裝步驟](agentic_smart_home/DOCS.md) 操作。不用建第二台 VM 或設定 MCP。
- **已經在跑 Hermes VM：** [舊版部署指南](docs/DEPLOY.md) 和 [MCP 權限說明](ha-mcp/README.md) 仍保留。這不是新版的安裝前提，也不需要為了新版先遷移。
- **找更早的自製 Host OS：** 見[封存說明](docs/ARCHIVE.md)。

## 讓 AI 盤點與加入裝置

**Agentic Home Discovery** 在 Home Assistant Core 裡提供本機中英文 Assist 對話代理與原生設定頁。文字操作不需要模型金鑰。側邊欄 App 仍是獨立的唯讀預覽。請先在隔離的 HAOS 測試機使用管理員帳號試用。

1. 從 [通過雙版本驗收的工作流](https://github.com/TED-H-com/agentic-smart-home/actions/runs/51166526602) 下載 `agentic-discovery`，或執行 `scripts/package-discovery.sh > agentic-discovery.zip`。解壓到 HA 設定目錄，確認有 `/config/custom_components/agentic_discovery/manifest.json`，重新啟動 Core。
2. 在「設定 → 裝置與服務 → 新增整合」搜尋 **Agentic Home Discovery**，先留空類別。在語音助理設定選擇 **Agentic Home**。問「掃描家裡的設備」查看已登錄裝置與待設定流程。若顯示「未授權類別（IPP × 2）」，代表有兩筆 IPP 流程尚未取得類別授權。「重新探索」會透過 HA 的 Zeroconf 查詢 2 秒，間隔至少 30 秒。
3. **僅在可信任網路授權。** 勾選 IPP、WLED、Shelly 或 Yeelight 會授權同類別的合格流程，包含未來出現的陌生裝置。說「掃描並全部加入」，核對數量與類別，在同一對話 90 秒內回覆「確認加入」或「取消」。一次最多 128 筆。後來出現的裝置需另提要求。
4. 想自己挑選時，儲存授權後重新開啟「探索與授權」，核對識別碼末六碼，再選取最多 16 筆。也可以單獨勾選「只重新探索裝置」。「驗證設定」會區分已載入項目與關聯裝置。實機連線請到裝置頁核對。

```text
HA 原生探索與 mDNS → 待設定流程 → 管理員與類別授權
                                     ↓
本機 Assist 提議與確認 ／ 設定頁逐台勾選 ／ 選用的 LLM 工具
                                     ↓
逐筆核對授權、身分與步驟 → Core 建立設定項目 → 登錄核對
```

相容的外部對話代理可選用同名 LLM API。`scan_home` 只提供統計。`connect_home` 能直接送出最多 16 筆，沒有本機 Assist 的第二次確認。清空類別會撤銷後續操作，舊確認和表單也會失效。已送出的工作仍可完成。

僅在 Core **2026.12.2、2026.12.3** 啟用寫入。每筆最多等候 15 秒，整批共用 30 秒。遇到 `uncertain` 或 `created_not_loaded`，先在裝置與服務查核，再處理 `remaining`。需要配對碼或按鍵時，問「配對 Matter」、「配對 Zigbee」或「配對藍牙」，在 HA 原生介面完成。[安裝、授權與復原手冊](docs/HAOS-DISCOVERY.md)

### 核對加入結果

管理員可在整合選單下載診斷檔。查看 `data.discovery.unapproved` 的未授權類別、`data.verification.loaded` 的已載入筆數與 `data.verification.linked` 的關聯裝置數。兩個流程若共用識別碼，系統會暫停自動加入。確認前消失的裝置會列入「需核對」。取消要求後，較早發出的探索即使稍後才完成，也不會恢復已取消的提議。

### 驗證與量測

兩版 Core 均通過全新帳號登入、Chromium 整合頁、雙語 Assist 與設定 API 驗收。模擬四類裝置、藍牙廣播及外部模型串流，驗證單次確認加入 17 筆 IPP，排除確認後出現的第 18 筆。另用隔離網路的虛擬印表機驗證 mDNS、原生 IPP 驅動、對話確認與拒絕重送。重啟後同一感測器仍回報 `idle`。住宅實機和外部模型帳戶未驗證。

[原版 HAOS 修復驗收](https://github.com/TED-H-com/agentic-smart-home/actions/runs/51162238083) 使用另一個唯讀整合，驗證重啟後原分頁可重新設定，且只有再次確認才會讀取新版測試值。

從專案根目錄重跑探索整合測試。

```sh
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  -v "$PWD/candidates/haos_discovery:/candidate:ro" --entrypoint python3 \
  ghcr.io/home-assistant/home-assistant:2026.12.2 /candidate/verify.py
```

| 本機量測 | 原始中位數 | 目前中位數 |
| --- | ---: | ---: |
| 512 筆模擬探索流程產生設定表單，31 次 | 13.946 ms | 7.035 ms |
| 另一條連線停滯 250 ms 時，回環介面 GET /healthz，7 次 | 253.488 ms | 1.583 ms |
| 從同一份七檔投影收集 Git 內容，31 次 | 50.139 ms | 33.076 ms |

設定頁共用一份探索清單，免除 512 次逐項讀取。Ingress 最多同時處理 16 條連線。封裝改用 Git 批次讀取，子程序從 9 個降到 3 個。唯讀溫度整合在重新設定與讀取時共用身分核對，每次確認只解析一次登錄項目。以上是本機測試結果，不代表家庭網路延遲。

## English

Agentic Smart Home is being redesigned as an app for stock Home Assistant OS, without a companion VM. The [developer preview](https://github.com/TED-H-com/agentic-smart-home/pull/150) opens a read-only status screen in Home Assistant. It does not connect to devices or AI providers and is not a production release. See the [preview installation steps](agentic_smart_home/DOCS.md) for a disposable HAOS instance. For existing Hermes VM deployments, see the [legacy deployment docs](docs/DEPLOY.md).

### Device discovery for AI agents

Install the [tested ZIP](https://github.com/TED-H-com/agentic-smart-home/actions/runs/51166526602) under your HA configuration directory on a disposable system. Restart Core and add **Agentic Home Discovery** in Settings → Devices & services. Leave families unchecked and choose **Agentic Home** in your assistant settings. The local English and Chinese classifier needs no model key. The sidebar app stays read-only.

As an administrator, say “scan home” to count pending flows or “refresh discovery” to request a two-second Zeroconf refresh. Allow 30 seconds between refreshes. On trusted networks only, enable IPP, WLED, Shelly or Yeelight. Grants also cover future unknown devices. On Core 2026.12.2 and 2026.12.3, say “discover and add all” and review up to 128 targets. Reply “confirm add” or “cancel” in the same thread within 90 seconds. New arrivals stay out. To pick up to 16 devices, reopen integration settings after saving permissions.

The optional external agent API exposes aggregate counts through `scan_home`. Its `connect_home` tool can submit up to 16 eligible entries directly without another prompt. Clearing grants invalidates old approvals. Submitted work can finish after a disconnect. Each setup gets at most 15 seconds within a 30-second batch wait. Check uncertain outcomes in Devices & services. “Verify setup” checks registry links. Use “pair Matter”, “pair Zigbee” or “pair Bluetooth” to get native pairing instructions. [Installation and recovery guide](docs/HAOS-DISCOVERY.md)

A scan lists unapproved families without device names. Check the integration’s diagnostics download for `data.discovery.unapproved` and `data.verification.linked`. Confirmations skip conflicting identifiers and report vanished targets for review. Cancelling a request prevents a delayed refresh from restoring the proposal.

Both Core versions passed fresh-owner Chromium, Assist and configuration tests. On an isolated bridge, HA discovered a virtual printer via mDNS, installed its native IPP driver through Assist and read the same idle sensor after restart. The other device tests and external model streams used fixtures. A single review loaded 17 IPP entries and excluded the next arrival. Physical devices and paid providers remain unverified. Median local form preparation with 512 simulated flows fell from 13.946 to 7.035 ms over 31 runs. The loopback health check behind a 250 ms stalled connection improved from 253.488 to 1.583 ms over 7 runs. Collecting 7 Git blobs fell from 50.139 to 33.076 ms over 31 runs.
