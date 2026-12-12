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
