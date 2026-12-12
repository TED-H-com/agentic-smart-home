# Agentic Smart Home

想在原版 Home Assistant OS 裡用 AI 管理家裡，不必先架第二台 VM。Agentic Smart Home 正朝這個方向開發：從 Home Assistant 開啟，先看懂連線狀態，再由你決定哪些設備可以讀取或操作。

**目前是開發預覽，尚未發佈正式版。** [HAOS 原生預覽 PR #150](https://github.com/TED-H-com/agentic-smart-home/pull/150) 只有安裝與唯讀狀態頁，不連設備、不接模型、不改設定。已在隔離的原版 HAOS 18.4 驗證 [amd64 瀏覽器流程](https://github.com/TED-H-com/agentic-smart-home/actions/runs/48982570925/job/150658625523) 及 [arm64 安裝、入口、重啟與移除](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49007619516/job/150738825753)。驗證使用測試分支，並不代表正式發佈或預設來源已驗證。

### 我該從哪裡開始？

- **第一次看到這個專案：** 不用建 VM 或設定 MCP。等正式預覽發佈後，再從這裡取得安裝方式。
- **想協助測試：** 看 [開發預覽操作與驗收](agentic_smart_home/DOCS.md)，只在隔離的 HAOS 測試機操作。
- **已經在跑 Hermes VM：** [舊版部署指南](docs/DEPLOY.md) 和 [MCP 權限說明](ha-mcp/README.md) 仍保留。這不是新版的安裝前提，也不需要為了新版先遷移。
- **找更早的自製 Host OS：** 見[封存說明](docs/ARCHIVE.md)。

## English

Agentic Smart Home is being redesigned as an app for stock Home Assistant OS, without a companion VM. The [developer preview](https://github.com/TED-H-com/agentic-smart-home/pull/150) opens a read-only status screen in Home Assistant. It does not connect to devices or AI providers and is not a production release. For existing Hermes VM deployments, see the [legacy deployment docs](docs/DEPLOY.md).
