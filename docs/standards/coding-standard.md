# 程式撰寫規範：可讀、明確、可測的實作

本頁是現行程式撰寫規範，適用新程式、測試、腳本與受影響的修改範圍，不要求無關程式全面改寫。核心原則是：**讓下一位開發者容易判斷輸入、效果、依賴與失敗。** 抽象、行數及設計模式依這個目的取捨。

[程式組織](code-organization.md)管模組、依賴方向及共用命名；本頁管函式／實例／Service 的寫法、資源與錯誤處理、範例及審查。產品規則由[架構入口](../architecture/README.md)查閱，不以風格重訂業務契約。

範例只說明寫法，不能取代正式 API／工具 schema，也不表示產品已完成。

依修改範圍查閱：

| 工作 | 本頁入口 |
|---|---|
| 寫函式、型別或 Service | [名稱與型別](#2-名稱參數與型別)、[函式與資料](#3-函式與資料短是結果不是目標)、[實例與依賴](#4-實例service-與解耦) |
| 處理 I/O、取消或前端狀態 | [錯誤與資源](#5-錯誤資源非同步與副作用)、[TypeScript／React](#6-typescriptreact-的可讀寫法) |
| 寫測試、診斷或日誌 | [測試與抽象審查](#7-測試註解與抽象審查)、[執行證據](#71-讓執行證據可查可比較可驗證)、[Log](#72-log-的格式責任與查閱) |
| 審查或調整工具設定 | [自動檢查、人工審查與例外](#8-如何執行而非只要求寫得漂亮) |

## 1. 採用依據與取捨

| 第一手來源 | 借鑑範圍／本案界線 |
|---|---|
| [PEP 8](https://peps.python.org/pep-0008/)與 [Google Python](https://google.github.io/styleguide/pyguide.html) | 一致、可讀、清楚的名稱及例外處理；本案由 Ruff 定格式，不照搬 Google 的全部限制或改成另一套 formatter |
| [Google TypeScript](https://google.github.io/styleguide/tsguide.html) | 明確型別、避免不受檢查的 `any`、避免難讀表達式；其內部工具／舊 TSLint 示例不沿用，採目前 ESLint／typescript-eslint |
| [Google code review](https://google.github.io/eng-practices/review/reviewer/looking-for.html) | 審查複雜度、命名、測試與註解；不為想像中的未來泛化，不用個人口味代替理由 |
| [Microsoft DI 指引](https://learn.microsoft.com/en-us/dotnet/core/extensions/dependency-injection/guidelines) | 借顯式依賴、小責任、生命週期及避免 service locator；不搬 .NET container 或要求 Python 每類都有 interface |
| [FastAPI dependencies](https://fastapi.tiangolo.com/tutorial/dependencies/)與 [Python Protocol](https://typing.python.org/en/latest/reference/protocols.html) | HTTP 使用框架注入；內層普通參數／建構注入，依實際 I/O 或策略替換需要使用窄 Protocol／callable |
| [Python asyncio](https://docs.python.org/3/library/asyncio-task.html#task-cancellation)與 [SQLAlchemy async](https://docs.sqlalchemy.org/en/21/orm/extensions/asyncio.html#using-asyncsession-with-concurrent-tasks) | 清理、取消傳遞與並行 Session 隔離；框架能力不等於產品已具備恢復／交易保證 |
| [React state 結構](https://react.dev/learn/choosing-the-state-structure)與 [Effect 使用界線](https://react.dev/learn/you-might-not-need-an-effect) | 避免矛盾／重複狀態，能由現有輸入計算就不另存；Effect 用於外部同步，不拿它串起全部產品流程 |

本案借鑑上述成熟實踐，但不表示所有大廠共用同一份 coding standard。優先採用現行受支援 API；「最新」不等於重寫穩定程式或引入尚未需要的語言技巧。套件版本仍由[選型](../implementation/technology-decisions.md)與 lock 管理。

## 2. 名稱、參數與型別

大小寫／目錄／動賓命名沿[程式組織 §3](code-organization.md#3-名稱要能表達身分時間與效果)，本頁不另造詞彙表。

### 名稱與參數

- 名稱說明**這是什麼、哪個範圍、哪個時點**：`published_snapshot`、`candidate_revision`、`input_tokens`、`timeout_seconds`，不用脫離語境的 `data2`、`temp`、`new_obj`。短區域的 `index`／`item` 可以，跨模組結果不可以只叫 `data`。
- `get`／`read`／`list` 不偷偷寫業務資料；`create`／`publish` 等效果名稱須與實際邊界相符。名稱相近但語意不同的 pending／formal、candidate／published 不合成模糊的 `save`。
- 避免 `run(data, True, False)` 及 mode 字串控制完全不同流程；不同操作用具名函式，容易混淆的 Python 參數用 keyword-only，TS 用有意義的 options。不要為兩個清楚參數硬包 DTO。

### 型別與資料形狀

- 函式參數與回傳標型別；Python 區域變數及 TS 區域推導不重複標註。TS 模組公開非元件函式標明回傳，React 元件／簡單 callback 可交編譯器推導。邊界形狀由唯一 schema 生成，不重寫一套「比較好看」的 wire 型別。
- 內部具名資料先用 `dataclass`／`Enum`／明確 union；外部驗證用既有 Pydantic／schema。Pydantic 不是所有業務物件必須繼承的基底。少數關鍵身分確有混用風險才引入 `NewType`，不將每個字串包成 class。
- `None` 只表示契約定義的缺省／不存在；不得兼表示「失敗」及「成功但空」。合法互斥狀態用 union／enum，不堆 `is_done`、`is_failed`、`is_cancelled` 三個可同時成立的旗標。

### 外部值與驗證邊界

- 未知外部值先驗證再使用：TS 用 `unknown`；Python 動態 SDK 邊界可局部容許 `Any`，但不能流入領域。不用 `as unknown as T`／`cast`／`!` 或 ignore 假裝資料有效；型別註解不會在執行時驗資料。
- Pydantic 自訂 validator 須核其 mode、default 與實際接受值。優先使用既有 schema／生成約束，有必要才補驗證；不得悄悄截斷或改寫原話，不手改生成模型。允許的轉換依契約測試，不全面套 strict。
- 原始訪談、原生模型 items 及既定工具名稱不可因「命名／格式統一」而改寫。schema keys、provider keys 及應用內變數是不同命名邊界。

Pydantic validator 特別要核對三種行為：

| 項目 | 驗證界線 |
|---|---|
| `plain` | 返回後略過內建欄位驗證 |
| `wrap` | 可能不呼叫原 handler |
| default | 預設未必經過驗證 |

依據：[Pydantic validators](https://pydantic.dev/docs/validation/latest/concepts/validators/)。

## 3. 函式與資料：短是結果，不是目標

一個函式維持一個可描述的效果與清楚抽象層次。先處理不合法前置條件，再保留可順讀的正常路徑；不強迫每函式最多若干行／參數，也不為行數把一次交易拆到找不到提交處。

簡單 comprehension 可以，多層巢狀、三元式及帶副作用的 comprehension 改成普通迴圈。不要使用可變預設值、隱藏 I/O 的 property，或以萬用 `**kwargs` 傳整包環境。

### 型別示例與適用界線

以下是**區間型別／前置條件寫法示意**；來源資格與越界判斷仍須訪談領域模組驗證，不靠這個型別保證：

```python
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InterviewRange:
    start_sequence: int
    end_sequence: int

    def __post_init__(self) -> None:
        if self.start_sequence < 1:
            raise ValueError("start_sequence must be positive")
        if self.end_sequence < self.start_sequence:
            raise ValueError("end_sequence must not precede start_sequence")


def describe_interview_range(interview_range: InterviewRange) -> str:
    return f"訪談序號 {interview_range.start_sequence}–{interview_range.end_sequence}"
```

這個示例比 `format_data([a, b], True)` 更清楚，不表示每個格式化函式都需要新 class。

不可變值適合固定查詢範圍／已發布投影；`frozen` 是淺層限制，內含可變 list 並不因此變不可變。候選／Graph State 仍按其契約更新，不強制把一切物件凍結。

### 純轉換與副作用

純分析／轉換不自行讀環境、取現在時間、呼叫模型或開資料庫；時間、ID、client 在實際需要的邊界提供。這方便測試，但不要求每次 `uuid4()` 都建立一個 factory。順序敏感的來源／工具 items 不為整理寫法而排序、去重或集合化。

## 4. 實例、Service 與解耦

Service 是**應用用例責任**，不等於必須叫 `SomethingService` 的 class，更不等於獨立部署。

公開介面須交代作用範圍、前置條件、結果／副作用、失敗及資源生命週期；呼叫者不必讀內部表格或私有狀態才能正確使用。

| 情況 | 優先寫法 | 不採用 |
|---|---|---|
| 純規則、投影、少量無狀態用例 | module-level 具名函式＋明確參數 | 只有 `staticmethod` 的工具 class |
| 多個操作共用有生命週期的依賴 | 小型實例，建構子明列依賴 | 方法內臨時 new client／engine、全域 service locator |
| 值與結果 | dataclass／union；必要不變量由相應領域模組維護 | 動態屬性袋、繼承 transport DTO 的領域模型 |
| 外部 I/O 的測試／替換接縫 | 消費者所需的窄 Protocol／callable | 每個 class 都配 interface、AbstractBase／Factory／Impl 三件套 |
| 跨 feature 的一次業務動作 | workflow 協調公開 service／query | Router／Agent 直碰多個模組的 SQL，或複製 validator |

### 生命週期與依賴範圍

實例生命週期在組裝根／框架 lifespan 明確管理。長壽 client／connection pool 可以共享；一次請求的 mutable session、候選、job scope 不能藏進全域單例。建構子不發付費請求、不偷啟背景工作。

FastAPI `Depends` 留在 HTTP 邊界；HTTP／模型工具呼叫相同的普通業務入口。不要把整個 `app`、container、所有 services 或全份 Graph State 傳給只需一項依賴的函式。

### Service 接線示例

以下示意不代表已存在的 API，也不是完整交易實作：

```python
async def rename_job_file(
    session: AsyncSession,
    *,
    job_file_id: UUID,
    display_name: str,
) -> JobFile:
    validated_name = validate_display_name(display_name)
    return await persistence.rename_job_file(
        session,
        job_file_id=job_file_id,
        display_name=validated_name,
    )
```

這種分工讓 persistence 寫 SQL、service 管用例；呼叫方明確掌握交易，內層不 commit。`AsyncSession` 可以出現在 service／workflow，**不能因此洩入純 models**。

上例的型別及依賴由真實 feature 定義，正式寫入仍需原契約的作用域、重送及權限機制；不能只抄此片段便宣稱完成。

### 替換介面與組合

依實際變化、協作及驗證需要設計介面，可涵蓋 I/O、Prompt／Context 策略及工具組裝。例如 renderer 的消費者只需要 `render_html(...) -> bytes`，便保持這個小介面，由背後實作處理渲染與資源。是否採用插件或既有框架按整體收益決定。

組合優先；繼承留給框架契約或真實替代關係，不建立承載 A／B1／B2 全部業務的 `BaseAgent`。共同執行機制與角色分析規則不能因相似迴圈而合併權責。

## 5. 錯誤、資源、非同步與副作用

### 錯誤契約與轉譯

- 輸入不合法用明確驗證／typed error；領域不 raise HTTPException。Transport 再映射 HTTP／模型可見錯誤，不在領域混入 UI 文案。`assert` 用測試／內部開發檢查，不作資料安全／權限檢查。
- 需要分辨原因時，用具名例外型別或有型別的 `reason`，由擁有規則的一層產生；接入層不比對例外的訊息文字。訊息可以改寫，型別才是契約（[RFC 9457 §3.1](https://www.rfc-editor.org/rfc/rfc9457.html#section-3.1)對 HTTP 錯誤採同一原則）。
- 模型工具是給模型用的展示層，與 HTTP 並列，直接呼叫同一套 Application 用例。工具名稱、欄位說明、錯誤句子及下一步都留在 Plugin；[代理人介面](https://arxiv.org/abs/2405.15793)與人用的介面一樣，要指出是哪個欄位、為什麼、怎麼改。
- 只 catch 能處理的錯誤，縮小 try 範圍；轉譯例外用 `raise ... from error` 保留原因。最外層隔離可以 catch `Exception`，但須記失敗並清理，不能吞成空清單或 success。錯誤訊息與一般 log 都不得洩露敏感 payload。
- 回傳 union 適合正常可預期分支；exception 適合異常中斷。每個邊界只選清楚的一種契約，不同一個失敗有時回 `None`、有時 dict、有時 throw。不自行創建全產品 `Result<T>`／錯誤框架。

### 資源取得與釋放

- 用 `with`／`async with`、`try/finally` 表達資源釋放；借入的依賴由建立並管理其生命週期的模組關閉，不能隨手 close 共用 client。每個並行工作獨立 session，不跨 coroutine 共用 mutable transaction。
- FastAPI 的 App 資源沿 `lifespan` 管理；使用它時不能假設舊 startup／shutdown handlers 仍執行。
- 請求 dependency 的 `yield` 收尾時點依 scope 及鎖定版核對。成功回應所承諾的正式保存必須先完成，不能交給回應送出後的清理階段才 commit；串流仍需要的資源也不能提前關閉。

依據：[lifespan](https://fastapi.tiangolo.com/advanced/events/)、[yield dependency](https://fastapi.tiangolo.com/tutorial/dependencies/dependencies-with-yield/)。

### 並行、取消與重試

- async 路徑不呼叫 blocking sleep／同步網路；有耗時同步工作則使用已選框架的受控機制。並行要有數量界線且語意獨立；不能為「較新寫法」將已要求順序執行的工具改成 `gather`。
- 任務需有人等待或持有、觀察失敗並於關閉時收尾；不能裸 `create_task`。`TaskGroup` 適用同一作用域內的並行工作，不等於持久背景工作的恢復機制。
- `CancelledError` 清理後通常重新拋出；不把程序取消視為產品 Turn 已取消／已回滾。取消、重試、原結果對帳遵循執行資格與恢復機制，不在 SDK、service、工具各套一層 retry。

### 交易與資料庫約束

DB 交易短且明確，模型／網路等待不持有業務交易。SQL 參數化、識別符用驅動安全機制；程式先查存在不替代 DB constraint／競爭處理。具體提交／恢復沿[資料接線](../implementation/data-and-contracts.md)，不另造 UnitOfWork 引擎。

## 6. TypeScript／React 的可讀寫法

### 元件、狀態與 Effect

函式元件、具名 props、單向資料流；hook 名稱必須真的是 hook，不把普通工具函式加上 `use`。

狀態保持單一來源：已在 query cache 的 server state 不另外複製到全域 store。局部編輯草稿與正式資料分開，能從 props／state 算出的顯示文字在 render 推導，不用 Effect 同步第二份。

互動與外部同步分別處理：

- 使用者點擊／送出觸發的寫入由 event handler 或其 mutation 處理，不先改一個 state，再用 Effect 監看它發命令。
- Effect 用於外部同步；訂閱、計時器與連線的建立／清理需對稱，能承受 setup → cleanup → setup。
- 依賴值不靠關掉 Hooks lint 或「只跑一次」ref 隱藏；切檔、卸載及重入後，舊作用範圍的事件不得影響目前畫面。

既有恢復查詢仍依其契約，不把開發模式每次 GET 都限制為一次。依據：[React 互動與 Effect](https://react.dev/learn/you-might-not-need-an-effect#sending-a-post-request)、[Effect 清理與重入](https://react.dev/learn/synchronizing-with-effects#how-to-handle-the-effect-firing-twice-in-development)。

### Mutation 回呼、卸載與已知結果

TanStack Query 的 mutation 回呼分兩層：`useMutation` 上的回呼對每次呼叫都會執行，傳給 `mutate()` 的回呼在元件已卸載時不會執行（[Mutations](https://tanstack.com/query/latest/docs/framework/react/guides/mutations)；鎖定的 5.104.0 原碼以 `hasListeners()` 判斷）。

因此，已知結果造成的快取失效放在 `useMutation` 層，即使畫面已離開或本地認領已變更也要執行；只有關閉畫面、導覽與元件狀態這類畫面效果才依賴仍掛載。

`mutateAsync` 回傳的 promise 不受卸載影響，`await` 之後的程式仍會執行，所以這類畫面效果要自己判斷是否仍掛載。React 18 起不再警告對已卸載元件設定 state（[升級說明](https://react.dev/blog/2022/03/08/react-18-upgrade-guide)），新程式不需要為單純的 setState 加 `mounted` ref；既有只為此存在的守衛待整併，不在此規則下新增。

若寫入已成功，後續 ACK 清理、快取刷新或畫面回呼失敗，不得把它改判為未知寫入。將 transport 結果與本地後續處理分開，畫面沿明確結果提供重新讀取或確認出口。

需要得知 `invalidateQueries` 的重新讀取是否失敗時，使用 `{ throwOnError: true }`；預設會吸收 refetch 拒絕，不能只以 mock 的 rejected promise 驗證錯誤提示。依據：[QueryClient](https://tanstack.com/query/latest/docs/framework/react/reference/classes/QueryClient)，並核對本機鎖定版本的 `refetchQueries`。

### 局部表單狀態示例

以下是**可執行的局部表單狀態示例**，不是 A Turn／Memory 的正式狀態機：

```typescript
type SaveState =
  | { status: 'idle' }
  | { status: 'saving' }
  | { status: 'failed'; message: string };

export function getSaveLabel(state: SaveState): string {
  switch (state.status) {
    case 'idle':
      return '儲存';
    case 'saving':
      return '儲存中';
    case 'failed':
      return state.message;
  }
}
```

這比多個互斥布林更難表示矛盾狀態。外部新增狀態不能靠 `default: return '成功'` 吞掉；協定未知值在驗證邊界明示處理。前端不得依這種 UI state 推定正式提交成功。

### Promise、唯讀資料與元件責任

Promise 必須 await、return 或有明確錯誤處理；不要把 async 函式直接塞到要求同步回呼的地方。事件 handler 可用 `void saveDraft().catch(showSaveError)`，但 `void` 本身**不處理錯誤**。取消 fetch／忽略過時結果不代表後端業務取消。缺少值不能靠非空斷言跳過檢查。

`readonly` 適用讀取 props／投影；不要突變 props、React state 或共用 cache 物件。型別 `type`／`interface` 按用途選，union 用 type；不強制全轉一種。

表單、HTTP client、業務規則與畫面不擠在同一大元件，亦不為每個 JSX 區塊新增檔案。

## 7. 測試、註解與抽象審查

本節管測試程式與診斷的寫法；開發流程依[貢獻指南](../../CONTRIBUTING.md#驗證與提交)，測例覆蓋及執行層級依[驗證計畫](../implementation/verification-plan.md)。

### 測例、替身與 fixture

測試也遵守同一命名與可讀性：清楚 Arrange／Act／Assert，測可觀察行為，名稱說明情境與保證。Fixture 只提供本測例需要的資料，不建立全產品測試容器。表格測試適用相同規則的輸入變體，不把無關場景塞進一個多重 if 測試。

I/O 替身在實際外部邊界；不 mock 受測規則本身，也不把每個 helper 的呼叫順序鎖死。多檔案隔離、交易／鎖、checkpoint 及取消競爭仍須相應 PG／程序測試。時間／隨機在必要接縫可控，不用反覆 sleep 測競爭。

HTTP 測試可用 FastAPI `dependency_overrides` 替換外部依賴，fixture 負責復原，並行測例不共用可變 overrides；普通 service 測試直接提供依賴。override 也會略過原依賴的子依賴，測權限／保存時不能把該受測邊界一起替掉。

fixture 可共享適合共享的基礎設施，session、職務資料及候選狀態須隔離。取得資源即配清理，不把多次副作用集中在一個 `yield` 前，因為前段失敗不會執行該 fixture 的 yield 後清理。依據：[FastAPI 測試替換](https://fastapi.tiangolo.com/advanced/testing-dependencies/)、[pytest fixture 清理](https://docs.pytest.org/en/stable/how-to/fixtures.html)。

### 註解與共用抽象

Docstring／註解解釋非顯然的範圍、單位、效果、失敗與原因；不用重述每行程式。公開邊界或易誤用用例有簡短契約，例外與限制必要時才加 Args／Returns／Raises。命名用英文；規格／註解可繁中，但同一段保持一致。持久格式或恢復不變量宜連到責任文件，不貼整份設計。

提取共用程式前，先檢查四件事：

- 是否同一語意？
- 是否一起變動？
- 消費者是否已有？
- 是否真的降低理解成本？

兩段形狀相似但一個是候選、一個是正式發布，不能只為 DRY 合併成 flag 驅動萬用函式。純一行代理若沒有邊界價值可以去除；有契約隔離價值的薄 adapter 不因行數少而刪掉。

### 7.1 讓執行證據可查、可比較、可驗證

真人使用／測試與合成對照都須能方便查閱執行證據，不能只有實驗腳本保留資料。一般 log 只記必要的安全中繼資料，如錯誤分類、關聯身分與耗時；受控診斷可查工作正文，兩者的保存與存取邊界分開。

[執行查讀](../operations/README.md#查閱-ai-執行原件)與正式操作資料是現有查閱路徑；DataGrip、CLI、現成 trace 平台或開發者介面皆可按定位成本選用，不要求放進受訪者 UI。觀測工具可替換，正式保存及業務裁決仍由原責任模組負責。

#### 實際輸入與執行因果

**實際輸入。** 核對當時實際組裝並送出的 Prompt、Context、工具定義及模型設定，不能只記預設檔名或目前版本。工具保留模型原 arguments、call ID 與實際結果；正文沿既有遮蔽及資料範圍規則，不把憑證或 `encrypted_content` 放進診斷。

**執行定位。** 從職務檔案及訪談輪次可定位該次執行，再查模型步驟與工具往返；失敗或取消而未取得正式訪談序號的工作仍可沿執行身分定位。

查閱者不應每次自行解碼 checkpoint 或撰寫臨時解析程式；常用定位與查閱方式須在 runbook 有可重用入口。

**版本與已讀內容。** Memory 要能核對該輪綁定的版本及需要的歷史正文，並分清：

- 當時可讀取的 Memory。
- 已放進 Context 的導覽／正文。
- 經工具實際讀到的內容。

Plan 與 JD 亦按其既有版本／恢復契約查閱。不能拿目前最新內容解釋過去一輪，也不能把可讀取視為已提供給模型；壓縮後只呈現實際可查的資料，不推造不可見內容。

**執行因果。** 能沿同一次工作關聯「模型要求 → App 綁定的可信 scope → handler 結果 → 正式保存／採用」，不讓模型參數冒充 App 權限。工具回傳與業務操作可能不是一對一，沿原操作身分及修訂因果核對。

#### 缺失、安全與查閱驗收

**資料缺失。** 明示缺失、截斷、遮蔽及擷取時點；單次查閱不冒充持續更新的全量紀錄。`recorded` 只表示取得回傳，不保證成功或正式採用；`not_recorded` 不能推定未執行。部分輸出與未知用量如實保留，不補造結果或歸零。

**診斷失敗。** 診斷／匯出失敗不得改寫正式結果或觸發業務重送。這不豁免 checkpoint、操作結果、額度等原本具有恢復／准入責任的耐久保存；它們仍依[執行接線](../../apps/backend/src/caliburn/modules/agent/README.md)處理失敗。

**權限與外送。** 正文查閱權限、一般統計與外送目的地分開控管；啟用本機診斷不等於允許第三方 exporter 外送。敏感欄位遮蔽不代表整份訪談已匿名化。

**驗收。** 觀測寫法也須以反例驗證：成功、拒絕、取消／逾時、部分結果、重試關聯、跨職務隔離、憑證遮蔽與診斷失敗。

另以「已知某份檔案、某輪出現異常」走查操作文件，確認能沿既有入口找到當時 Context、Memory、工具參數／結果及正式效果，查閱不觸發模型重跑或業務重送。測有無足夠證據辨認問題，不把每條 log 文案或每個內部 span 鎖成產品契約。

OpenTelemetry GenAI 欄位仍在 Development；本頁採觀測責任，不直接引入其欄位或要求更換 SDK。

### 7.2 Log 的格式、責任與查閱

**日誌是前後端與背景工作的工程基線。** 須能回答何時、哪個模組、哪次操作、發生什麼及已知結果；不等出現故障才臨時加 `print`／`console.log`。以下是實作與審查要求，現有接線的符合程度仍須核查。

#### 格式與關聯

**結構與事件。** 一般執行日誌採可機器解析的結構化欄位，例如 JSONL；記 UTC 時間、等級、模組、穩定事件名稱及簡短安全說明，按事件加耗時、錯誤分類與已知結果。應用版本及有效日誌設定在啟動時可查。

欄位語意一致，不從自由文字猜狀態；事件發生與後來擷取的時間分清，缺值不補造成成功或零。

**關聯與作用域。** 沿既有職務、execution、Turn／批次、Step、tool call 及操作身分，按當下可取得的資料關聯。區分 HTTP request、模型 logical request、attempt 與 provider request；重試保留原工作關係，另辨每次 attempt。

已有 trace 時連 trace／span ID；啟動等事件沒有職務身分就不硬填。非同步工作各自綁定及釋放 context，不用全域可變的「目前職務」；診斷 ID 不授予業務權限。

#### 等級、記錄責任與敏感內容

各等級的使用範圍如下：

| 等級 | 記錄內容 |
|---|---|
| DEBUG | 按需診斷細節 |
| INFO | 正常的重要生命週期與結果 |
| WARNING | 需注意的異常、降級或可恢復故障 |
| ERROR | 操作未能完成的非預期失敗 |
| CRITICAL | 服務無法繼續 |

正常使用者取消、驗證拒絕及沒有資料不一律記 ERROR；安全異常另依實際風險。既有 provider 故障分類與等級沿[執行接線](../../apps/backend/src/caliburn/modules/agent/README.md)，不能僅靠 HTTP status 判斷整個工作結果。

**記錄責任。** 由掌握事件語意的邊界記錄重要開始、結果、重試、取消及恢復，避免每層 catch 同一例外後重印 stack。需要其他層事件時記其不同階段與關聯，不假裝新故障。

只有正式保存已確認才記已保存；COMMIT 回覆不明就記未知並沿原機制核對。log 與 HTTP 200 都不能代替正式操作結果，也不要求每個函式進出或每個串流片段都輸出。

**例外與敏感內容。** 記安全錯誤型別／代碼及定位，stack trace 只在核實可安全輸出的邊界保留；不直接 dump SDK exception、cause chain、frame locals、headers 或完整 URL query。provider 原錯誤仍沿既有遮蔽契約。正文查閱依 §7.1；DEBUG 亦不豁免。

輸出端正確編碼與限制不可信文字長度，防止換行／控制字元偽造事件；截斷須可辨識。

#### 組裝、輸出與保存

**組裝與前後端分工。** Python 沿標準 `logging` 的 module logger，由 App 啟動處集中配置 level、handler、formatter 及遮蔽，避免各模組重設 logger 或重複 handler；框架及第三方 logger 一併核對。

前端在 HTTP／串流／畫面錯誤邊界保留安全原因及可用關聯，方便接到後端查閱，不散落傾倒狀態的 console 輸出。接第三方收集或新增上報入口另按資料與權限契約，這裡不預設外送。

**輸出與保存。** 明定本機／Docker 的取得入口、level 設定、輪替或容量上限、保留期限及存取／刪除方式，落實後寫進 runbook。

避免在 async 熱路徑做慢速同步輸出；若採 queue／exporter，須有容量、背壓或丟棄政策及有界關閉清理，缺失可辨識。日誌故障不得遞迴刷錯、改寫業務結果或觸發重送；必要的耐久保存仍沿原契約，不能改成可丟棄 log。

#### 日誌驗收

驗收核事件、必要欄位與可查閱性，不鎖死文案。依受影響範圍檢查：

- 並行工作不串 ID，重試可分辨。
- 正常取消不誤報，敏感欄位與例外不洩露。
- 輸出失敗不改正式效果。
- 實際輪替／容量設定。

Log 記事件，trace 關聯執行跨度，受控診斷提供必要正文；三者協作，但日誌不成為第二套業務或恢復資料庫。

依據：[Python logging](https://docs.python.org/3/library/logging.html)、[Logging Cookbook](https://docs.python.org/3/howto/logging-cookbook.html)、[OpenTelemetry Logs data model](https://opentelemetry.io/docs/specs/otel/logs/data-model/)、[OWASP Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)。以上具體等級與責任是本案規範，不表示已安裝 OTel 或觀測平台；Log data model 與尚在演進的 GenAI 欄位分別核對。

## 8. 如何執行，而非只要求「寫得漂亮」

### 自動檢查與行為驗證

| 檢查 | 本案執行方式 | 不能證明 |
|---|---|---|
| Python 格式／基本正確性／命名 | Ruff formatter 與後端 pyproject 選定規則 | 名稱是否符合業務、某 task 是否耐久 |
| Python 型別 | mypy strict；公開邊界及可疑動態值審查 | runtime payload 一定合法 |
| TS／React | TypeScript strict；ESLint type-checked、Hooks 與實際選定規則；Prettier | 後端已提交、UI 旅程可用 |
| 靜態分層 | 既有 import／AST 邊界檢查 | 任意動態呼叫也安全，或所有責任切分合理 |
| 用例正確性 | 相應單元／整合／產品反例 | 程式易讀與無過度設計 |
| 審查 | 本頁責任、名稱、副作用、錯誤／恢復與抽象判準 | 不以個人喜好取代契約／實測 |

### 人工審查

工具檢查之外，按本次改動觸及的責任逐項審查；每個問題需指向具體程式、契約或可重現反例。下表是審查判準，**不表示目前程式已全部符合**，也不要求小修重驗無關範圍。

| 面向 | 要核對的效果 | 責任依據 |
|---|---|---|
| 模組與依賴 | 同一規則集中、修改範圍可理解；公開入口不洩漏私有狀態，無循環依賴或無用途抽象 | [程式組織](code-organization.md)、本頁 §3–4 |
| Interface 與契約 | 輸入、回傳、錯誤、副作用與版本語意明確；schema／生成物與實際 handler 相符 | 本頁 §2、§4–5、[契約策略](contract-strategy.md) |
| 權限、網路與秘密 | App 驗作用範圍；本機 Host／Origin、可信外送目的地及資料範圍沿有效配置；秘密不進模型參數或前端，client 生命週期明確 | [前端接線](../../apps/frontend/README.md)、[信任邊界](../architecture/delivery-and-operations.md#4-信任與權限邊界)、本頁 §4–5 |
| 資料、交易與恢復 | 正式來源唯一、目前內容與歷史／發布版本可辨、競爭及結果不明沿原操作核對；診斷不參與業務裁決 | [資料接線](../implementation/data-and-contracts.md)、[保存架構](../architecture/persistence.md) |
| 並行、取消與重試 | 資源有人關閉、工作有人收尾；取消語意不混淆、重試責任不疊乘、已發生效果不重做 | 本頁 §5、[執行接線](../../apps/backend/src/caliburn/modules/agent/README.md) |
| 前端與跨層呈現 | 生成契約有 runtime 驗證；草稿、串流與正式結果分明，過時回應不跨檔案，內容安全呈現 | 本頁 §6、[介面與交付](../../apps/frontend/README.md) |
| 可測性、對照與觀測 | Prompt／Tool／元件在責任邊界替換，沿正式路徑驗證；可從實際輸入追到結果且證據不洩密 | 本頁 §4、§7、[貢獻指南](../../CONTRIBUTING.md#驗證與提交) |
| 效能與持續維護 | I/O、交易、並行量與正文成本有界；依量測找瓶頸，避免重複計算／狀態及為未來泛化 | 本頁 §3–6、[貢獻指南](../../CONTRIBUTING.md#驗證與提交) |

新增產品安全政策、狀態或跨層能力仍先維護其責任契約；不能藉本表擴充認證模型、另造 validator 或更動既有恢復資格。

### 設定、執行與例外

命令沿 [backend README](../../apps/backend/README.md)與 [frontend README](../../apps/frontend/README.md)，規則的實際設定以 pyproject／eslint／tsconfig 為準，不在本頁手抄第二份 config。新增或變更檢查規則時先跑反例確認能報錯，再驗既有程式，記入原任務 evidence；未覆蓋的項目如實列為審查責任。

核對實際受測檔案、版本、設定及例外，本機與交付檢查沿相同入口。工具結果另留意兩個界線：

- Ruff format 與 lint 分開驗：formatter 不排序 import，需相應 lint 規則；不要啟用彼此衝突的格式／lint 要求。
- mypy strict 通過仍須核未檢查模組與 import 產生的 `Any`，不以全域 `ignore_missing_imports`／`follow_imports=skip` 隱藏整片型別缺口。

靜態工具能驗的交給工具；責任、可讀性、測試有效性及資料競爭仍由審查與行為測試負責。依據：[Ruff formatter](https://docs.astral.sh/ruff/formatter/)、[mypy import 管理](https://mypy.readthedocs.io/en/stable/running_mypy.html)。

**格式與例外。** 格式交工具，不手排齊空白；不開啟所有 lint 規則，也不新增第二套 formatter。生成物只在來源／生成器修，不為 lint 手改它。

例外用最窄的 suppression，列原因及 rule code；禁止全檔 `type: ignore`／大範圍停用 lint 掩蓋缺陷。`RUF100` 用於清理已不需要的 noqa，不保證所有人工理由合理。

依據：[Ruff rules](https://docs.astral.sh/ruff/rules/)、[RUF006](https://docs.astral.sh/ruff/rules/asyncio-dangling-task/)、[typed linting](https://typescript-eslint.io/getting-started/typed-linting/)、[no-floating-promises](https://typescript-eslint.io/rules/no-floating-promises/)、[switch exhaustiveness](https://typescript-eslint.io/rules/switch-exhaustiveness-check/)、[no-deprecated](https://typescript-eslint.io/rules/no-deprecated/)。上述是可依需要採用的規則說明；是否啟用以目前配置為準。

**規則維護。** 規則依成熟工程規範、框架契約或可核對的維護／錯誤案例持續修訂，同步本頁、設定與必要回歸；工具設定變動用代表性反例核實檢查效果。

規範能演進，但不能只為讓某個 patch 過關而關掉檢查；也不因此重啟整個專案的架構討論。
