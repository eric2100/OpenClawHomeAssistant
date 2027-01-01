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

## 專屬技能

新版啟動時自動安裝以下九個台灣繁體中文技能。不覆寫既有同名目錄、檔案、符號連結及個人修改，也不需要額外下載套件。

| 技能 | 用途 |
| --- | --- |
| `ha-smart-manager` | Home Assistant、ESP32 藍牙代理、監視器、連線與自動化唯讀診斷 |
| `taiwan-stock-analyst` | 台股、ETF、期貨、法人、營收及行情摘要 |
| `system-security-guardian` | 機密保護、技能安全、Gateway、磁碟與備份檢查 |
| `bus-operation-assistant` | 客運營運、TPASS、對帳、油料、評鑑及公文 |
| `github-auto-maintainer` | 官方版本、分支、PR、Actions 及回歸測試維護 |
| `humanize-zh-tw` | 自然繁體中文、社群文字及公文潤飾 |
| `donghua-tracker` | 凡人修仙傳、仙逆、牧神記與鬥破蒼穹 |
| `vietnamese-southern-translator` | 台灣繁中與南越口語互譯 |
| `podcast-smart-player` | 核對最新集數、摘要及授權後播放，不改播舊集 |

### 安裝與啟停

在附加元件網頁終端機執行：

```sh
oc-wanderhan-skills status                   # 查看九個技能的檔案是否存在
oc-wanderhan-skills install                  # 安裝缺少的全部技能
oc-wanderhan-skills install ha-smart-manager # 只安裝指定技能（已存在則跳過）
openclaw skills list                         # 查看 OpenClaw 實際發現的技能
openclaw skills check                        # 檢查技能是否符合使用條件
```

技能預設可供模型發現，但既有代理程式的技能允許清單及個別停用設定仍然有效；工作區同名技能的優先順序也可能較高。請使用原生設定切換個別技能，不要用刪除目錄停用（缺少的目錄會於下次啟動重新安裝）。

```sh
oc-config snapshot before-skill-change
openclaw config set 'skills.entries.ha-smart-manager.enabled' false
openclaw config set 'skills.entries.ha-smart-manager.enabled' true
```

將名稱替換成要切換的技能。變更後建立新對話，並以 `openclaw skills check` 驗證；必要時重新啟動 Gateway。

### 個別更新與備份

原始版本位於映像的 `/usr/local/share/wanderhan-skills/`；持久版本位於 `/config/.openclaw/skills/`。新版附加元件不會自動覆寫既有技能，避免個人修改遺失。想換成新版映像所附的單一技能時，先以 `diff` 確認差異並備份該技能至技能目錄之外，再執行單一安裝。例如：

```sh
diff -u /config/.openclaw/skills/ha-smart-manager/SKILL.md \
  /usr/local/share/wanderhan-skills/ha-smart-manager/SKILL.md
# 確認要更換後，另執行以下三行；任一步失敗都停止。
backup="$(mktemp -d /config/skill-backup.XXXXXX)" &&
  mv -T -- /config/.openclaw/skills/ha-smart-manager "$backup/ha-smart-manager" &&
  oc-wanderhan-skills install ha-smart-manager
```

備份保留在 `$backup`，不要刪除。需要回復時將新版目錄移到另一個備份位置、把舊目錄移回原位，再檢查技能狀態。Home Assistant 的附加元件備份仍是整體還原依據。

### 建議官方技能（OpenClaw 2026.12.21）

這些官方技能定義由 OpenClaw 核心隨附，不另行複製或從第三方商店安裝。透過 `openclaw skills check` 確認實際可用性；未符合條件的項目可在 OpenClaw 技能介面檢查官方安裝指示，經確認後安裝缺少的依賴。

| 官方技能 | 使用前條件 |
| --- | --- |
| `mcporter` | 映像已內建 mcporter；MCP 服務需個別授權 |
| `healthcheck`、`skill-creator` | 無額外 CLI 依賴 |
| `weather` | 網頁查詢或 curl（映像已內建），需網路 |
| `github` | gh CLI、必要的 GitHub 授權 |
| `coding-agent` | 官方要求選擇加入，須安裝並授權 Codex、Claude Code 或 OpenCode，再啟用 `skills.entries.coding-agent.enabled` |
| `summarize` | summarize CLI |
| `blogwatcher` | blogwatcher CLI |
| `gog` | gog CLI 與 Google OAuth 授權 |
| `openai-whisper` | whisper CLI；本機模型需額外磁碟及運算資源 |
| `tmux` | tmux CLI |
| `nano-pdf` | nano-pdf CLI |

如需讓自行安裝的 Homebrew 或 npm 工具跨映像更新保留，請查看 `persist_brew_tools` 與 `persist_node_global` 選項。不要在正式系統未審查的情況下執行陌生安裝腳本，也不要把登入資訊填入技能檔案。技能是工作指示，不是沙箱或權限機制；HA、GitHub、Google、Telegram 等連線、排程、帳號及寫入操作仍依實際工具權限和使用者授權。這個技能包本身不增加權限、登入、背景排程或自動交易。

參考：[官方 Skills 設定](https://docs.openclaw.ai/tools/skills-config)、[官方技能 CLI](https://docs.openclaw.ai/cli/skills)、[核心版本技能原始碼](https://github.com/openclaw/openclaw/tree/v2026.12.21/skills)。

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

plan 只預覽。probe 沿用目前供應商、登入與執行環境設定，禁用工具後送出簡短測試，可能計費。run 依關鍵字將分析、文件、程式與 HA 工作送到 GPT-6.3 Astra，核心判定可轉用備援時使用 6.2 Astra。其他工作使用 DeepSeek V4 Flash，避免自動跨供應商傳送。可用 --mode daily 或 expert 指定。視窗上限依帳號與核心決定。每次為獨立工作，未變更原有聊天、Telegram、排程和預設模型。Telegram 由核心處理安全重試，送出結果不明時不強制重送。

排程呼叫 run 時加上 --job-key report-20261226-2030 等每時段唯一值。先登記再執行，失敗也保留，確認結果後才可換鍵重試。工作完成但暫存清理失敗時，仍輸出回答及記錄用量，並以離開碼 1 提醒先確認結果，不要直接重試。stats 只統計此入口已完成工作，未回報的用量以 0 計。磁碟警示時可執行 oc-cleanup 檢視清理選項。

啟動連續失敗八次後重試間隔延長至五分鐘。自動修復前會暫存有效 JSON，修復失敗且設定消失、變空或無法解析並未通過驗證時還原。若復原失敗或中斷、設定驗證無法啟動或逾時，會保留完整的原始設定於同目錄下的 .repair-*/original，並在日誌提示位置；確認備份可讀且停止 Gateway 後，再依移轉指南進行手動復原。這不會降級核心或還原 SQLite。
