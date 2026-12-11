# 開發預覽 / Developer preview

僅在可拋棄的原版 Home Assistant OS 測試機上驗證。請勿當成正式版本安裝。

1. 在 **設定 → Apps → App 商店** 新增測試分支的儲存庫：`https://github.com/TED-H-com/agentic-smart-home#haos-native-ingress-preview`。
2. 若商店未顯示實驗版本，在使用者設定開啟進階模式；找到 Agentic Smart Home，按「安裝」再「啟動」。
3. 用管理員帳號按「開啟 Web UI」，或打開「顯示在側邊欄」後點選 App。
4. 畫面應顯示「App 已啟動」，而非「已連接設備」。如失敗，先在 App 資訊頁查看日誌。不需設定權杖、公開連接埠或啟用主機權限。
5. 停止再啟動後應可重新開啟；解除安裝不應影響既有設備或自動化。

This experimental app only serves a read-only setup/status screen through Home Assistant Ingress. There is no account setup, device access, external agent connection, persistent state, or VM to configure.
