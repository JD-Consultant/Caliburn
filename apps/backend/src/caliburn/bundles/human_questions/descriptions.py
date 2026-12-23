"""提問工具與欄位的說明文字。"""

# ruff: noqa: E501 -- 說明按語意分行，保留模型看到的換行。

ASK_USER_QUESTION_DESCRIPTION = """\
用選項卡片向員工提問，並等員工回答後再繼續。
只在答案是幾個清楚的選項，而且沒有答案就不能往下做時使用，例如確認是當天交還是隔天交。
請員工描述工作時，直接在回覆裡問，不用這個工具。
員工可以選選項、自己填寫或略過。回傳每一題的答案；略過不代表否定。"""

QUESTIONS_DESCRIPTION = "彼此沒有先後關係、可以一起回答的題目。"
QUESTION_DESCRIPTION = "一個完整的問題，例如「短少的貨，是當天通知採購，還是隔天？」"
HEADER_DESCRIPTION = "幾個字的標題；不需要時填 null。"
OPTIONS_DESCRIPTION = (
    "2 到 4 個不同的答案，取自員工說過的話、工作記憶或公版。員工可以另外填寫。"
)
OPTION_LABEL_DESCRIPTION = "選項的文字，同一題不重複。"
OPTION_NOTE_DESCRIPTION = "選項的一句補充；不需要時填 null。"
MULTI_SELECT_DESCRIPTION = "可以選好幾個時填 true。"
