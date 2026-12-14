# Agentic Smart Home

## 繁體中文

在 Home Assistant 內選擇一個溫度感測器，只在你確認後讀取 Home Assistant 已有的數值一次。這不是即時測量，也不會控制裝置、連接 AI 或將讀值傳到外部服務。不需要另外安裝 HAOS App。

1. 安裝整合並依 Home Assistant 的提示重新啟動後，以管理員身分前往「設定 → 裝置與服務 → 新增整合」，搜尋 Agentic Smart Home，再選擇感測器。設定時不會讀值。
2. 在整合項目開啟「設定」，核對感測器名稱，再選「讀取一次」。

如果暫時沒有數值，稍後可以再次讀取，不用重新設定。如果已選感測器不再適用，請從整合項目的選單選「重新設定」。

要移除整合，先在「裝置與服務」刪除整合項目，再從原安裝來源（例如 Marketplace）解除安裝並依提示重新啟動。還原先前的 Home Assistant 備份可能會帶回當時的選擇；還原不會自動讀值。

## English

Choose one temperature sensor in Home Assistant. The integration reads the value already in Home Assistant once, only when you confirm. It does not request a fresh measurement, control devices, connect to AI, or send readings to an external service. No separate HAOS App is needed.

1. After installing and restarting if Home Assistant prompts you, sign in as an administrator and go to **Settings → Devices & services → Add integration**. Search for Agentic Smart Home and select a sensor. Setup does not read it.
2. Open **Configure** on the integration entry, check the name, then choose **Read once**.

If no value is available, try again later without changing your selection. If the saved sensor is no longer eligible, choose **Reconfigure** from the entry menu.

To remove the integration, first delete the entry in **Devices & services**. Then uninstall through the original installer (such as Marketplace) and restart if prompted. Restoring an older Home Assistant backup can bring back the earlier selection, but it does not trigger a reading.
