# Agentic Home Installer

先做 HA 完整備份。這個一次性工具可寫入 HA 設定目錄，僅用於安裝整合與留存舊版。沒有 HA API 權限。每次在「設定」選動作並儲存，再按「啟動」，從「紀錄」檢查結果。完成後工具會停止。

1. `check` 只檢查本機檔案。確認有完整備份，停止其他更新工具。
2. `install` 從 GitHub 下載指定版本並逐檔比對，已安裝相同內容會略過。成功後重啟 HA。首次使用請到「裝置與服務 → 新增整合」選 Agentic Home Discovery，開啟側邊欄 Agentic Home。
3. `restore` 還原上一次安裝前的檔案。首次安裝要移除時，先移除整合項目。完成後重啟 HA，將選項改回 `check`。若檔案已由其他人修改，請改用 HA 備份。
4. 還原不會移除裝置、規則或逆轉實體動作。備份保存在設定目錄的 `.agentic-restore` 與 `.agentic-history-*`，請當成私密資料。更新 App 才會取得新版本清單。

## English

Make a full HA backup first. This one-shot app mounts HA configuration read/write for the integration and backups. It has no HA API access. Save an action in Configuration, select Start and check the Log. A normal run stops by itself.

1. Start with the local-only `check`. Stop other updaters before proceeding.
2. Select `install` to download the pinned GitHub release and verify each file. Identical files are skipped. Restart HA after success, then add Agentic Home Discovery under Devices & services and open Agentic Home in the sidebar.
3. Select `restore` to undo the last installation. Remove the integration entry first if undoing a first install. Restart HA and reset the option to `check`. For conflicting local changes, use your HA backup.
4. Restoring files leaves devices, rules and physical effects intact. Treat `.agentic-restore` and older `.agentic-history-*` directories under HA configuration as private. Update this app to receive a new pin.
