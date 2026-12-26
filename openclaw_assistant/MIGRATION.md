# 從原版移轉與還原

## 移轉前先備份

1. 在原版附加元件關閉自動啟動及自動更新，停止原版。確認工作結束後，在 Home Assistant 建立包含原版附加元件的備份並下載。
2. 在同一台 Home Assistant 安裝候選版，先維持停止及關閉自動啟動。原版和候選版雖然都使用 `openclaw_assistant`，Supervisor 會各自加上儲存庫識別碼。請用支援存取 `/addon_configs/` 的 Samba 或終端機工具，分辨原版和候選版各自的目錄。
3. 記下原版「設定」分頁的選項，並將兩邊的資料各保留一份。主機上的 `/addon_configs/<識別碼>_openclaw_assistant/` 對應各自容器的 `/config/`。包含隱藏檔，請用能保留權限、檔案時間及符號連結的工具複製，來源保留原樣。

## 複製與驗證

| 資料 | 移轉方式 |
| --- | --- |
| Add-on 選項 | 在候選版「設定」分頁套用原版值，確認時區、Gateway 存取方式及連接埠。Home Assistant 權杖與 SSH 私鑰用受保護的方式轉移。 |
| OpenClaw 設定、配對與帳號 | 複製整個 `/config/.openclaw/`，保留 `openclaw.json`、身分與認證資料。 |
| Skills 與記憶 | 複製原版 `/config/clawd`、自訂工作區和 `/config/.openclaw/skills`。工作區中的 `MEMORY.md`、`memory/` 及 Skills 一併保留。檢查自訂路徑及指向其他掛載的符號連結。 |
| SQLite 與排程 | Gateway 停止後，連同資料庫、現有 WAL/SHM 檔和舊排程資料一起複製整個狀態目錄。由新版 Gateway 執行資料遷移。 |
| 額外工具 | 依需要備份 `/config/keys/`、`/config/secrets/` 和其他使用者檔案。若工具設定仍指向原版 `/data/`，請用備份安全移轉檔案或更新路徑。Homebrew 與全域 npm 工具可按原版清單重裝。 |

在候選版的 **副本** 中先把 `openclaw.json` 的 `cron.enabled` 設為 `false`，並停用會立即接收或發出訊息的頻道。確認原版仍停止後，啟動候選版。用 `oc-gateway status` 檢查服務，確認模型設定、Skills、工作區記憶及排程清單。核對各排程的執行時間及通知對象，再於候選版中重新啟用排程與頻道。

從這個版本開始，附加元件也會安裝缺少的九個專屬技能目錄；已移轉的同名技能、內容及 OpenClaw 停用設定不會被專屬技能安裝器覆寫。用 `oc-wanderhan-skills status` 檢查，並參考[技能個別更新與備份](DOCS.md#個別更新與備份)。若回復後不想使用這些技能，請停用它們；還原時仍應保留一份升級後的技能資料。

## 升級失敗時回復

- **由原版移轉**。停止候選版，啟動原版。需要還原時，從 Home Assistant 內選擇先前下載、含原版附加元件的備份。確認原版資料及排程後恢復自動啟動。
- **在候選版內升級**。停止候選版，先複製並保留升級後的設定和工作區。從較早的 Home Assistant 備份一次還原附加元件版本及資料。原版 `0.5.99` 也保留於 `https://github.com/eric2100/OpenClawHomeAssistant#stable-0.5.99`。若將該分支加入商店，請依前述方式核對它獨立的資料目錄。
- **只有升級前的狀態封存檔**。候選版將封存檔寫入 `/config/.openclaw/upgrade-backups/`。`transition.json` 記錄目標版本、封存檔名與 SHA-256。比對雜湊，保留原始封存檔及目前的 `.openclaw` 目錄，再將封存檔解壓至空的替代目錄。使用受信任的原始封存檔，搭配對應的上一版映像和同時間點的工作區備份啟動。還原點之後的資料仍在先前留存的副本。

資料庫一旦遷移，較舊的 Gateway 可能無法讀取。請一起還原核心與對應資料。Home Assistant 備份是整個附加元件和工作區的復原依據，執行前請確認備份可讀並保留一份離線副本。
