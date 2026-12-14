# 裝置唯讀：先選，再讀

**本階段是離線原型，不會出現在目前的 HAOS 預覽。** 只用兩個模擬的感測器，沒有家庭資料、模型、網路、持久儲存或 Home Assistant 權杖。

## 使用者操作與驗收

1. 剛進到 App 時不要讀任何裝置；「已連線」和「已授權讀取裝置」是兩件事。
2. 明確選定一個測試感測器並儲存後，只能查詢該感測器。測試追蹤來源呼叫：同一個測試裡的未選裝置應保持零次查詢，不能先讀取全部再隱藏。
3. 撤銷或更換選擇會停止舊裝置的新查詢，立即將進行中的請求標記為已撤銷，即使來源無法立即取消；稍後返回的舊資料一律丟棄。已從來源完成的讀取不能回收；App 不得顯示或保留過期的回應。
4. 斷線清空這個原型的工作階段授權；重新連線後需重新選擇。連線失敗或授權不明時不應回退到廣泛的讀取權限。

## 真實來源的下一道關卡

- [Home Assistant Core 代理](https://contributors.home-assistant.io/apps/guides/communication/)以管理員權限運作；此原型不開啟該 API，也不引入 Supervisor、長期權杖或宿主掛載。
- [官方 MCP 資源](https://www.home-assistant.io/integrations/mcp_server/#resources)的 Assist 曝露設定不是這個 App 的獨立清單。請勿讀取整份裝置快照後才過濾。
- 下一個 PR 應先證明真實介面可逐一查詢，而且權限會在查詢前限制。用隔離 HAOS 和測試裝置驗證使用者角色與撤銷，並確認程式不列舉或讀取清單之外的資料。若平台無法表達足夠狹窄的權限，保持未連線狀態，不用管理員權杖替代。真實來源也必須有明確的查詢逾時和資源清理，不能依賴來源立即回應取消。
- 發佈前需由非作者沿實際操作路徑驗證。以下是隔離測試的證據，不是已發佈功能。

## 隔離 HAOS 已驗證的行為

- [HAOS 18.4／Core 2026.12.2（amd64）](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49044304165/job/150857836292)：非擁有者的 Home Assistant 管理員能設定和移除測試授權，一般帳號不能。同一個原生設定表單在 1440 px 英文與 390 px 繁體中文畫面，都可以依感測器名稱選取並儲存。
- [重啟與還原測試](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49049272807/job/150874130306)：撤銷後正常重啟，不會恢復測試授權。還原撤銷前的 Core 設定備份，會恢復舊的設定項目。這一輪只觀察設定是否回來。

- [還原後實際按鈕測試](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49094202880/job/151017323351)：同一個舊授權在新的 Core 程序載入；從啟動到開啟、取消表單，測試程式都沒有讀取。按下英文介面的「Read once」才查詢所選感測器一次，未查詢另一個測試感測器。暫時沒有數值時顯示提醒，不重新授權或自動重試。這一輪未驗證繁中讀取結果畫面。

- [原生改選流程](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49145125669/job/151178893747)：從現有整合的「Reconfigure／重新設定」改選，不需移除或重裝。英文 1440 px、繁中 390 px 都使用原有設定項目；舊確認畫面不能讀取。重新確認後只查詢新選擇一次。測試僅用模擬感測器。

- [原生 Template 測試感測器](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49170296826/job/151259283084)：Core 透過內建 Template 功能建立並登錄一個固定值溫度感測器。管理員可依名稱選取；畫面上另有一個沒有登錄身分的溫度狀態，不會出現在可選清單。開啟和取消確認都不讀取，按下「Read once」後才查詢選定來源一次。
- [同名感測器的區域辨識](https://github.com/TED-H-com/agentic-smart-home/actions/runs/49176525583/job/151279195403)：兩個模擬來源都叫 Temperature，原生選擇器用區域區分，390 px 英文確認畫面也保留所選區域。區域和名稱來自登錄資料，不需讀值；一次確認只查走廊來源一次，辦公室和其他未選測試來源皆為零。名稱只是提示，授權仍綁定原本的登錄身分。

這兩輪都在一次性 HAOS 以固定合成值測試；不代表實體感測器、任意 Template、重新命名、區域變更後的舊確認、跨語言區域提示或安裝流程已驗證。

## 接上真實裝置前

第一版只在管理員明確發起時讀取當下選定的裝置。不因啟動、重啟或還原而自動讀取，也不傳送給模型。還原帶回的選擇不能算成新的讀取指示。隔離測試已驗證這個流程。接上真實來源前，還要驗證名稱和數值只顯示為純文字，不產生連結或媒體，並檢查瀏覽器是否嘗試對外連線。現有預覽不含裝置讀取、Marketplace 安裝或模型連線。

## 安裝路徑

目前的 [HAOS App 預覽安裝路徑](../README.md) 不變。[Marketplace 不接受包含 HAOS App 的儲存庫](https://contributors.home-assistant.io/marketplace/reference/repository-structure/#types-the-marketplace-does-not-install)，因此同一個 GitHub URL 不能同時作為這個 App 和 Marketplace 整合的受支援安裝來源；新增 Marketplace 描述檔也不能解決。

先把一次原生整合安裝當成候選流程，不預設使用者需要再裝一個 App。不變更目前的來源、不新增發佈來源，直到在乾淨 HAOS 驗證首次設定、更新和移除，再決定發佈方式。
