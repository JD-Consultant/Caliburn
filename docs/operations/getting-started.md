# 第一次使用 Caliburn

用 Docker 在自己的電腦開啟 Caliburn，先試下載一份 PDF。要讓 AI 訪談員工，再設定 OpenAI API 金鑰。以下指令在同一個終端機執行，適用於 PowerShell、macOS 和 Linux。

## 1. 準備環境與設定

安裝 Git，並啟動可執行 Linux 容器的 Docker。執行 `docker compose version` 確認 Compose 版本為 2.24.0 以上。Windows 和 macOS 可用 Docker Desktop，Linux 也可用 Docker Engine 加 Compose 外掛。[Docker 安裝說明](https://docs.docker.com/compose/install/)

下載專案後，複製範例設定檔並建立放置本機設定的資料夾。

```sh
git clone https://github.com/JD-Consultant/Caliburn.git
cd Caliburn
cp .env.compose.example .env
mkdir .local
```

用文字編輯器開啟專案根目錄的 `.env`，把 `CALIBURN_POSTGRES_PASSWORD` 的範例值換成自己的密碼並儲存。這個密碼也用在連線網址裡，建議只用英文字母、數字、連字號或底線。預設只有本機可以連線，應用程式使用 `8101`、PostgreSQL 使用 `55441`、Qdrant 使用 `6335`。如果連接埠已被占用，可在同一份檔案改對應的值。[設定範例](../../.env.compose.example)

## 2. 建置、初始化與啟動

在有 `compose.yaml` 的專案根目錄依序執行。第一行會建置應用程式、啟動 PostgreSQL 與 Qdrant，再建立資料表。第一次需要網路下載映像檔、鎖定版本的套件，以及 PDF 使用的 Chromium 和中文字型。

```sh
docker compose run --rm --build app python -m caliburn.migrate upgrade head
docker compose up -d --wait
```

1. 開啟 [Caliburn](http://127.0.0.1:8101)，在「職務檔案」選「建立工作區」。
2. 輸入測試用的受訪者姓名，選「建立並開啟」。
3. 在「職務說明書」選「下載 PDF」圖示。窄螢幕先切到「JD」分頁。開啟下載的 `job-description.pdf`，新工作區的 JD 欄位尚未填寫。

沒有啟用 AI 時，網頁訪談與 JD 編修目前無法使用，仍可開啟工作區和下載已儲存的 JD。若網頁打不開，用 `docker compose ps` 查看三個服務的狀態，或用 `docker compose logs --tail 100 app` 查應用程式的啟動訊息。使用預設連接埠時也可開啟[健康檢查](http://127.0.0.1:8101/api/health)或 [API 文件](http://127.0.0.1:8101/api/docs)。

用完可執行 `docker compose stop`。資料留在 Docker 管理的儲存空間。下次在同一個專案目錄執行 `docker compose up -d --wait` 即可，請沿用預設專案名稱 `caliburn-rebuild`。

## 3. 啟用 AI 訪談

準備能使用範例所選模型的 OpenAI API 金鑰。送出訪談後，顧問會將回答及撰稿所需的工作資料傳至 OpenAI，模型呼叫會依帳戶方案計費。[管理 OpenAI API 金鑰](https://platform.openai.com/api-keys)

先從專案根目錄複製顧問設定。

```sh
cp apps/backend/agent.example.json .local/agent.json
```

用文字編輯器新增 `.local/app.env`，貼上這三行，只將 `YOUR_OPENAI_API_KEY` 換成你的金鑰。保留第二行的 `${CALIBURN_POSTGRES_PASSWORD}`，Compose 會帶入根目錄 `.env` 的密碼。請將金鑰留在本機，不要寫入顧問設定或提交到 Git。

```dotenv
CALIBURN_REBUILD_AGENT_CONFIG=/opt/caliburn/local/agent.json
CALIBURN_REBUILD_AGENT_CHECKPOINT_CONNINFO=postgresql://caliburn:${CALIBURN_POSTGRES_PASSWORD}@postgres:5432/caliburn?options=-csearch_path%3Dagent_checkpoints
OPENAI_API_KEY=YOUR_OPENAI_API_KEY
```

以下指令會建立保存訪談進度的資料表，並重新啟動應用程式以載入設定。

```sh
docker compose exec postgres psql -U caliburn -d caliburn -c "CREATE SCHEMA IF NOT EXISTS agent_checkpoints"
docker compose run --rm app python -m caliburn.migrate upgrade head --with-checkpoints
docker compose up -d --force-recreate --no-deps --wait app
```

重新整理工作區，在「訪談」輸入一件平常負責的事並送出，收到顧問回應後即可繼續。訪談回合結束後，也可以在「職務說明書」修改欄位、儲存，再下載 PDF。範例使用的模型和插件列在本機的 `.local/agent.json`。若要更換模型，請確認帳戶權限以及新模型支援的推理等級與輸出上限。[顧問設定範例](../../apps/backend/agent.example.json) · [顧問設定](../../apps/backend/src/caliburn/modules/agent/README.md#明示設定)

## 4. 準備公版檢索

想讓顧問參考職能基準時，需自行取得可用的來源 PDF 或符合規格的 OCS JSON，並準備固定版本的 BGE-M3、BGE-reranker-v2-m3 模型權重。按預設設定將權重快取放在 `.local/models`，用選好的來源建立 `occupation_references_selected` Qdrant 索引並確認已就緒。一般訪談可以先開始，安裝過程不會下載公版資料或權重，也不會建立索引。[來源與索引準備步驟](rag.md) · [Docker 公版設定](../../docker/reference.json)

顧問設定範例已選取 `job_reference` 插件。可在第一次啟用前移除 `.local/agent.json` 中的 `caliburn.bundles.job_reference` 項目，暫時隱藏公版查讀工具。

更新與備份請見[操作手冊](README.md)，直接在本機修改程式請見[原生開發](native-development.md)。
