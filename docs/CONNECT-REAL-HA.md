# 舊版 Hermes VM：正式 Home Assistant 的連線前置條件

這不是 HAOS 原生版的安裝步驟。僅供已有 Hermes VM 部署的使用者參考；是否接正式家庭由屋主另行決定。

1. 在**測試 HAOS** 安裝並設定官方 [Model Context Protocol](https://www.home-assistant.io/integrations/mcp_server/) 整合，見 [`ha-mcp/README.md`](../ha-mcp/README.md)
2. 把管家 Hermes 的 MCP 設定指向測試機 URL，確認只看到選定的測試實體，而且不能改變狀態
3. 屋主確認測試結果後，自行決定是否在正式 HA 開啟相同的最小唯讀權限。
4. 授權用官方 OAuth，或若某客戶端需要長期權杖，由主人用安全表單提供。**不要貼在聊天，不要 commit**
5. 使用已明確開啟「唯讀」的主 URL（`/api/mcp`）。個別 Device control URL 並不是唯讀，即使只暴露少數實體。

接上正式 HA 之前，管家不應對正式設備發出控制。
