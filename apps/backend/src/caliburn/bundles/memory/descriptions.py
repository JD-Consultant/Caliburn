"""工作記憶工具與欄位的說明文字；兩層各有一套，避免用錯層。"""

# ruff: noqa: E501 -- 說明按語意分行，保留模型看到的換行。

SITUATION_TOOL_DESCRIPTIONS = {
    "map": "列出目前所有工作情境的標題、摘要和來源。用來找要讀或要改的那一篇。",
    "read": "讀一篇工作情境的全文和來源。修改之前先讀。",
    "create": "新增一篇工作情境。已經有同一件事的情境時，用 update_work_situation。",
    "update": "修改一篇工作情境，沒有列出的部分維持不變。可以一次改標題、摘要、正文和來源。有一處不合格就完全不寫，照回覆修正後再送。",
    "delete": "刪除一篇工作情境。只在內容已經併入另一篇，或員工更正後整篇都不成立時使用；要合併時，先把內容寫進另一篇再刪。",
}

UNDERSTANDING_TOOL_DESCRIPTIONS = {
    "map": "列出目前所有工作理解的標題、摘要和來源。用來找要讀或要改的那一篇。",
    "read": "讀一篇工作理解的全文和來源。修改之前先讀。",
    "create": "新增一篇工作理解。已經有同一種工作的理解時，用 update_work_understanding。",
    "update": "修改一篇工作理解，沒有列出的部分維持不變。可以一次改標題、摘要、正文和來源。有一處不合格就完全不寫，照回覆修正後再送。",
    "delete": "刪除一篇工作理解。支持它的情境不到兩篇，或已經併入另一篇時使用。",
}

REQUEST_CONSOLIDATION_DESCRIPTION = (
    "登記這一輪結束後整理記憶，一輪登記一次就夠。整理在背景進行，回傳成功只表示已登記。"
)

SITUATION_TITLE_DESCRIPTION = "哪一件事，例如「十月新品發表會的籌備」。"
UNDERSTANDING_TITLE_DESCRIPTION = "工作的種類，例如「活動場地安排」。"
SUMMARY_DESCRIPTION = "一到兩句，寫這篇有哪些內容，用來決定要不要讀。"
BODY_DESCRIPTION = "完整正文，用段落寫。"
INTERVIEW_REFERENCES_DESCRIPTION = (
    "支持這篇的訪談訊息編號，例如 message_12；沒有填 []。"
)
SITUATION_REFERENCES_DESCRIPTION = "用到的工作情境標題，照原樣填。"
MESSAGE_REFERENCE_DESCRIPTION = "訊息編號，照原樣填，例如 message_12。"
CHANGES_DESCRIPTION = "要改的欄位，每個欄位只列一次；沒有要改的不用列。"
CHANGE_FIELD_DESCRIPTION = "title 是標題；description 是摘要。"
CHANGE_TEXT_DESCRIPTION = "改好後的完整文字，會取代原文。"
ADD_REFERENCES_DESCRIPTION = "要增加的來源；原有的來源保留。"
REMOVE_REFERENCES_DESCRIPTION = "要移除的來源；其他來源保留。"
BODY_DIFF_DESCRIPTION = """\
要改正文的哪些行（V4A 格式）。
每段以獨立一行 @@ 開始。段裡每一行的第一個字元是記號：- 刪除，+ 新增，空白是保留、只用來定位；記號後面接整行文字。
刪除和保留的行，要和現在的正文完全相同，並且足以分辨是哪一處。每段至少有一行刪除或新增。
要改正文結尾時，在該段最後寫 *** End of File，前面不加記號。
不寫行號、檔名或程式碼框。例如：
@@
-現在的整行文字
+改好的整行文字"""
TARGET_TITLE_DESCRIPTION = "要讀或要改的那一篇的標題，照原樣填。"
