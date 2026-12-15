# Agentic Smart Home：HAOS 整合候選版

這是用來驗收的 Core 整合原始碼，不是已發佈的安裝來源。不需要既有 HAOS App，且不變更 App 預覽。第一個版本只提供一個操作：由管理員透過 Home Assistant 原生流程選擇溫度感測器，確認後讀取 Home Assistant 當前已保存的狀態一次。不控制裝置、不主動刷新、不傳送網路或模型，也不儲存讀值。

- 選擇器只使用實體登錄資料。可選來源必須已啟用、未隱藏，而且登錄類別為絕對溫度。名稱可以來自實體，或由 Home Assistant 以直接關聯裝置命名的主要實體；不因數值的單位相同而接受溫差。確認後也檢查該次讀到的狀態類別、有限十進位數及回報單位（°C、°F、K）。暫時無值不會撤銷選擇或自動重試。
- 保留選擇使用登錄身分，不用顯示名稱當授權。原生確認保留登錄名稱、關聯裝置和區域；實體指定的區域優先，未指定時用直接關聯裝置的區域。不宣稱支援所有裝置或完整重現選擇器的命名規則。一旦當前讀取提示的名稱與區域標籤改變，必須重新開啟確認。
- 放行前須在一次性原版 HAOS 重跑原生設定、明確讀取、刪除及版本生命週期，並核對當時使用的未修改程式及雜湊。目錄發佈、安裝體驗、支援版本與授權均尚待獨立驗收。Core 2026.12.2 是此階段的驗證目標，不是已宣告的相容範圍。

目前的 [HAOS App 預覽](../../README.md) 和 [通路驗收](../../docs/HAOS-INSTALL-ACCEPTANCE.md) 不變。

## 分發封裝排演（不發佈）

從包含排演檔案的固定 commit 產生本機 ZIP 與 SHA-256 清單：

```sh
python3 scripts/rehearse-haos-source.py "$(git rev-parse HEAD)" /tmp/ash-source-rehearsal.zip
```

ZIP 模擬 GitHub 原始碼封存的外層資料夾；不是 GitHub Release 附件，也不是安裝來源。內容只有同一 commit 的五個整合檔案，以及獨立的雙語 README 和最小 `hacs.json`。現有 App、測試和工具不會進包。指令不會上傳、建立標籤或改動現有套件。

正式驗收必須另外核對 GitHub 實際提供的標籤封存（含是否被 `export-ignore` 省略），並重新驗證核准後的文件／支援連結、授權、版本門檻及實際安裝。此排演保留候選 manifest 的開發文件網址，刻意不填寫未驗證的相容版本，也不宣稱 HACS、hassfest 或 Marketplace 通過。

若已有獨立整合來源的 Git ZIP，可用同一個排演 commit 核對檔名和每個檔案的 SHA-256（不解壓到磁碟）：

```sh
python3 scripts/rehearse-haos-source.py --verify-source-zip <排演完整commit> <來源ZIP路徑>
```

先確認被驗證的來源標籤確實指向已審核的獨立整合 commit；本指令不會檢查遠端標籤。GitHub 產生的 ZIP 壓縮位元組可能變動，不用本機排演 ZIP 的整包雜湊比對。此核對只適用於排演的七個檔案；正式內容（含授權、品牌或 manifest 更新）須用核准的新版檔案清單重新驗證。
