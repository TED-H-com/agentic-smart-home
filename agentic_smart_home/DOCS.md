# Preview 0.1.1 / 開發預覽

這個 App 是 Preview：只有唯讀狀態頁，沒有裝置權限，不保存資料。僅在可拋棄的原版 Home Assistant OS 測試機上驗證，請勿當成正式功能安裝。盤點與加入裝置的正式功能在 [Agentic Home Discovery 整合](https://github.com/TED-H-com/agentic-smart-home#readme)，不需要這個 App。

1. 在 **設定 → Apps → App 商店** 新增自訂儲存庫：`https://github.com/TED-H-com/agentic-smart-home`（網址後面不用加分支）。
2. 找到 Agentic Smart Home (Preview)，按「安裝」再「啟動」。如果商店沒看到，先確認儲存庫已成功新增；不要為了安裝改動權限或保護模式。
3. 用管理員帳號在 App 資訊頁按 **Open Web UI（開啟 Web UI）**。這是最快的方式，不需要先更改設定。想固定放在側邊欄時，再開啟 **Show in sidebar（顯示在側邊欄）**。
4. 畫面應顯示「App 已啟動」，而非「已連接設備」。如失敗，先在 App 資訊頁查看日誌。不需設定權杖、公開連接埠或啟用主機權限。
5. 停止再啟動後應可重新開啟；解除安裝不應影響既有設備或自動化。

This Preview app only serves a read-only setup/status screen through Home Assistant Ingress. There is no account setup, device access, external agent connection, persistent state, or VM to configure.

[原版 amd64 HAOS 18.4 已用 0.1.0 驗證上述網址與瀏覽器流程](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49011745412/job/150752434751)。0.1.1 改為可同時處理最多 16 條連線，已通過單元測試與容器建置，尚未在 HAOS 重跑這項驗收。曾用帶 `#分支` 網址安裝的測試版會被 HAOS 視為另一個 App，不是原地升級；如需切換，請只在隔離測試機移除舊測試版，再用上述網址安裝。這個版本沒有裝置設定需要移轉。

**English quick start:** In **Settings → Apps → App store**, add `https://github.com/TED-H-com/agentic-smart-home` as a custom repository. Install and start Agentic Smart Home (Preview), then choose **Open Web UI** on the App info page. The sidebar shortcut is optional.

## 開發驗收 / Developer acceptance

在隔離的測試機操作。不要連到日常使用的 HAOS 或其設備。請記錄測試日期、HAOS／Supervisor／Core 版本、架構、這個 PR 的 commit，以及每項的通過／失敗／未測；不要保存 Ingress URL、cookie 或權杖。

| 操作 | 通過條件 |
| --- | --- |
| App 商店安裝、啟動 | 不用填任何密鑰，不改保護模式；App 內部 port 不對區網發布。 |
| 管理員首次開啟 | 先驗證不開側邊欄也能按 Open Web UI 開啟，再驗證選用側邊欄捷徑。狀態顯示「App 已啟動」，不暗示設備已連接。 |
| 非管理員開啟側邊欄 | 使用另一個瀏覽器工作階段：看不到 App 的側邊欄項目。 |
| 確認存取範圍 | 將未登入與已登入非管理員的 Ingress 回應分開記錄；不能把「側邊欄沒有項目」當作存取控制的證明。 |
| 停止、啟動、解除安裝 | 重新啟動後狀態頁可用；解除安裝後 App 項目消失，預先建立的測試自動化仍可運作。 |

`panel_admin` 是[側邊欄可見性設定](https://contributors.home-assistant.io/apps/reference/configuration/#ingress)。在實作並驗證獨立授權前，這個預覽不得顯示家庭資料、接受設備動作或加入任何管理功能。
