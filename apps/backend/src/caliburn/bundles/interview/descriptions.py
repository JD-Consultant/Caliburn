"""訪談讀取工具與欄位的說明文字。"""

# ruff: noqa: E501 -- 說明按語意分行，保留模型看到的換行。

READ_INTERVIEW_DESCRIPTION = """\
讀取已保存的訪談原文。要確認員工的原話、更正，或替一句話找根據，而眼前的資料看不到時使用。
已經看得到的訊息，不必再讀。只讀取，不會改變任何內容。
依訪談順序回傳每則訊息的編號（ref）、說話的人、種類、文字，以及它回答的原題（reply_to）。
有一則讀不到，或內容太長，這次就完全不回傳；照 next_action 修正或分次讀。"""

QUERY_DESCRIPTION = "要讀指定的幾則，用 messages；要讀連續的一段，用 range。"
REFS_DESCRIPTION = (
    "訊息編號，照原樣填，例如 message_12。要看一則回答的原題，填它的 reply_to。"
)
START_REF_DESCRIPTION = (
    "第一則的訊息編號，會包含這一則。從頭讀時，填訪談導覽的 first_ref。"
)
END_REF_DESCRIPTION = (
    "最後一則的訊息編號，會包含這一則。讀到最後時，填訪談導覽的 last_ref。"
)
