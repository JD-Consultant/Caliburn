"""把工作記憶編修的拒絕原因寫成模型能照做的一句話；原因由編修規則判定。"""

from typing import assert_never

from caliburn.shared.domain.text_editing.errors import TextEditReason

_FIX_THIS_PLACE = "只改好這一處，其他修改不變，再送出。"


def describe_edit_rejection(reason: TextEditReason) -> tuple[str, str]:
    """回傳「錯在哪裡」與「怎麼改」；新增原因卻沒有寫改法時，型別檢查會失敗。"""
    match reason:
        case "wrong_list_marker":
            return (
                "這一行多寫或少寫了清單的「- 」",
                "照正文原樣寫：正文這一行開頭有「- 」才寫，沒有就拿掉。",
            )
        case "line_not_found":
            return (
                "正文沒有這一行",
                "讀這一篇現在的正文，把這一行照原文整行填。",
            )
        case "lines_not_adjacent":
            return (
                "這幾行都在正文裡，但沒有連在一起",
                "分成幾段，每段只放相鄰的行，各以一行 @@ 開始。",
            )
        case "context_out_of_order":
            return (
                "這段原文在正文裡，但排在前一段修改的前面",
                "各段照正文由上到下排列，再送出。",
            )
        case "context_not_at_end":
            return (
                "這段後面寫了 *** End of File，但它不是正文的最後幾行",
                "拿掉 *** End of File，其他不變，再送出。",
            )
        case "anchor_not_found":
            return (
                "在現在的正文找不到 @@ 後面的原文",
                "@@ 單獨一行，後面不寫字；要用來定位的原文放在下一行，前面加一個空白。",
            )
        case "blank_anchor":
            return ("@@ 後面用來定位的原文不能是空白", _FIX_THIS_PLACE)
        case "multiple_matches":
            return (
                "正文裡不只一處有這段文字",
                "多放前後相鄰的一兩行當保留行，讓它只對得到一處。",
            )
        case "missing_line_prefix":
            return ("段裡每一行都要以一個空白、- 或 + 開頭", _FIX_THIS_PLACE)
        case "missing_hunk_header":
            return ("每一段都要以獨立一行 @@ 開始", _FIX_THIS_PLACE)
        case "hunk_without_edit_or_context":
            return (
                "每段至少要有一行新增或刪除，並有一行原文用來定位；"
                "要加在正文結尾時，在段尾寫 *** End of File",
                _FIX_THIS_PLACE,
            )
        case "content_after_end_of_file":
            return (
                "*** End of File 只能放在整份修改的最後一行",
                _FIX_THIS_PLACE,
            )
        case "empty_hunk":
            return (
                "@@ 後面沒有任何要改的行",
                "最後多了一行 @@，就拿掉再送出；"
                "還要改另一處，就在 @@ 後面寫出原文和要增刪的行。",
            )
        case "empty_update":
            return ("沒有寫要改什麼", "從一行 @@ 開始，寫出要增刪的行。")
        case "numeric_header":
            return ("@@ 後面不能放行號", "@@ 單獨一行，用原文定位。")
        case "file_envelope":
            return ("只寫要改的段落，拿掉檔名和其他外層標記", _FIX_THIS_PLACE)
        case "unsupported_control_character":
            return (
                "修改內容有特殊控制字元",
                "拿掉特殊控制字元，其他文字不變，再送出。",
            )
        case "body_too_long":
            return (
                "這一篇現在的正文太長，不能再改",
                "保留原稿，不要重試；新的內容另外寫成一篇。",
            )
        case "patch_too_long":
            return (
                "這次修改太長",
                "分成幾次改，每次成功後照最新的正文再改下一處；"
                "只改一行還是太長，就保留原稿，不再重試。",
            )
        case "too_many_hunks":
            return (
                "一次改太多段",
                "分成幾次改，每次成功後照最新的正文再改下一處。",
            )
        case "scan_too_large":
            return (
                "用來定位的文字太多",
                "一次只改一處，只留下分辨得出位置的那幾行；"
                "還是不行，就保留原稿，不再重試。",
            )
        case "revised_body_too_long":
            return (
                "改好的正文太長",
                "合併重複的說法，事實和條件都留著；"
                "還是太長，就保留原稿，新的內容另外寫成一篇。",
            )
        case _:
            assert_never(reason)
