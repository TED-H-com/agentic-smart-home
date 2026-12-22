# Agentic Home Discovery 測試機操作手冊

在隔離的 Home Assistant 測試機安裝這個 Core 自訂整合。側邊欄 App 繼續提供唯讀狀態頁。兩者可以分開安裝。下列步驟使用管理員帳號。

## 安裝與盤點

1. 在 [Native discovery agent 工作流](../.github/workflows/core-discovery.yml) 對應的成功執行紀錄下載 `agentic-discovery`，或在專案根目錄執行下方封裝指令。封裝內容來自 Git 暫存區，請先用 `git status` 確認版本。
2. 將 ZIP 解壓到 HA 設定目錄，確認有 `/config/custom_components/agentic_discovery/manifest.json`。重新啟動 Core，在「設定 → 裝置與服務 → 新增整合」搜尋 **Agentic Home Discovery**。先留空類別。
3. 在語音助理設定中選擇 **Agentic Home** 作為對話代理。用 Assist 輸入「掃描家裡的設備」。內建中英文意圖分類在本機執行。文字操作無需外部模型或付費金鑰。
4. 啟用 HA 的 Zeroconf 後，可要求「重新探索」。它用共用 mDNS 服務查詢 2 秒，每 30 秒可要求一次。回覆只反映當下已收到的結果。不同網段、睡眠中或尚未進入配對模式的設備可能無法被發現。

```sh
scripts/package-discovery.sh > agentic-discovery.zip
unzip -l agentic-discovery.zip
```

## 選擇如何加入

僅在可信網路勾選類別。支援免憑證確認的 IPP、WLED、Shelly、Yeelight 流程。只在 Core 2026.12.2 與 2026.12.3 開放寫入。勾選後也涵蓋日後出現的同類陌生裝置。授權會同時開放給已啟用這個 LLM API 的管理員代理。

| 入口 | 操作 | 一次可送出 |
| --- | --- | --- |
| 原生整合設定 | 儲存類別後重新開啟。核對裝置識別碼末六碼，再勾選裝置。重新探索須單獨送出。 | 16 筆 |
| 內建 Assist | 「掃描並全部加入」會重新探索。「全部加入」使用現有清單。核對數量和類別後，在同一對話 90 秒內回覆「確認加入」或「取消」。 | 128 筆 |
| 相容的外部模型 | 在代理工具設定啟用同名 API。`scan_home` 回傳統計。`connect_home` 可直接提交當下所有合格流程，沒有內建代理的第二次對話確認。 | 16 筆 |

內建代理只處理剛才提議的裝置。後來出現的裝置需要另一個要求。系統在每次提交前重新核對授權、裝置身分和設定步驟。撤權會讓舊提議和舊表單失效。已送交 Core 的作業仍可完成。清空類別不會移除既有裝置。

## 從偵測到核對

以一台 IPP 印表機為例。未授權時，設定頁與「掃描家裡的設備」會顯示「IPP × 1」。這是待設定流程的數量，可能有重複公告。確認來源可信任後，勾選 IPP 並儲存。向 Agentic Home 說「全部加入」，確認只有預期的類別及筆數，再說「確認加入」。也可以重開設定，只選擇這台印表機。

如有兩筆相同類別與識別碼的公告，請先在 HA 核對。若確認前裝置消失或步驟改變，回覆會將它計入「需核對」。同一對話中途取消時，尚未完成的探索不會重新提出加入要求。已送出的設定仍可完成。

## 查核與復原

- 在整合選單下載診斷檔。管理員可在 `data` 查看 `approved_families`、`mdns_available`、`setup_in_progress`、`discovery.unapproved` 和 `verification`。此整合提供類別與統計，HA 的外層檔案另含系統資訊。分享前請先檢查內容。

- 要求「驗證設定」可查看支援類別中已載入與未載入的設定筆數，以及關聯的啟用裝置數。登錄資料不能證明實機在線。請到裝置頁核對。
- 每筆最多等候 15 秒，整批共用 30 秒。先檢查 `uncertain` 和 `created_not_loaded`，確認實際狀態後再要求處理 `remaining`。同次整合載入期間，已送出的流程不會自動重送。
- 「配對 Matter」、「配對 Zigbee」和「配對藍牙」會提供依目前狀態調整的指引。可從整合設定進到原生配對介面。請只在 HA 的配對畫面掃描 QR 碼或輸入密碼。
- 若要停用，先清空授權，從代理移除 API，再從裝置與服務移除此整合。已加入的其他整合需分別管理。

## English quick start

Extract the ZIP into the HA configuration directory, restart Core and add **Agentic Home Discovery** in Settings → Devices & services. Start with no families selected. Choose **Agentic Home** as the conversation agent in your assistant. The local English and Chinese classifier needs no model key.

As an administrator, try “scan home” for current counts or “refresh discovery” for a two-second Zeroconf request. On a trusted network, enable IPP, WLED, Shelly or Yeelight. This grants access to matching future discoveries, including unknown devices. Write support is limited to Core 2026.12.2 and 2026.12.3.

Say “discover and add all” or “add approved devices”. Check the count and families, then reply “confirm add” or “cancel” in the same thread within 90 seconds. Only the proposed targets qualify, up to 128. To pick up to 16 individual devices, reopen the integration settings after saving permissions. External agents with the optional API can call `connect_home` directly for up to 16 eligible entries without a second prompt.

Each setup gets at most 15 seconds within a 30-second batch wait. Submitted work can finish after a disconnect. Check uncertain results in Devices & services before continuing. Clearing permissions invalidates open reviews and leaves existing entries in place. “Verify setup” checks registry counts. Confirm connectivity on the device page. Use “pair Matter”, “pair Zigbee” or “pair Bluetooth” for native setup guidance. Keep pairing codes out of chat.

If a scan shows “IPP × 1” under unapproved families, review the source before granting IPP. Check the count again after saving. Conflicting identifiers block automatic setup. If a discovery disappears, Assist counts it for manual review. An administrator can download diagnostics from the integration menu. Compare `data.discovery.unapproved` with `data.verification.loaded` and `data.verification.linked`. Inspect HA’s system metadata before sharing the file.

## 離線驗證與瀏覽器驗收

在 Linux 測試機準備 Docker、Git、unzip 和測試用 Python 環境。先下載官方 Core 映像、Playwright 與 Chromium。瀏覽器驗收會建立一次性的內部 Docker 網路和合成帳號，不對外發布連接埠。

```sh
python3 -m venv /tmp/discovery-browser
/tmp/discovery-browser/bin/pip install playwright==1.66.1
/tmp/discovery-browser/bin/playwright install --only-shell chromium
lab=candidates/haos_discovery/acceptance
for v in 2026.12.2 2026.12.3; do
  docker pull "ghcr.io/home-assistant/home-assistant:$v"
  docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    -v "$PWD/candidates/haos_discovery:/candidate:ro" --entrypoint python3 \
    "ghcr.io/home-assistant/home-assistant:$v" /candidate/verify.py
  CORE_VERSION="$v" "$lab/serve.sh" /tmp/discovery-browser/bin/python "$lab/browser.py"
done
```

瀏覽器測試使用真正的 Core、前端、WebSocket 和設定 API。[雙版本驗收紀錄](https://github.com/TED-H-com/agentic-smart-home/actions/runs/51166526602) 包含虛擬印表機的網路公告、原生 IPP 驅動讀取、未授權檢查、兩輪對話、重送拒絕與重啟後的同一感測器讀回。測試在內部網路使用獨立容器，會停用該測試帳號首次設定時建立的網路電台目錄。其他設備、藍牙廣播與模型串流使用模擬資料。驗收範圍不含住宅設備、外部模型帳戶或廠商配對憑證。
