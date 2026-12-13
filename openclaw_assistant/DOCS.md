# OpenClaw Assistant－流浪翰自製加強版

## 安裝

1. 確認 Home Assistant OS 使用 `amd64` 或 `aarch64`。Raspberry Pi 4 或 5 請使用 64 位元的 Home Assistant OS。
2. 開啟 Home Assistant 的「設定 → 附加元件 → 附加元件商店」。
3. 在右上角「⋮ → 儲存庫」加入 `https://github.com/eric2100/OpenClawHomeAssistant#candidate`。
4. 選擇「OpenClaw Assistant－流浪翰自製加強版」，依序按下「安裝」和「啟動」。候選版分支會在必要測試通過後建立。

原版使用者請先停止原版附加元件並下載備份。原版和候選版有各自的資料目錄，而且預設 Gateway 連接埠相同。

## 首次設定

1. 按「開啟網頁介面」。在頁面內的終端機執行 `openclaw onboard`，依精靈設定模型提供者。
2. 執行 `oc-gateway status` 確認服務已啟動，再點「開啟 Gateway 網頁介面」。若要把終端機放大，可點「開啟全頁終端機」。
3. 若介面要求權杖，請在自己的終端機執行 `jq -r '.gateway.auth.token' /config/.openclaw/openclaw.json` 查詢。請妥善保存權杖。
4. 新瀏覽器首次連線時，在終端機執行 `openclaw devices list` 查詢待核准的裝置，再用 `openclaw devices approve <requestId>` 核准自己的裝置。

僅在 Home Assistant 內使用時，可將附加元件的「存取模式」設為「僅限本機」。若需從手機或區域網路開啟 Gateway，可依「存取設定指南」設定 HTTPS。使用內建代理時，點「下載 CA 憑證」並在裝置信任憑證。詳見 [HTTPS 存取設定](../DOCS.md#method-a--built-in-https-proxy-lan_https--recommended) 和 [安全說明](../SECURITY.md)。

## 設定與疑難排解

在附加元件首頁點「健康與診斷」，查看 Gateway 的就緒狀態、排程的執行紀錄和 Telegram Bot API 的連線結果。Gateway 與 Telegram 的成功時間從本次附加元件啟動後開始記錄。Telegram 採用唯讀的 Bot API 驗證，實際訊息到達情形請查對話紀錄。

在附加元件的「設定」分頁調整時區、網路存取、連接埠及其他選項。台灣可使用 `Asia/Taipei`。保留原版設定鍵，便於檢查和移轉既有設定。更多使用方式見[完整技術文件](../DOCS.md)。

## 從原版移轉與回復

請依[設定、Skills、記憶及排程移轉指南](MIGRATION.md)備份、確認原版與候選版的資料位置，並測試回復。
