# HAOS 單一安裝：候選流程與驗收

**首選候選：** 在原版 HAOS 內從 Marketplace 目錄安裝一個 Core 整合，再進入原生設定、選擇一個感測器，並在明確確認後讀取一次。這是候選發佈路徑，不是現有安裝說明。原本的 App 預覽安裝來源與 slug 不變；不把它變成使用整合的前提。

## 安裝方式的取捨

- **Marketplace 目錄內的整合：** 在 [Core 2026.11 起的 Marketplace](https://contributors.home-assistant.io/marketplace/how-it-works/#before-home-assistant-202611)，目錄項目不必綁定 GitHub。使用者仍需接受原生警告、確認版本並明確授權。首裝是否直接交接到設定，取決於整合能否立即載入；[官方安裝流程](https://www.home-assistant.io/integrations/marketplace/#installing-a-repository)不是「按一次就完成」。
- **從連結加入未列出的整合：** [需要連接 GitHub](https://www.home-assistant.io/integrations/marketplace/#connecting-github)。即使成功，也不能替代無 GitHub 登入的驗收。
- **現有 App 或雙套件：** App 與整合的安裝途徑不同；[包含 HAOS App 的儲存庫](https://contributors.home-assistant.io/marketplace/reference/repository-structure/#types-the-marketplace-does-not-install)不符合 Marketplace 整合套件要求。不要求使用者另外安裝 App。開發仍在本儲存庫；獨立的整合發佈來源及目錄刊登要另外決定，不是此驗收文件授權的變更。

## 放行條件

| 路徑 | 驗收證據 |
| --- | --- |
| 空白 HAOS | 用原版、受支援的 HAOS，沒有既有 App、整合、GitHub 連線或家庭資料。由管理員在目錄中安裝確切發佈版，通過原生警告與版本確認，直接進入該整合的設定；不要從本機複製檔案或用未列出連結來證明這個流程。 |
| 首次授權 | 用原生介面選一個有名稱的模擬感測器，不會自動讀值。按一次「讀取一次」只查選定來源一次、未選測試來源零次。一般帳號不能授權或開啟讀取流程。 |
| 更新 | 先分別記錄 Marketplace 已安裝版本和 Core 正在執行的版本；[載入過的整合](https://github.com/home-assistant/core/blob/2026.12.2/homeassistant/components/marketplace/repositories/integration.py#L191-L224)可能已更新檔案、仍在執行舊程式。不可把這個狀態算成更新完成。依原生提示重啟，確認原選擇保留、啟動時零查詢，新的明確讀取用新版執行。 |
| 刪除及移除 | 依 [原生刪除及解除安裝流程](https://www.home-assistant.io/integrations/marketplace/#uninstalling-a-repository)先刪除整合設定。設定刪除即停止後續讀取；不能依賴稍後的清理重啟才撤銷。若平台要求重啟，完成後確認檔案與設定均移除；乾淨重裝沒有舊選擇，必須重新同意。 |
| 還原 | 普通更新／重啟應保留設定；乾淨重裝應是空白。[舊備份還原](HAOS-READ-ONLY.md)是另一條路徑，可能帶回設定，但不能觸發自動讀取。 |

先用兩個可區分的合成版本在隔離 HAOS 演練更新與移除，以測試專用標記核對正在執行的版本及讀取次數，不在產品裡加入這些診斷。手動載入只證明運作與生命週期，不是安裝或目錄驗收。若要走目錄，先完成 [官方刊登要求](https://contributors.home-assistant.io/marketplace/guides/catalog/#before-you-open-the-pull-request)（套件驗證、hassfest、確切發佈版），由非作者從該目錄項目重跑完整流程。整合是 Core 內的受信任程式，不是平台隔離；最小讀取範圍由候選版程式和實測共同驗證。

### 已完成：兩版合成整合的生命週期演練

[HAOS 18.4／Core 2026.12.2 驗收](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49164583227/job/151241018680) 使用測試分支 `8680adc`。用 Core 原生 API 驗證，並以測試專用標記分辨磁碟版本和執行版本：

- 新版檔案已在磁碟上時，明確確認後的讀取仍由舊版執行。正常重啟 Core 後，新版載入同一個設定項及原感測器，啟動和開啟確認畫面都不查詢；確認後只查選定來源一次，兩個未選來源皆為零。
- 先刪除整合設定，舊的確認立即失效，即使檔案尚在。移除檔案並重啟後，整合沒有載入。乾淨重裝未找回任何舊選擇，必須重新選擇並確認才查詢。

這次是手動放置測試檔案，沒有驗證 Marketplace、瀏覽器安裝流程或公開發佈。兩版共用同一份設定格式，因此也不證明設定遷移、套件降版或舊備份還原。如果日後更動授權格式，另驗證不相容時不讀取、擴大範圍須重新同意，以及使用者該採取的復原步驟。

## 區分套件發佈與 Marketplace 上架

1. **備妥套件。** 保留本儲存庫為開發來源；另行決定長期使用、只含單一整合的公開來源，不能把開發分支或既有 App 網址當成正式通路。先核對確切候選版與安裝檔案的雜湊，完成安裝與生命週期測試；確認授權、支援與問題回報。依 [目錄的檢查項目](https://contributors.home-assistant.io/marketplace/guides/catalog/#what-the-review-checks) 補齊維護者、問題回報連結、品牌圖示和根目錄 `hacs.json`。最低 Core 版本以該版實測為準；[版本限制](https://contributors.home-assistant.io/marketplace/reference/hacs-json/#keys)要用實際發佈版驗證，不以文件或測試分支作證。
2. **發佈供目錄審查。** [官方要求](https://contributors.home-assistant.io/marketplace/guides/catalog/#before-you-open-the-pull-request)先通過完整 HACS 和 hassfest 檢查，再建立完整 GitHub Release；只有標籤不夠。公開來源和發佈另行決定。備妥提交資料後，由[符合資格的維護者以個人帳號提交](https://contributors.home-assistant.io/marketplace/guides/catalog/#open-the-pull-request)。目錄審核可能需要數月，不在這一步承諾可無帳號安裝。
3. **驗收使用者通路。** 目錄收錄後，由非作者在乾淨的支援版本 HAOS 裡，從目錄安裝同一版，不連接 GitHub 帳號，再走完首次操作。只有這一步通過，才能宣稱可透過 Marketplace 單次安裝且無需 GitHub 帳號。GitHub Release 或從連結加裝不能替代。
