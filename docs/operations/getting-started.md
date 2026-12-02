# 第一次使用 Caliburn

使用發行版安裝包和 Docker，在自己的電腦上開始訪談並保存進度。AI 訪談需要 OpenAI API 金鑰，也可以先將金鑰留白，建立工作區、查看 JD 或試下載 PDF。

## 1. 準備環境與設定

預建映像的目標平台為 Linux x86-64（`linux/amd64`）。啟動可執行此類容器的 Docker，執行 `docker compose version` 確認 Compose 版本為 2.24.0 以上。[Docker 安裝說明](https://docs.docker.com/compose/install/)

下載並解壓 [Caliburn 安裝包（ZIP）](https://github.com/JD-Consultant/Caliburn/releases/latest/download/caliburn-docker.zip)。將解壓後的檔案放在要長期使用的資料夾，保留其中的目錄結構。更新既有安裝時請沿用原來的 `.env`，依[更新與備份](README.md#更新與備份)操作。

用文字編輯器開啟與 `compose.yaml` 同一層的 `.env`。若檔案總管看不到它，先顯示隱藏檔。找到以下一行，在等號後填入可使用預設模型的金鑰並儲存。

```dotenv
OPENAI_API_KEY=
```

請將這份檔案留在本機。送出訪談後，顧問會將回答及撰稿所需的工作資料傳至 OpenAI，費用依 API 帳戶用量計算。[管理 OpenAI API 金鑰](https://platform.openai.com/api-keys) · [查看顧問設定範例](../../apps/backend/agent.example.json)

## 2. 下載映像並啟動

在有 `compose.yaml` 的資料夾開啟終端機，執行以下指令。第一次需要網路下載映像，應用映像已包含 PDF 使用的 Chromium 和中文字型。Docker 會為新資料庫產生密碼、建立資料表並啟動服務。

```sh
docker compose up -d --wait
```

開啟 [Caliburn](http://127.0.0.1:8101)，在「職務檔案」選「建立工作區」，輸入受訪者姓名並選「建立並開啟」。若先試用無金鑰模式，可在「職務說明書」選「下載 PDF」，窄螢幕先切到「JD」分頁。新工作區匯出的 `job-description.pdf` 欄位是空白的。

若網頁打不開，先執行 `docker compose ps -a` 查看服務狀態。使用預設連接埠時，還可開啟[健康檢查](http://127.0.0.1:8101/api/health)或 [API 文件](http://127.0.0.1:8101/api/docs)。連接埠衝突或服務啟動失敗時可查[操作手冊](README.md#常見問題)。

### 無法從映像登錄站下載應用時

從安裝包同一版的 [GitHub Releases](https://github.com/JD-Consultant/Caliburn/releases) 下載 `caliburn-app-linux-amd64.tar.gz`，放進安裝資料夾。若資料夾中尚無 `compose.override.yaml`，將隨附的 `compose.local-image.yaml` 重新命名為 `compose.override.yaml`。Compose 每次啟動都會自動讀取這份設定。

```sh
docker load -i caliburn-app-linux-amd64.tar.gz
docker compose up -d --wait
```

第一行載入應用映像，每版只需執行一次。第二行從 Docker Hub 下載所需的 PostgreSQL 與 Qdrant 映像並啟動服務。

若已有自訂的 `compose.override.yaml`，保留原檔和隨附檔名。在啟動、遷移與更新指令的 `docker compose` 後加上 `-f compose.yaml -f compose.override.yaml -f compose.local-image.yaml`，即可同時套用自己的設定與這一版的本機映像。[Docker Compose 檔案合併規則](https://docs.docker.com/compose/how-tos/multiple-compose-files/merge/)

## 3. 開始 AI 訪談

已填入金鑰時，直接在「訪談」輸入一件平常負責的事並送出，例如「每週一我會彙整各門市的退貨原因」。收到顧問回應後可繼續補充工作內容。訪談回合結束後，也可以在「職務說明書」修改欄位、儲存，再下載 PDF。

如果安裝時將金鑰留白，現在可填入根目錄 `.env` 的 `OPENAI_API_KEY`，再執行 `docker compose up -d --wait` 並重新整理網頁，即可開始訪談和網頁編修。要更換模型或調整顧問可用的工具，請見[進階設定](README.md#設定與載入)。

用完後可執行 `docker compose stop`。下次在同一個目錄執行 `docker compose up -d --wait`，再開啟同一份職務檔案，即可查閱已保存的訪談和 JD。請沿用首次安裝的 Compose 專案名稱（預設 `caliburn-rebuild`），讓 Docker 掛載原有的資料卷。

## 4. 準備公版檢索

一般訪談可先開始。若要讓顧問查找公版職能基準，請準備來源 PDF 或符合規格的 OCS JSON，將固定版本的 BGE-M3 與 BGE-reranker-v2-m3 權重放進 `.local/models` 的模型快取，建立並驗證 `occupation_references_selected` 索引。詳細來源與索引步驟見[公版操作](rag.md)與 [Docker 公版設定](../../docker/reference.json)。

## 從原始碼安裝

若要使用自行修改的程式或在本機建置映像，請準備 Git 與 Docker，執行以下指令取得原始碼與設定範本。

```sh
git clone https://github.com/JD-Consultant/Caliburn.git
cd Caliburn
cp .env.compose.example .env
```

在 `.env` 填入自己的 `OPENAI_API_KEY` 後，執行下列指令建置並啟動。第一次建置還會下載套件、Chromium 和中文字型。接著開啟 [Caliburn](http://127.0.0.1:8101)。

```sh
docker compose up -d --build --wait
```

更新與備份請見[操作手冊](README.md)，直接在本機修改程式請見[原生開發](native-development.md)。
