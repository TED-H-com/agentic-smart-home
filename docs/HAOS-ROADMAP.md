# Agentic Smart Home：HAOS 原生版

**要驗證的使用者流程：** 在原版 Home Assistant OS 裡安裝 App、從側邊欄開啟、看懂目前狀態、再決定是否授予設備權限。不要求 Proxmox、第二台 VM 或公開連接埠。原本的 Hermes VM 部署先保留，不是新版的安裝前提。

| 階段 | 使用者操作與驗收條件 |
| --- | --- |
| 1. 安裝與入口 | 在乾淨的 HAOS 測試機安裝並啟動；管理員可從側邊欄開啟，不必輸入額外憑證；非管理員不顯示側邊欄項目，另測實際存取。移除 App 後，既有自動化仍可用。不把「App 已啟動」當成設備已連線。 |
| 2. 唯讀連接 | 明確選擇可讀的實體；以[離線授權原型](HAOS-READ-ONLY.md)先驗證使用者授權，不能以側邊欄可見性代替；在測試機確認未選實體不會被讀取或傳給模型，斷線或權限撤銷時顯示可復原的訊息。設計完成前不要求 Supervisor API、主機目錄、Shell 或廣泛的 Core 權限。 |
| 3. 有限制的設備操作 | 只有事先選定的低風險設備和動作可用；具副作用的請求需要清楚確認。測試誤指令、權限撤銷與日誌脫敏。門鎖、警報等高風險操作不納入初版。 |
| 4. 發佈 | amd64 與 aarch64 有可重現的安裝、更新與移除紀錄；補齊授權、支援範圍、資料流、疑難排解與回復方式。以實機紀錄決定是否能宣稱可發佈。 |

依 [pstack 多階段流程](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/multi-phase-plan.md) 拆成可依序落地的小 PR，每個 PR 都有可重現的操作與通過條件。依 [pstack 發佈流程](https://github.com/cursor/plugins/blob/main/pstack/skills/poteto-mode/playbooks/shipping.md)，由非作者從實際入口驗證；單元測試和 CI 不能取代 HAOS 操作。先在同一台測試機記錄未安裝時的基線、再測安裝後的啟動時間和資源用量，不預先宣稱效能或架構支援。

入口設計參照 [Home Assistant Ingress 指南](https://contributors.home-assistant.io/apps/guides/ingress/)。

## 預覽更新與正式發佈

目前的實驗 App 由裝置依儲存庫中的 Dockerfile 建置。[Home Assistant 的發佈指南](https://contributors.home-assistant.io/apps/guides/publishing/#built-on-the-device-or-pre-built)區分這個模式與預先建好的映像。即使版本號不變，將 App 執行程式、依賴或權限改動合併到商店使用的分支，也可能立即影響新安裝。未通過驗收的候選版請留在獨立測試分支。

保留現有的不帶分支片段的 GitHub 來源與 App slug。[Supervisor 的更新會拉取現有副本正在使用的分支](https://github.com/home-assistant/supervisor/blob/2026.12.2/supervisor/store/git.py#L246-L265)；切換 GitHub 預設分支可能讓新、舊安裝使用不同來源。帶分支片段的 URL 也會改變 [App 的儲存庫身分](https://contributors.home-assistant.io/apps/how-apps-work/#names-and-ids)，不是原地升級。

若最終選擇以 App 發佈，先發佈固定版本的 amd64／aarch64 多架構映像，確認無須登入即可拉取，再讓對應的 manifest 可見。用兩個隔離環境分別驗證從空白安裝，以及從既有預覽原地更新，確認身分不變、能啟動與移除，並記錄失敗時的回復方式。這不是已發佈承諾；整合或 App 的正式安裝方式仍要分別驗證。

單一整合的候選發佈路徑另見 [HAOS 單一安裝驗收](HAOS-INSTALL-ACCEPTANCE.md)。
