"""公版工具與欄位的說明文字。"""

# ruff: noqa: E501 -- 說明按語意分行，保留模型看到的換行。

SEARCH_DESCRIPTION = """\
用這位員工說過的全部內容，找最多五份相近的公版。不需要參數，傳 {}。
每次都用全部內容搜尋，不能指定某一項工作。已經有公版短碼時，用 read_occupation_reference。
只讀取資料，不會改變 JD 或計畫。
每份回傳短碼 reference_id、名稱、工作概述，以及全部職責和任務的名稱；不含工作產出、行為指標、知識、技能和級別。
references 是空的，表示這次沒有找到，不代表員工沒有這些工作。rejected 時照 next_action 處理。"""

READ_DESCRIPTION = """\
讀一份已經找到的公版，一次讀一項職責。
填 duty_id 時，回傳這項職責的全部任務，含工作產出、行為指標、知識、技能和級別。
職責和任務的名稱已經看不到，或要看態度、職業分類、整體級別和註解時，duty_id 填 null。
還沒有短碼時，先用 search_occupation_references。只讀取資料，不會改變 JD 或計畫。
級別是 null 表示公版沒有寫；空的清單表示沒有內容。rejected 時照 next_action 處理。"""

REFERENCE_ID_DESCRIPTION = (
    "工具回傳的公版短碼，照原樣填，例如 occupation_101。不填名稱或公版代碼。"
)

DUTY_ID_DESCRIPTION = "公版裡那一項職責的 duty_id，照原樣填，例如 u2；不填 T1 這種公版原有的編號。要讀整份概要時填 null。"
