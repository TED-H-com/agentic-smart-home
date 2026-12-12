# 舊線封存

這個專案目前開發 [HAOS 原生版](../README.md)。前一版採用官方 HAOS 加獨立 Hermes VM，[部署指南](DEPLOY.md) 仍保留，並非原生版的安裝步驟。

舊產品（USB 安裝自製主機 OS、Controller／Bridge／Runner、內嵌 HAOS VM、0.11.1 候選）完整保留在：

- 分支 `archive/agentic-host-os`（與封存當日的 `main` 相同，commit `b96fe757895080fafdc7b900fb833643ad57d591`）
- 標籤 `archive/os-appliance-v0.11.1`

不要刪這條分支或這個標籤。要查舊安裝器、合約測試或 ISO 建置流程，請 checkout 那條線，不要把它們再合併回新主線。