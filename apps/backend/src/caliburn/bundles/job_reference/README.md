# 公版查找 Bundle

讓模型按需搜尋公版及讀取固定來源。模型提示、參數與結果投影由本 Bundle 管理；來源、索引、檢索及本機模型仍由 [occupation_reference](../../modules/occupation_reference/README.md) 管理。

公版只提供訪談查漏方向，不能直接當作員工事實或 JD 引用來源。先取得員工已確認的主要工作，再利用公版的職責和任務名稱補查工作廣度、按缺口讀一項職責的細節；不把全部公版條目變成必問清單。查無結果或服務暫時不可用時，訪談仍可繼續。這些方法由 [instructions.py](instructions.py) 提供，工具及欄位的正式說明由 [descriptions.py](descriptions.py) 提供。

## 啟用與依賴

在 Agent 配置加入：

```json
{"module":"caliburn.bundles.job_reference","config":{"max_result_characters":1000000}}
```

`max_result_characters` 可省略，預設 1,000,000，必須為正整數。完整 JSON 超量回 `read_limit_exceeded`，不截斷概要或職責。配置只接受這一欄。

後端啟動必須依[公版模組配置](../../modules/occupation_reference/README.md#明示配置與本機模型)設定 `CALIBURN_REBUILD_REFERENCE_CONFIG`，備妥相容索引與本機權重。公版資源在 Agent 啟用時開啟、隨後端關閉；工具由 Bundle 配置獨立啟停。

Host 綁定 [services.py](services.py) 的 `REFERENCE_SEARCH`（公版模組的應用層介面 `ReferenceSearch`）及 `REFERENCE_IDS`（共用 `ModelReferences`）。Bundle 直接呼叫應用層，不經 HTTP，也不建立模型、Qdrant client 或短碼儲存。搜尋、來源讀取及短碼操作都在背景執行緒執行，不阻塞其他使用者；讀取不載入 embedding 模型。

`create_bundle` 提供名為 `job_reference` 的單一 Plugin，攜帶提示與兩個工具。搜尋另透過 Host 已綁定的 `INTERVIEW_QUERIES` 取得訪談。讀既有訪談只需要模組查詢服務。若要在搜尋時包含本輪新發話，需啟用 Interview 的保存 Plugin。

## 模型可見契約

| 工具 | 模型參數與結果 |
|---|---|
| `search_occupation_references` | 傳 `{}`。系統依目前 Workspace 的有效訪談順序串接已保存的員工發話與實際作答，排除開場、顧問發話及略過。最多五份候選，每份只含辨認所需的內容：短碼、名稱、職位概述，以及全部職責（附 `duty_id`）和任務的名稱。 |
| `read_occupation_reference` | `reference_id` 為已提供的 `occupation_<正整數>` 短碼，與 `duty_id` 都必填。指定 `duty_id`（如 `u2`）回這項職責的全部任務及 O/P/K/S；`duty_id=null` 回整份概要，即候選內容加上整體級別、職業分類、態度與註解。 |

工具 Schema 拒絕額外欄位，`ToolRuntime` 與 Workspace 不屬於模型參數。搜尋回 `{"references":[...]}`；讀概要直接回一個公版物件，讀職責直接回一個職責物件。職責內容保留每個任務群組的全部名稱、多個職能區塊、原件級別及 O/P/K/S（工作產出／行為指標／知識／技能）；null 和空陣列不補造為已知值，職能級別不是員工評分。

模型回傳沿模組同一清洗規則整理正文，接合排版斷行、移除結構編號與重複前綴，保留原文、數字、限制及註號。條目只回文字，不回公版代碼。概要與職責皆含同份來源的 `notes`（先決條件與補充註解），供對照正文裡的註號。缺漏內容不補造，未知級別保留 null。

搜尋候選最相近的在前，不提供分數。搜尋只列名稱、讀取以職責為單位，是為了讓模型先比較多份公版，需要時才取得細節：候選列出任務名稱，因為約三成任務從職責名稱看不出來；讀取一次給整項職責，可一併看到相關任務。做法參考 [Anthropic 的工具設計指引](https://www.anthropic.com/engineering/writing-tools-for-agents)與 [OpenAI 的 search／fetch 分工](https://developers.openai.com/api/docs/mcp)。

## 短碼提交與來源回讀

下圖只畫有結果的成功搜尋及後續職責回讀；公版模組內部的 D/T 檢索沿模組流程圖，錯誤與取消沿下方說明。

![公版查找 Bundle：短碼提交與來源回讀](../../../../../../docs/diagrams/occupation-reference/tool-read-sequence.png)

[放大 SVG](../../../../../../docs/diagrams/occupation-reference/tool-read-sequence.svg) · [圖源](../../../../../../docs/diagrams/occupation-reference/tool-read-sequence.mmd)

搜尋批次取得本 Workspace 的公版短碼，提交完成後才將結果交給模型。Workspace 從可信 `ToolRuntime.state` 取得，模型不能指定。讀取先經共用服務解析短碼，再核對種類並呼叫公版模組；不接受 UUID 捷徑。格式不符（含其他種類前綴或 UUID）先回 `invalid_arguments`；格式合法的 `occupation_<n>` 若未知、跨 Workspace 或解析種類不符，才回 `invalid_reference`，提供核對／搜尋指引。

公版模組使用固定來源 UUID，來源全域共用；只有模型別名依 Workspace 保存。同一 Workspace 的相同來源維持同碼，取消不回收；停用 Bundle 不刪別名，Workspace 整份刪除由共用服務的資料表約束清理。文件內 `uN` 職責定位與官方代碼不另外配號；來源失效不能以同名新版替代。

公版可直接查找及讀取，不提供選用、否認保存或業務取消接點；沒有 Bundle 自有 map、業務 State 或初始化 Hook。模型定位使用共用短碼；模型可見契約由本 Bundle 的 Schema、說明及行為測試維護。

## 取消、恢復與失敗

「唯讀」指不修改公版來源或員工業務資料；搜尋可能新建共用短碼。別名一旦提交，即使稍後取消或工具輸出超量，也不回收或把序號重新分配。Bundle 不保存選用狀態，也不負責撤回來源；取消時已開始的推論會在背景做完，結果不採用。

已知輸入、來源、索引或依賴錯誤回安全的 `status/code/message/next_action`；未知錯誤沿正式失敗路徑傳遞，不能當空候選。工具結果沿 Agent 既有模型請求及 Checkpoint 保存。停用 Bundle 不影響公版來源或索引維護。

只有成功搜尋的空 `references` 表示本次沒有候選。尚無員工內容時回 `no_employee_interview`。訪談再長都會完整送去搜尋，長文字由 Occupation Reference 分段計算。其他拒絕與工具輸出容量規則見 [errors.py](errors.py)。恢復沿用已保存的工具結果與既有短碼，未保存完成的呼叫沿 Agent 的重做規則處理。
