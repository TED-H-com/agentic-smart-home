# Temperature read troubleshooting | 溫度讀取排解

**For the integration candidate in a disposable test installation.** This is not an installation guide or a support promise. The separate HAOS App preview is only a status page and does not connect to a sensor.

**適用於一次性測試環境中的整合候選版。** 這不是安裝指南或正式支援承諾。獨立的 HAOS App 預覽只顯示狀態，不會連接感測器。

## English

Once an administrator has configured the integration, go to **Settings → Devices & services → Agentic Smart Home**, then select the **Configure** gear. Check the sensor name and select **Read once**. You’ll see the value currently held by Home Assistant, not a new measurement requested from the device.

| What you see | What to do |
| --- | --- |
| No supported temperature sensors | In Home Assistant, check that the intended sensor has a name, is enabled and not hidden, and measures temperature, not a temperature difference. |
| No value is available | Check whether the sensor itself has a value in Home Assistant. Once it does, reopen **Configure** and choose **Read once**. No need to reselect the sensor. |
| The sensor or its label changed | Close the old prompt and reopen **Configure**. Check that the new prompt names the sensor you meant to read before confirming. |
| The saved sensor is no longer eligible, or the reading isn’t supported | Use **Reconfigure** in the integration entry menu to choose a supported sensor. Saving the choice does not take a reading. |
| A version is staged and Home Assistant asks to restart | Follow the native restart prompt once. If the response is unclear, check whether Home Assistant is back online rather than clicking Restart again. A download or prompt alone is not proof the new version is running. |

Removing the integration entry clears the current selection. Restoring an older Home Assistant backup can restore that selection; check it before confirming another read. Do not restore a whole backup just to retry a temporarily unavailable sensor.

### Report a test problem

Copy this template if a test still fails. An approximate time or “unknown” is fine.

```text
Home Assistant Core version:
Candidate version or commit:
Screen or action where it stopped:
Outcome (e.g. timed out):
Approximate elapsed seconds:
Expected next screen or result:
```

Before sharing, remove sensor names and values, household details, local addresses and paths, credentials, and tokens. Do not attach full backups or raw logs.

## 繁體中文

管理員完成整合設定後，開啟「設定 → 裝置與服務 → Agentic Smart Home」，再按「設定」齒輪。確認感測器名稱後，按「讀取一次」。畫面顯示的是 Home Assistant 目前保存的值，不會要求裝置重新量測。

| 畫面情況 | 處理方式 |
| --- | --- |
| 沒有可選的溫度感測器 | 在 Home Assistant 確認感測器已命名、啟用且未隱藏，並確認它量的是溫度，而不是溫差。 |
| 目前沒有可讀取的數值 | 先確認感測器在 Home Assistant 有值。恢復後重新開啟「設定」，再按「讀取一次」。不必改選感測器。 |
| 感測器或顯示名稱已變更 | 關閉舊提示，重新開啟「設定」。確認新提示顯示的是要讀取的感測器，再按確認。 |
| 感測器不再符合條件，或不支援這個讀值 | 從整合項目選單選「重新設定」，改選受支援的感測器。儲存選擇不會讀值。 |
| 新版已下載，Home Assistant 提示重啟 | 依原生提示確認一次。若結果不明，先確認 Home Assistant 是否已恢復連線，不要連按重啟。下載完成或顯示提示，不代表新版已在執行。 |

移除整合項目會清除目前的選擇。還原較舊的 Home Assistant 備份可能帶回原本的選擇，請在下次確認讀取前核對。不必為了暫時沒有數值而還原整份備份。

### 回報測試問題

如果測試仍失敗，可複製這份範本。時間填大約秒數即可，不知道就填「不確定」。

```text
Home Assistant Core 版本：
候選版版本或 commit：
停住的畫面或操作：
實際結果（例如逾時）：
約經過幾秒：
預期下一個畫面或結果：
```

分享前請移除感測器名稱與數值、家中資訊、本機位址和路徑、登入資料及權杖。請勿附上完整備份或原始記錄。
