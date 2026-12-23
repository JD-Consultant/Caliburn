# Caliburn 操作手冊

標準部署包含一個 FastAPI 應用程序、PostgreSQL 與 Qdrant。首次部署沿[快速開始](getting-started.md)，原生開發沿[開發初始化](native-development.md)，來源與索引維護沿[公版操作](rag.md)。

## 啟停與狀態

在放置 `compose.yaml` 的安裝資料夾操作。

```powershell
docker compose up -d --wait
docker compose ps
docker compose logs --tail 100 app
docker compose stop
```

已有根 pnpm 依賴時，可用 `pnpm docker:up`、`pnpm docker:status`、`pnpm docker:stop`。停止容器不刪 volumes；不要以刪 volume 作一般故障修復。原生開發使用 `pnpm dev`，正式同源模式使用 `pnpm build` 後 `pnpm start`，詳見[原生開發](native-development.md)。

`pnpm app:status` 對原生後端設定作唯讀診斷，不啟動模型或遷移；Docker 狀態則以 Compose 及應用 health 核對。容器健康不保證公版來源、索引、權重與模型憑證可用。

## 設定與載入

| 檔案／環境 | 責任 |
|---|---|
| 根 `.env` | 填入 `OPENAI_API_KEY` 啟用顧問。可選填資料庫密碼、連接埠和掛載位置。預設僅本機可連線，Web、PostgreSQL 與 Qdrant 分別使用 `8101`、`55441`、`6335`。[設定範本](../../.env.compose.example) |
| 根 `.local/agent.json` | 可選。需要更換模型或工具時，將[顧問範例](../../apps/backend/agent.example.json)複製到這裡再修改。只填金鑰時，應用優先讀這個檔案，省略則用映像內建的範例。 |
| 根 `.local/app.env` | 進階設定。此處明示的 `OPENAI_API_KEY`、`CALIBURN_REBUILD_AGENT_CONFIG` 與 `CALIBURN_REBUILD_AGENT_CHECKPOINT_CONNINFO` 優先於預設值，可沿用原部署的顧問與保存點。可用 `CALIBURN_APP_ENV_FILE` 改位置。 |
| 根 `.local/` | 唯讀掛入容器 `/opt/caliburn/local`，供自訂顧問設定與公版模型快取使用。可用 `CALIBURN_LOCAL_DIRECTORY` 改位置。 |
| `docker/reference.json` | 容器公版設定；可用 `CALIBURN_REFERENCE_CONFIG_FILE` 指向另一份。容器 Qdrant 位址是 `http://qdrant:6333`。 |
| `apps/backend/.env` | 原生後端環境，由根 launcher 透過 uv 載入，與根 Compose `.env` 分開。 |

在 Linux 上，Docker 自動建立的 `.local/` 可能由 root 擁有。若要加裝模型或自訂顧問，首次啟動前可用自己的帳號建立這個目錄。若已啟動，亦可用 `CALIBURN_LOCAL_DIRECTORY` 指向自己可寫的目錄。需要自訂環境檔時，用 `CALIBURN_APP_ENV_FILE` 指定其位置。

應用在啟動時載入設定。改了環境變數後執行 `docker compose up -d --wait`，只改了掛載的 JSON 時執行 `docker compose restart app`。終端機若已設定 `OPENAI_API_KEY`，Compose 會優先使用該值。要改用根 `.env` 的金鑰，先清除終端機裡的同名變數。

若想停用預設顧問，清除金鑰後重新套用環境設定。進階設定也可在 `.local/app.env` 明設 `CALIBURN_REBUILD_AGENT_CONFIG=` 留空，保留既有保存點連線，讓日後刪除工作區時仍能清理進度。[顧問工具與版本設定](../../apps/backend/src/caliburn/modules/agent/README.md#明示設定)

## 更新與備份

更新前先執行 `docker compose stop app` 並暫停索引維護。備份同一時點的 PostgreSQL 資料（含訪談保存點）與 Qdrant 快照，另存來源 JSON／PDF、模型版本及設定檔。若使用獨立保存點資料庫，也要一起備份。切換公版索引前請確認舊引用的來源可回讀。

新安裝自動產生的資料庫密碼保存在 `postgres_credentials` 卷（Docker 預設名稱為 `caliburn-rebuild_postgres_credentials`）。請將這個卷或原密碼與資料庫配對備份，限制含密碼與 API 金鑰的備份存取權。沿用舊部署時，保留根 `.env` 的原 `CALIBURN_POSTGRES_PASSWORD`、既有 `.local/app.env`、顧問設定與原資料卷。

**使用完整安裝包時**，請將新版 ZIP 解壓到新的資料夾，複製原有的 `.env`、`.local/` 及自訂設定到新資料夾。沿用原 Compose 專案名稱，才能讀到原來的資料卷。若舊版的 `compose.override.yaml` 指定了舊版應用映像，請先檢查並移除其中的舊版映像設定。

在新資料夾執行以下指令，載入新版應用映像、更新資料服務並升級既有資料庫。完成後，Windows 雙擊 `start.cmd`，Linux x86-64 執行 `sh start.sh`。

```powershell
docker load -i caliburn-app-linux-amd64.tar.gz
docker compose pull postgres qdrant
docker compose run --rm app python -m caliburn.migrate upgrade head --with-checkpoints
```

**使用輕量安裝包或原始碼時**，取得新版 Compose 與對應設定後，輕量安裝包使用者在有 GHCR 讀取權限的 Docker 環境執行 `docker compose pull`。從原始碼建置時執行 `docker compose build app`。兩種方式接著都要執行上方的遷移指令，再以 `docker compose up -d --wait` 啟動。

遷移命令會升級業務資料表並初始化或升級訪談保存點，即使上一版尚未啟用 AI 也可使用。自訂保存點連線時，先在目標資料庫備妥指定的 schema。遷移只適用本專案支援的資料格式。職務說明書改為 iCAP 結構的 `0010_jd_icap_structure` 不轉換舊內容：資料庫已有職務說明書時，遷移會停止並保留原資料；請改用新的資料庫，或先在舊版刪除既有工作區再升級。若更新包含不相容的工具或訪談流程，原有未完成輪次只能用相容的 `resume_version` 接續。[相容版本與恢復](../../apps/backend/src/caliburn/modules/agent/README.md#明示設定)

## 查閱 AI 執行原件

從 Web 的處理紀錄定位 Workspace 與 Turn，再查看保存的模型步驟、公開訊息、工具參數／結果及用量。API 位於 `/api/workspaces/{workspace_id}/agent`；具體查讀端點見 [Agent HTTP](../../apps/backend/src/caliburn/modules/agent/README.md#http-與部署)。這些查讀不啟動模型。

公開查讀投影不等於完整 provider 帳單或所有外送原件；缺用量及未保存結果維持未知。比較實際 Context、完整原生保存或資料庫內容時須沿官方公開接口及各 owner 的固定版本查詢，不用目前最新內容冒充當輪輸入，也不傾倒秘密、不透明推理或員工正文到一般日誌。

## 常見問題

| 現象 | 核對順序 |
|---|---|
| 應用未啟動 | 用 `docker compose ps -a` 與 `docker compose logs --tail 100 app postgres` 查失敗服務。若連接埠已被占用，在根 `.env` 改對應設定後重新啟動。若資料庫需要升級，依上節備份與遷移。 |
| 沿用原資料庫時缺少密碼 | 還原 `postgres_credentials` 卷，或將原密碼設回根 `.env` 的 `CALIBURN_POSTGRES_PASSWORD`。若兩者均已遺失，需要由既有資料庫管理者重設密碼。 |
| 顧問不可用 | 檢查金鑰是否填入且 API 帳戶可使用所選模型，並重新套用設定。自訂部署也要核對顧問 JSON 路徑、工具依賴與保存點資料表。 |
| 公版搜尋不可用 | collection／manifest、既有模型 cache、固定權重版本、容器掛載及公版配置；不以健康端點成功推定已建索引。 |
| PDF 不可用 | 原生模式的字型與 Chromium；Docker build 是否完整；失敗不視為空 PDF。 |
| 訪談中斷 | 先查同一 Turn 的保存狀態，再明確恢復或取消；HTTP／SSE 斷線不等於取消。 |
| JD 寫入衝突／結果未知 | 保留草稿，重讀版本及內容後核對；不偷偷換版、自動重套 patch 或宣稱未保存。 |
| Workspace 刪除失敗 | 可能已刪業務資料但仍有待清 Checkpoint；以同一 Workspace ID 重試清理。 |

服務僅供本機使用，沒有登入或多租戶權限；信任與外送限制見[交付邊界](../architecture/delivery-and-operations.md#4-信任與權限邊界)。
