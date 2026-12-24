# 舊線封存

這個專案目前開發 [HAOS 原生版](../README.md)。前一版採用官方 HAOS 加獨立 Hermes VM，[部署指南](DEPLOY.md) 仍保留，並非原生版的安裝步驟。

舊產品（USB 安裝自製主機 OS、Controller／Bridge／Runner、內嵌 HAOS VM、0.11.1 候選）完整保留在：

- 標籤 `archive/agentic-host-os`（與封存當日的 `main` 相同，commit `b96fe757895080fafdc7b900fb833643ad57d591`）
- 標籤 `archive/os-appliance-v0.11.1`

請保留這兩個標籤。要查舊安裝器、合約測試或 ISO 建置流程，請用 `git switch --detach refs/tags/archive/agentic-host-os` 查看封存版本，不要把它們再合併回新主線。

## Archived installer

Both `archive/agentic-host-os` and `archive/os-appliance-v0.11.1` are tags at `b96fe75`. Keep both tags. Use a detached checkout to review the former host OS, installer and ISO build. Keep that code out of the native HAOS branch.
