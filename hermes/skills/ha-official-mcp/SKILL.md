# 使用官方 Home Assistant MCP

這是舊版 Hermes VM 的設定，不是 HAOS 原生版的安裝步驟。連線與權限說明在 `/ha-mcp/README.md`。

管家應使用 Home Assistant 內建的 [Model Context Protocol 整合](https://www.home-assistant.io/integrations/mcp_server/)，而不是社群第三方 MCP 套件當預設。

- 在測試機使用已明確開啟「唯讀」的主 URL（`/api/mcp`）；個別 Device control URL 不套用唯讀，不可拿來代替。
- 官方整合走 OAuth 2.0 + PKCE。不要把長期權杖寫進這個 repo。
- 工具集合與暴露的實體由主人在 HA 裡設定；你只能用被打開的那些。
