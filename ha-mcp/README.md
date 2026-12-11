# 舊版 Hermes VM：Home Assistant 官方 MCP

這份指南只適用於已有的 Hermes VM 部署。新的 HAOS 原生版不需要設定 MCP 伺服器；開發預覽也不會讀取裝置或變更設定。

## 第一次連線：只用隔離測試機

1. 在乾淨的測試 HAOS 啟用 [Home Assistant 官方 MCP 整合](https://www.home-assistant.io/integrations/mcp_server/)。不要使用正式家庭的 URL 或帳號。
2. 在 **設定 → 系統 → AI**，確認你選的是 **主 URL**（`/api/mcp`）。按「設定」後開啟 **唯讀 (Read-only)**，關閉「暴露所有 AI 工具」，只選測試需要的工具組。
3. 連線時使用官方 OAuth。不要把權杖、OAuth 碼或含有密鑰的 URL 寫進 Git、測試紀錄或聊天。
4. 使用一個可重設的測試實體，分開驗證「只看到允許的實體」和「工具不能更改狀態」。唯讀選項預設關閉，不要只看連線成功。

## 主 URL 跟個別 URL 不一樣

| URL | 權限行為 |
| --- | --- |
| 主 URL `/api/mcp` | 套用整合的唯讀和工具組設定。連線前確認唯讀已開啟，也要確認工具組沒有暴露不必要的資料。 |
| 個別 URL，例如 `/api/mcp/assist` | 不套用主 URL 的唯讀選項。Device control 只接觸暴露給 Assist 的實體，但仍可能改變這些實體。不能拿它做唯讀測試。 |

以上區分依照 [官方設定說明](https://www.home-assistant.io/integrations/mcp_server/#configuration-options)。Hermes VM 樣板留在 [hermes/config.template.yaml](../hermes/config.template.yaml)；此文件不要求開放網路連接埠或接上正式家庭。
