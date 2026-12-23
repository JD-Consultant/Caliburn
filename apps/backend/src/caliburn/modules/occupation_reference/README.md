# 職業公版參考模組

`occupation_reference` 管理職業公版（OCS）的 PDF 轉換、固定來源、向量索引、搜尋與回讀。它有兩個使用者：

- **顧問 Agent**：[Job Reference Bundle](../../bundles/job_reference/README.md) 在同一後端程序內直接呼叫本模組的應用層介面 `ReferenceSearch`。
- **管理者**：以維護 CLI 轉換 PDF、驗證 JSON、建立索引。CLI 是本模組唯一的對外介面，沒有 HTTP 網址。

公版來源及 Qdrant 索引跨 Workspace 共用，不保存員工事實。Bundle 負責模型提示、工具參數與結果格式；模型使用的 Workspace 短碼由 [Model References](../model_references/README.md) 保存。

閱讀順序：[來源流程](#來源索引與搜尋) → [資料身分](#資料身分與儲存) → [應用層介面](#應用層介面) → [配置](#明示配置與本機模型) → [維護與選版](#pdf-轉換與選版) → [建索引與切換](#建立新索引與切換)。

下列命令均在 `apps/backend` 執行；後端基本安裝、PostgreSQL 與啟動沿[後端 README](../../../../README.md)。

全量本機語料集中在本模組的 [`data/`](data/README.md)：原始 PDF、轉換後的 JSON、隔離候選與診斷各自保存。資料不隨 Git 或 Python 套件交付，CLI 仍明示指定來源子目錄；放入資料夾不會自動匯入或切換向量索引。

## 來源、索引與搜尋

本圖分開維護 CLI 與後端搜尋的控制順序。兩者存取 Qdrant 中的固定來源與索引；PDF 解析在維護 CLI 內執行，建索引的 embedding 也在該 CLI 程序執行。搜尋使用後端程序內的 embedding 與 BM25 詞彙索引，沒有獨立 GPU 服務。

![公版模組：來源建索引與查詢](../../../../../../docs/diagrams/occupation-reference/source-search-flow.png)

[放大 SVG](../../../../../../docs/diagrams/occupation-reference/source-search-flow.svg) · [圖源](../../../../../../docs/diagrams/occupation-reference/source-search-flow.mmd)

圖中省略逐檔拒絕、診斷與各種依賴錯誤，詳見下方維護規則。建索引失敗不發布 ready manifest；即使建立成功，也須明示改配置並重啟才切換。索引保存完整來源，搜尋正文由它清洗產生。回讀只驗索引並讀固定來源，不經 embedding 或詞彙檢索；目前配置之外的舊 collection 不在回讀契約內。

## 資料身分與儲存

Qdrant 的一個 collection 同時保存固定來源、搜尋向量與 ready manifest。本模組沒有 PostgreSQL 業務表；下列是 point 與 payload 的邏輯關係，不是 SQL 外鍵或另一份 OCS Schema。

| 資料 | 定位及內容 | 使用方式 |
|---|---|---|
| 全文 point | ID 為 `reference_id`；保存原始 UTF-8、來源檔名、SHA-256 及清洗全文 D 的向量 | 回讀時從原始內容重建來源；BM25 詞彙索引使用完整清洗正文 |
| 概述／任務 point | ID 由來源 ID 與段落位置產生；payload 保存 `reference_id`、種類及適用的 `task_id`，向量來自清洗概述／完整任務群組 | 按父來源分組召回；任務正文由固定來源讀取，沒有另一份任務內容副本 |
| ready manifest | collection 內固定 ID 的無向量 point；包含 embedding／前處理身分 | 建置全部成功後才保存；查讀前核對就緒與相容性 |

`reference_id` 是 OCS code 與原始 UTF-8 bytes 所決定的 UUID；`duty_id` 如 `u1` 是該來源內的職責位置；索引另以 `u1-t1` 標示任務群組位置。來源 bytes 改變會得到新 ID。模型短碼 `occupation_<n>` 由 Model References 在 Workspace 內對應此 UUID，不是 Qdrant point ID，也不保證舊 collection 切換後仍能讀到來源。

## 應用層介面

兩個應用服務都由 [bootstrap.py](bootstrap.py) 組裝：[`ReferenceSearch`](application/search.py) 由 Host 綁定給 Bundle 使用，[`ReferenceIndexing`](application/indexing.py) 由維護 CLI 使用。

| 用例 | 輸入及結果 |
|---|---|
| `ReferenceSearch.search(query)` | 不限長度；回最多五份 `ReferenceDocument`，最相近的在前 |
| `ReferenceSearch.read(reference_id)` | 回目前索引中的固定來源 |
| `ReferenceSearch.read_duty(reference_id, duty_id)` | 回一項職責的全部任務群組，以及同份來源的註解 |
| `ReferenceIndexing.build(documents)` | 核對每個職類只收一版 → 建立全新 collection → 分批算向量並寫入 → 發布；回寫入的項目數 |

一個任務群組可能包含多個 T code；不同來源的同名任務不會合併。

失敗以具名例外表示，由呼叫的介面轉譯：Bundle 轉成模型看得懂的錯誤與下一步，CLI 直接讓命令失敗。

| 例外 | 意義 |
|---|---|
| [`InvalidReferenceSourceError`、`DuplicateReferenceVersionError`](domain/errors.py) | 來源沒有職能基準代碼；同一代碼選了多個版本 |
| [`ReferenceDutyNotFoundError`](domain/errors.py) | 來源沒有這項職責 |
| [`ReferenceNotFoundError`](application/errors.py) | 目前索引沒有這份來源 |
| `ReferenceIndexError` | 索引尚未建好，或與目前模型、前處理不相容 |
| `ReferenceUnavailableError`、`ReferenceProviderError` | 模型或向量資料庫沒有備妥；或沒有完成這次工作 |

## 明示配置與本機模型

先複製[配置範例](../../../../reference.example.json)至 `.local/reference.json`，設定獨立 Qdrant collection 與本機資源，再讓後端讀取此檔：

```powershell
$env:CALIBURN_REBUILD_REFERENCE_CONFIG = ".local/reference.json"
uv run --locked --extra local-models --env-file .env python -m caliburn.server
```

使用搜尋或建索引前，安裝鎖定的本機推論套件：

```powershell
uv sync --locked --extra local-models
```

`local-models` 包含 Torch／Transformers；版本及平台 wheel 來源由 [pyproject.toml](../../../../pyproject.toml)與 [uv.lock](../../../../uv.lock)維護。PDF 轉換、JSON 驗證及來源回讀不需要載入這組套件。後端仍須設定 `CALIBURN_REBUILD_DATABASE_URL`；公版配置不代替整個 App 的資料庫設定。

| 配置 | 用途與預設 |
|---|---|
| `collection` | 必填；明示要建立或讀取的 Qdrant collection |
| `qdrant_url` | Qdrant 位址，預設 `http://127.0.0.1:6333` |
| `qdrant_timeout_seconds` | Qdrant 請求逾時，預設 30 秒 |
| `embedding_path` | 可選的既有本機 snapshot 目錄；目錄名須是程式固定的 revision |
| `cache_dir` | 可選 Hugging Face cache 根目錄；未指定路徑時從既有 cache 找固定 revision |
| `device` | `cpu` 或 `cuda`；程式預設 `cpu`，範例設定為 `cuda` |
| `use_fp16` | 預設 true；只在 CUDA 生效，CPU 使用 fp32 |
| `batch_size` | 模型 embedding 批次大小，預設 8，至少 1 |
| `candidate_limit` | 每路父公版候選數，預設 20，範圍 1–80 |

未列出的欄位會被拒絕。Qdrant 自架時預設沒有驗證，只應綁在本機或容器內部網路，不對外開放連接埠，見 [Qdrant 安全說明](https://qdrant.tech/documentation/security/)。

配置檔內的相對路徑以程序工作目錄為準。權重必須事先備妥；本模組使用 `local_files_only=True`、停用 remote code，啟動、搜尋及建索引均不自動下載模型。缺少權重或推論套件會明確回 unavailable。

模型固定為 `BAAI/bge-m3`。索引 manifest 核對的是 embedding provider、模型、維度、權重 revision／方法／精度及前處理。搜尋不使用重排模型。CPU／CUDA 或精度變更可能需要新索引；不能只因 embedding 模型同名就沿用舊 manifest。CPU 適合可用性檢查；CUDA 須有相容 driver、wheel 與足夠顯存，配置存在不代表硬體容量已驗收。

### 資源生命週期與並行

Host 在 Agent 啟用時進入 `open_reference`，建立 Qdrant client 與延遲載入的模型物件；第一次搜尋才載入權重，並從已就緒的 collection 讀出全部來源、在記憶體建立 BM25 詞彙索引。Host 關閉時依序釋放模型與 client。

`ReferenceSearch` 是同步介面，非同步的呼叫者以背景執行緒使用，不阻塞其他使用者的請求；這也是 [Qdrant 對多人服務的建議](https://qdrant.tech/documentation/tutorials-develop/async-api/)。索引建好後唯讀、所有 Workspace 共用，查詢之間沒有寫入競爭，不需要 Workspace 鎖。同一個本機模型一次只做一個推論，由模型物件自己的鎖排隊；向量與詞彙查詢可同時進行。推論開始後不能中途停止，取消的呼叫會在背景做完再丟棄結果。

Qdrant 與 PostgreSQL 都是外部資料庫程序，本模組不啟停它們、不清資料，也不在 App 啟動時建索引。維護 CLI 另開自己的模型與 client，結束時釋放；同時執行 CLI 與後端搜尋會各自占用顯存。

## PDF 轉換與選版

單檔或目錄皆可輸入；目錄遞迴找 PDF，產出保留相對子目錄：

```powershell
uv run --locked python -m caliburn.modules.occupation_reference convert-pdf .local/source-pdfs .local/reference-json --diagnostics .local/reference-diagnostics
```

輸出與診斷目錄必須分開，不能相同或互為子目錄，以免報告覆蓋正式 JSON。可加 `--exclude-historical` 排除檔名含「歷史資料」的 PDF；排除結果仍寫入報告，此選項不判定其餘來源是官方最新版。

每份 PDF 從固定 bytes 快照抽取一次，經生成的 OCS 型別、必要內容與來源覆蓋檢查後寫 JSON。多 T 共用任務群組、無碼段落及支援版型的跨頁內容保留。未知表頭、不可讀或沒有可抽取文字的 PDF 明確拒絕；不自動使用 OCR。

轉換前先固定來源清單與 SHA-256；無法取得初始 hash 或轉換時內容已變更的文件會拒絕。逐檔隔離失敗，任何拒絕都不覆寫該檔既有目標。每份結果為 `converted`、`rejected` 或 `excluded`；沒有拒絕時 exit 0，有拒絕時 exit 1。

`--diagnostics` 下保存：

- `input-manifest.json`：開始時固定的相對檔名、hash 及排除設定。
- `files/<來源相對路徑>.json`：逐檔完成即寫入的結果；批次中斷後仍可查已完成部分。
- `candidates/<來源相對目錄>/rejected/<檔名>.json`：已形成但被拒絕的候選，與報告分開保存。
- `report.json`：整批正常結束時的計數與所有結果。

來源覆蓋忽略空白、標點與 Unicode 寬度，不能證明 PDF 抽取器未取得的字元完整。

已有 JSON 可獨立檢查生成型別與必要內容規則，不必重新解析 PDF，也不會改寫輸入：

```powershell
uv run --locked python -m caliburn.modules.occupation_reference validate-json .local/reference-json/example.json
```

驗證輸出 JSON 格式的 `valid`／`errors`，通過 exit 0、失敗 exit 1。此命令沒有 PDF 原件，不提供來源覆蓋或官方版本確認。

### 清洗規則

索引保存完整來源；搜尋正文與模型看到的內容由 [domain/cleaning.py](domain/cleaning.py) 同一套規則產生，不另存副本。

清洗移除版本沿革、結構代碼與空欄位；接合排版斷行，保留英文單字間隔、清單／段落邊界、數字、單位、型號及原文條件。已有代碼欄可用於移除正文重複的代碼前綴；不把 `A320`、`S45C` 等型號當編號刪除，不用名詞清單刪內容。未知級別仍為 null；`【註1】` 等指涉與補充說明一起保留，不跨任務去重。

同一任務名稱若含更細的 `T1.1.1` 等任務碼，清洗將其轉成段落邊界，保留整段內容；不為此新增子任務 Schema 或重分配 K/S 區塊。

PDF 的職位名稱與職業別分開抽取，分類按同列標籤及可核對的碼／名稱邊界讀取。單一分類名稱中的頓號保留；代碼不能可靠配對時保留名稱及 Unknown，不以職位名稱猜填分類。

### 選定建索引的來源

建索引前，把本輪採用的 JSON 放入獨立目錄，例如 `.local/selected-ocs/`，每個 OCS code 只選一份。此目錄只放來源 JSON，不混入轉換診斷報告；程式不替使用者選新版或合併重複 code。

## 建立新索引與切換

先在 `.local/reference.json` 指定尚不存在的 collection，再明示執行：

```powershell
uv run --locked --extra local-models python -m caliburn.modules.occupation_reference index .local/selected-ocs --config .local/reference.json --batch-size 32
```

`--batch-size` 是索引寫入批次，與配置中的模型 embedding `batch_size` 分開。命令以原始 UTF-8 bytes 建立來源 hash／ID，保存完整來源、D/T 向量及段落定位。禁止覆寫已存在 collection；重複 OCS code、embedding 或寫入失敗時不發布 ready manifest。失敗 collection 留待診斷；重試須另選新 collection，這個命令不自動刪除失敗結果。

建好後讓後端配置指向新 collection，再重啟以載入配置。讀取只針對目前配置的 collection；跨 collection 永久回讀舊來源並非目前保存契約。

搜尋使用 `ocs_clean_document_v1`：全文 D 是完整清洗 JSON，包含職稱、職業別、K/S、級別、態度及註解。概述段保存任務正文以外的頂層內容；每個任務 T 段保留清洗後的 profile、職責名稱、同群所有職能區塊與註解，不跨群去重。原始 JSON bytes、來源 ID 與任務座標保持不變。前處理版本不同的索引不相容，須建立新 collection。

BGE-M3 使用 1024 維向量，每次最多讀 8192 tokens。查詢超過時不截斷，改切成多段，相鄰兩段重疊 819 tokens（上限的 10%），所以不超過這個長度的內容必定完整落在某一段。索引端的來源超過時仍由 tokenizer 截斷；建索引前須核對概述／任務分段是否完整涵蓋長全文的尾段，不能只看全文檔案有保存。搜尋有三路，每路取 `candidate_limit` 份父公版：BM25 詞彙路（完整清洗正文的每個 JSON 字串，依空白分段後取相鄰字母／數字的字元雙詞；Lucene BM25，k1 0.9、b 0.4，只收分數大於 0 者）、全文 D 路與概述／任務 T 路（各以 exact cosine 按父公版分組，取最相近的一段）。後兩路的查詢有多段時，每段各自算出與每份公版的相似度，再依該段 token 數占各段合計的比例加權相加；同一個模型的分數可以直接比較，所以相加而不是合併名次。BM25 沒有長度限制，使用完整查詢。查詢沒有超過上限時只有一段，等於直接用相似度排名。三路以 reciprocal rank fusion（k=60）合併，不重排，取前最多 5 份；同分依 reference ID 排序。這是 2026-12 檢索評估中、在最終 5 份內遺漏工作最少的策略，比較了 BM25、單路與多路向量、各種重排與 RRF 組合。

長查詢的三個設定與依據：

| 設定 | 值 | 依據 |
|---|---|---|
| 每段長度 | 8,192 tokens（含頭尾標記） | [BGE-M3](https://huggingface.co/BAAI/bge-m3) 的輸入上限。用滿可以切得最少、保留最多上下文，沒有超過上限的查詢也維持評估時的算法。 |
| 相鄰重疊 | 819 tokens（10%） | [同樣使用 BGE-M3 的長文件檢索](https://ceur-ws.org/Vol-4283/paper394.pdf)採約 10%；[Azure 的切段建議](https://learn.microsoft.com/en-us/azure/search/vector-search-how-to-chunk-documents)舉例 10–15%。2026-12-24 量測 625 則試訪回答最長 95 tokens、120 則評估自述最長 282 tokens，都遠低於 819。 |
| 每段權重 | 該段 tokens ÷ 各段合計 | [vLLM 的長文字向量](https://docs.vllm.ai/en/v0.11.2/examples/online_serving/openai_embedding_long_text/)同樣依 token 數加權，讓較短的最後一段不會和完整的一段同重。 |

與 vLLM 不同的是，這裡加權相加的是相似度，不是向量：D 路每份公版只有一個向量，兩種算法的排名相同；T 路每份公版有多段，先相加分數才能讓查詢的每一段各自對上最相近的內容。另外，每段都由 tokenizer 補上頭尾標記，因為 BGE-M3 以開頭標記的輸出代表整段。

名次只供排序，不是符合率或適用門檻，因此介面不回傳分數。詞彙索引在每個後端程序內建立一次；collection 不可覆寫，所以索引內容與目前配置的 collection 一致，換 collection 須重啟。

## 程式責任與驗證範圍

依賴方向為 presentation → bootstrap → infrastructure → application → domain，由 `.importlinter` 檢查。

| 位置 | 責任 |
|---|---|
| [domain/source.py](domain/source.py) | 固定來源的身分、任務群組、索引要收的項目，以及同一職類只收一版的規則 |
| [domain/content_rules.py](domain/content_rules.py) | 來源的必要內容規則 |
| [domain/cleaning.py](domain/cleaning.py) | 保留關係的文字清洗 |
| [domain/ranking.py](domain/ranking.py) | 檢索策略：三路各比對什麼、查詢各段如何加權、以 RRF 合併並取前五份 |
| [application/search.py](application/search.py) | 搜尋與固定來源／任務回讀用例，以及它需要的 store、詞彙索引、查詢向量介面 |
| [application/indexing.py](application/indexing.py) | 建立索引用例，以及它需要的索引寫入、文字向量介面 |
| [infrastructure/pdf/](infrastructure/pdf/) | PDF 抽取、組裝、來源覆蓋、原子寫入與逐檔拒絕 |
| [infrastructure/source_files.py](infrastructure/source_files.py) | 讀取與檢查本機 JSON 來源 |
| [infrastructure/qdrant/](infrastructure/qdrant/) | 讀取：分組查詢與固定來源；寫入：新 collection、索引項目與 ready manifest |
| [infrastructure/models/](infrastructure/models/) | 同程序本機 embedding 模型 |
| [infrastructure/lexical.py](infrastructure/lexical.py) | 字元雙詞 BM25 與首次搜尋時建立的程序內詞彙索引 |
| [bootstrap.py](bootstrap.py)、[configuration.py](configuration.py) | 明示組裝、配置與資源生命週期 |
| [presentation/cli.py](presentation/cli.py) | `convert-pdf`、`validate-json`、`index` 三個維護命令的參數與輸出 |

受影響離線測試位於[公版單元測試](../../../../tests/unit/modules/occupation_reference/)，整體檢查命令沿[後端 README](../../../../README.md#安裝與檢查)。[真 Qdrant 測試](../../../../tests/integration/test_occupation_reference.py)以 `CALIBURN_REBUILD_TEST_QDRANT_URL` 指向專用 loopback server，每例建立及清理自己的 collection；未設定時跳過。

離線測試核對來源身分、清洗投影、完整任務回讀、BM25 排序及三路 RRF 合併；目標環境還須以相容權重與持久 Qdrant 驗證建置、搜尋及回讀。資料批次的採用範圍與限制沿[資料 README](data/README.md)，不由成功解析或少數搜尋結果推定全語料正確。完整 Host 接線與 Agent 工具使用是不同驗證範圍；離線替身及記憶體 Qdrant 測試不能取代目標環境驗證。
