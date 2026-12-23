"""公版工具與欄位的說明文字。"""

# ruff: noqa: E501 -- 說明按語意分行，保留模型看到的換行。

SEARCH_DESCRIPTION = """\
用這位員工說過的全部內容，找最多五份相近的公版。不需要參數，傳 {}。
每次都用全部內容搜尋，不能指定某一項工作。已經有公版短碼時，用 read_occupation_reference。
只讀取資料，不會改變 JD 或計畫。
每份回傳短碼 reference_id、名稱、工作概述、整體級別和完整的任務導覽；不含行為指標、知識和技能。
references 是空的，表示這次沒有找到，不代表員工沒有這些工作。rejected 時照 next_action 處理。"""

READ_DESCRIPTION = """\
讀一份已經找到的公版。
要看一項任務的工作產出、行為指標、知識、技能和級別時，填那一項的 task_id。
任務導覽已經看不到，或要看態度、職業分類和註解時，task_id 填 null。
還沒有短碼時，先用 search_occupation_references。只讀取資料，不會改變 JD 或計畫。
級別是 null 表示公版沒有寫；空的清單表示沒有內容。rejected 時照 next_action 處理。"""

REFERENCE_ID_DESCRIPTION = (
    "工具回傳的公版短碼，照原樣填，例如 occupation_101。不填名稱或公版代碼。"
)

TASK_ID_DESCRIPTION = "任務導覽裡的 task_id，照原樣填，例如 u2-t3；不填 T1.1 這種公版原有的編號。要讀整份導覽時填 null。"
