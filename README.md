# Agentic Smart Home

想在原版 Home Assistant OS 裡用 AI 管理家裡，不必先架第二台 VM。Agentic Smart Home 正朝這個方向開發：從 Home Assistant 開啟，先看懂連線狀態，再由你決定哪些設備可以讀取或操作。

**目前是開發預覽，尚未發佈正式版。** [雙語操作示範](https://ted-h-com.github.io/agentic-smart-home/) · [探索整合原始碼](candidates/haos_discovery/custom_components/agentic_discovery/)

 [HAOS 原生預覽 PR #150](https://github.com/TED-H-com/agentic-smart-home/pull/150) 只有安裝與唯讀狀態頁，不連設備、不接模型、不改設定。已在隔離的原版 HAOS 18.4 驗證 [amd64 從預設儲存庫安裝與瀏覽器流程](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49011745412/job/150752434751) 及 [arm64 安裝、入口、重啟與移除](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49007619516/job/150738825753)。arm64 的證據來自相同 App 程式的預覽分支；尚未驗證 arm64 的預設來源或版本升級。

### 我該從哪裡開始？

- **想協助測試：** 在隔離的 HAOS 測試機照 [開發預覽安裝步驟](agentic_smart_home/DOCS.md) 操作。不用建第二台 VM 或設定 MCP。
- **已經在跑 Hermes VM：** [舊版部署指南](docs/DEPLOY.md) 和 [MCP 權限說明](ha-mcp/README.md) 仍保留。這不是新版的安裝前提，也不需要為了新版先遷移。
- **找更早的自製 Host OS：** 見[封存說明](docs/ARCHIVE.md)。

## 讓 AI 盤點與加入裝置

在隔離的 HAOS 測試機使用 **Agentic Home Discovery**。這是獨立的 Core 自訂整合。側邊欄 App 仍只顯示狀態。你需要已有支援 Home Assistant LLM API 的對話代理及管理員帳號，整合本身不附模型。

1. 將 [agentic_discovery](candidates/haos_discovery/custom_components/agentic_discovery/) 整個目錄複製到 HA 設定目錄的 `custom_components/`。確認 `/config/custom_components/agentic_discovery/manifest.json` 存在，再重新啟動 Core。
2. 開啟「設定 → 裝置與服務 → 新增整合」，搜尋 **Agentic Home Discovery**。先留空裝置類別以唯讀盤點。在對話代理的工具設定選用同名 LLM API。
3. 以管理員身分問「家裡有哪些裝置可以加入？」。`scan_home` 回傳已登錄裝置數、探索流程數與可自動處理數。工具不傳送裝置名稱、IP 或狀態值。探索流程數不等於實體裝置數。
4. **僅在可信任的網路授權。** 在整合設定勾選 IPP、WLED、Shelly 或 Yeelight。勾選後，管理員的 AI 工具可以加入該類別所有合格裝置，包含未來出現的陌生裝置，不會逐台詢問。開新對話說「把已授權、無需密碼的裝置全部加入」。`connect_home` 每次最多處理 16 筆，若 `remaining` 大於零可再次要求。清空類別可阻止新操作。已送出的工作會完成，已加入的裝置會保留。

```text
HA 原生探索 → 待設定流程 → 管理員與類別授權 → 重新核對身分及確認步驟
                                               ↓
對話代理 ← 載入、待處理與不確定筆數 ← Core 建立設定項目
```

只在 Core **2026.12.2、2026.12.3** 開啟批次加入。其他版本停用寫入。工具查看 HA 已接收的探索結果，不主動掃描網段。需要帳密、按鍵或其他配對步驟時，請到「裝置與服務」完成。遇到 `uncertain` 或 `created_not_loaded`，先在該頁查核。等候超過 15 秒或對話中斷時，Core 會繼續已送出的工作。代理不會在同次載入中重送該流程。

### 驗證與量測

兩版 Core 使用模擬 IPP 裝置驗證管理員權限、一次加入兩台、重複要求、撤權與取消。尚未驗證住家實機、其他三類硬體或外部模型。可從專案根目錄重跑。

```sh
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
  -v "$PWD/candidates/haos_discovery:/candidate:ro" --entrypoint python3 \
  ghcr.io/home-assistant/home-assistant:2026.12.2 /candidate/verify.py
```

| 本機量測 | 原始中位數 | 目前中位數 |
| --- | ---: | ---: |
| 另一條連線停滯 250 ms 時，回環介面 GET /healthz，7 次 | 253.488 ms | 1.583 ms |
| 從同一份七檔投影收集 Git 內容，31 次 | 50.139 ms | 33.076 ms |

Ingress 最多同時處理 16 條連線。封裝改用 Git 批次讀取，子程序從 9 個降到 3 個。唯讀溫度整合在重新設定與讀取時共用身分核對，每次確認只解析一次登錄項目。以上是本機測試結果，不代表家庭網路延遲。

## English

Agentic Smart Home is being redesigned as an app for stock Home Assistant OS, without a companion VM. The [developer preview](https://github.com/TED-H-com/agentic-smart-home/pull/150) opens a read-only status screen in Home Assistant. It does not connect to devices or AI providers and is not a production release. See the [preview installation steps](agentic_smart_home/DOCS.md) for a disposable HAOS instance. For existing Hermes VM deployments, see the [legacy deployment docs](docs/DEPLOY.md).

### Device discovery for AI agents

On a disposable HAOS instance, copy the [integration directory](candidates/haos_discovery/custom_components/agentic_discovery/) to `/config/custom_components/agentic_discovery`, restart Core and add **Agentic Home Discovery** in Settings → Devices & services. Enable its LLM API in an existing compatible conversation agent. No model is bundled. The sidebar preview remains separate.

Leave all families unchecked and ask as an administrator, “How many devices can I add?” The `scan_home` tool counts registered devices and pending native discovery flows. It sends counts only. It does not probe the network.

On trusted networks only, enable IPP, WLED, Shelly or Yeelight in integration options. This delegates all matching credential-free confirmations, including future unknown devices. Start a new conversation and ask “Add all approved devices.” On Core 2026.12.2 and 2026.12.3, `connect_home` rechecks identity and permissions before each submission, up to 16 per call. Repeat for `remaining`. Clear the options to revoke future access. Submitted work can finish after a disconnect or 15-second wait. Review uncertain results, unloaded entries and pairing prompts in Devices & services.

Both Core versions passed with simulated IPP devices. Physical devices, external models and other families remain unverified. Local median health latency behind a 250 ms stalled connection fell from 253.488 to 1.583 ms (7 runs). Collecting seven Git blobs fell from 50.139 to 33.076 ms (31 runs, 9 to 3 processes).
