# 開發預覽 / Developer preview

僅在可拋棄的原版 Home Assistant OS 測試機上驗證。請勿當成正式版本安裝。

1. 在 **設定 → Apps → App 商店** 新增測試分支的儲存庫：`https://github.com/TED-H-com/agentic-smart-home#haos-native-ingress-preview`。
2. 若商店未顯示實驗版本，在使用者設定開啟進階模式；找到 Agentic Smart Home，按「安裝」再「啟動」。
3. 用管理員帳號按「開啟 Web UI」，或打開「顯示在側邊欄」後點選 App。
4. 畫面應顯示「App 已啟動」，而非「已連接設備」。如失敗，先在 App 資訊頁查看日誌。不需設定權杖、公開連接埠或啟用主機權限。
5. 停止再啟動後應可重新開啟；解除安裝不應影響既有設備或自動化。

This experimental app only serves a read-only setup/status screen through Home Assistant Ingress. There is no account setup, device access, external agent connection, persistent state, or VM to configure.

## 合併前驗收 / Before merge

在隔離的測試機操作。不要連到日常使用的 HAOS 或其設備。請記錄測試日期、HAOS／Supervisor／Core 版本、架構、這個 PR 的 commit，以及每項的通過／失敗／未測；不要保存 Ingress URL、cookie 或權杖。

| 操作 | 通過條件 |
| --- | --- |
| App 商店安裝、啟動 | 不用填任何密鑰，不改保護模式；App 內部 port 不對區網發布。 |
| 管理員開啟側邊欄 | 以預設 HA 登入開啟；狀態顯示「App 已啟動」，不暗示設備已連接。 |
| 非管理員開啟側邊欄 | 使用另一個瀏覽器工作階段：看不到 App 的側邊欄項目。 |
| 確認存取範圍 | 將未登入與已登入非管理員的 Ingress 回應分開記錄；不能把「側邊欄沒有項目」當作存取控制的證明。 |
| 停止、啟動、解除安裝 | 重新啟動後狀態頁可用；解除安裝後 App 項目消失，預先建立的測試自動化仍可運作。 |

`panel_admin` 是[側邊欄可見性設定](https://contributors.home-assistant.io/apps/reference/configuration/#ingress)。在實作並驗證獨立授權前，這個預覽不得顯示家庭資料、接受設備動作或加入任何管理功能。
