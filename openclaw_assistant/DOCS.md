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

## 智慧分流（選用）

在附加元件終端機執行。僅使用可信任的工作內容，run 可呼叫現有工具並使用供應商額度。

```sh
printf '%s' '分析台股財報' | oc-smart plan
oc-smart probe
printf '%s' '說明 Python 的生成器' | oc-smart run --mode expert
oc-smart stats
```

plan 只預覽。probe 送出簡短測試，可能計費。run 依關鍵字將分析、文件、程式與 HA 工作送到 GPT-6.3 Astra，核心判定可轉用備援時使用 6.2 Astra。其他工作使用 DeepSeek V4 Flash，避免自動跨供應商傳送。可用 --mode daily 或 expert 指定。視窗上限依帳號與核心決定。每次為獨立工作，未變更原有聊天、Telegram、排程和預設模型。Telegram 由核心處理安全重試，送出結果不明時不強制重送。

排程呼叫 run 時加上 --job-key report-20261226-2030 等每時段唯一值。先登記再執行，失敗也保留，確認結果後才可換鍵重試。stats 只統計此入口成功工作，未回報的用量以 0 計。磁碟警示時可執行 oc-cleanup 檢視清理選項。

啟動連續失敗八次後重試間隔延長至五分鐘。自動修復前會暫存有效 JSON，修復失敗且設定消失、變空或無法解析並未通過驗證時還原。這不會降級核心或還原 SQLite，完整復原請依移轉指南操作。
