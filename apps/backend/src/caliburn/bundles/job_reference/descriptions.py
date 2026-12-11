"""公版查找用途與清洗結果說明，模型定位使用共用公版短碼。"""

SEARCH_DESCRIPTION = (
    "用目前職務檔案已保存的員工訪談（發話及作答）找公版候選。傳 {}。"
    "可用新增的訪談事實更新候選。"
    "查已定位公版時用 read_occupation_reference。\n"
    "成功回 references，最多五筆。每筆有公版定位 reference_id、名稱 title、"
    "原件代碼 ocs_code、職位概述 overview、整體級別 ocs_level，"
    "以及全部已解析的任務導覽 units[].tasks[]。"
    "任務導覽有名稱、task_id 與職能區塊數 competency_block_count。"
    "用 reference_id 及 task_id 按需讀任務詳情。"
    "職業分類、態度及原件註解可在公版導覽查讀。"
    "references 為空表示本次沒有候選。status=rejected 時依 next_action 處理。"
)

READ_DESCRIPTION = (
    "讀已定位公版的任務導覽或單項任務詳情。已有所需內容時直接沿用。\n"
    "task_id 傳 null 時讀公版導覽，回完整任務導覽、職業分類、態度及原件註解。"
    "讀任務詳情時，回 names 與已解析的 competency_blocks。各區塊有原件級別 "
    "competency_level、工作產出 outputs、行為指標 indicators、"
    "知識 knowledge 和技能 skills。notes 是同份公版的註解，可用來核對正文註號。"
    "級別 null 表示未知，空陣列表示無已解析內容。"
    "status=rejected 時依 next_action 處理。"
)

REFERENCE_ID_DESCRIPTION = (
    "原樣使用工具回傳的公版短碼 reference_id，例如 occupation_101。"
    "公版名稱、ocs_code、UUID 或檔名不能作為此參數。"
)

TASK_ID_DESCRIPTION = (
    "讀任務導覽時傳 null。讀單項任務詳情時，原樣使用同一份公版的 "
    "units[].tasks[].task_id，例如 u2-t3。原件任務代碼如 T1.1 不能代用。"
)
