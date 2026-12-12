# Agentic Smart Home

想在原版 Home Assistant OS 裡用 AI 管理家裡，不必先架第二台 VM。Agentic Smart Home 正朝這個方向開發：從 Home Assistant 開啟，先看懂連線狀態，再由你決定哪些設備可以讀取或操作。

**目前是開發預覽，尚未發佈正式版。** [HAOS 原生預覽 PR #150](https://github.com/TED-H-com/agentic-smart-home/pull/150) 只有安裝與唯讀狀態頁，不連設備、不接模型、不改設定。已在隔離的原版 HAOS 18.4 驗證 [amd64 從預設儲存庫安裝與瀏覽器流程](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49011745412/job/150752434751) 及 [arm64 安裝、入口、重啟與移除](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49007619516/job/150738825753)。arm64 的證據來自相同 App 程式的預覽分支；尚未驗證 arm64 的預設來源或版本升級。

### 我該從哪裡開始？

- **想協助測試：** 在隔離的 HAOS 測試機照 [開發預覽安裝步驟](agentic_smart_home/DOCS.md) 操作。不用建第二台 VM 或設定 MCP。
- **已經在跑 Hermes VM：** [舊版部署指南](docs/DEPLOY.md) 和 [MCP 權限說明](ha-mcp/README.md) 仍保留。這不是新版的安裝前提，也不需要為了新版先遷移。
- **找更早的自製 Host OS：** 見[封存說明](docs/ARCHIVE.md)。

## English

Agentic Smart Home is being redesigned as an app for stock Home Assistant OS, without a companion VM. The [developer preview](https://github.com/TED-H-com/agentic-smart-home/pull/150) opens a read-only status screen in Home Assistant. It does not connect to devices or AI providers and is not a production release. See the [preview installation steps](agentic_smart_home/DOCS.md) for a disposable HAOS instance. For existing Hermes VM deployments, see the [legacy deployment docs](docs/DEPLOY.md).
