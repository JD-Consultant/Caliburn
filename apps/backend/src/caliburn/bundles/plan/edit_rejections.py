"""把計畫編修的拒絕原因寫成模型能照做的一句話；原因由編修規則判定。"""

from typing import assert_never

from caliburn.shared.domain.text_editing.errors import TextEditReason


def describe_edit_rejection(reason: TextEditReason) -> tuple[str, str]:
    """回傳「錯在哪裡」與「怎麼改」；新增原因卻沒有寫改法時，型別檢查會失敗。"""
    match reason:
        case "wrong_list_marker":
            return (
                "這一行多寫或少寫了清單的「- 」。",
                "照計畫原樣寫：計畫裡這一行開頭有「- 」，刪除時寫成「-- 」；"
                "開頭沒有「- 」，例如「現在：」，刪除時只加一個「-」。",
            )
        case "line_not_found":
            return (
                "計畫裡沒有這一行。",
                "用 read_interview_plan 讀現在的計畫，把這一行照原文整行填。",
            )
        case "lines_not_adjacent":
            return (
                "這幾行都在計畫裡，但沒有連在一起。",
                "分成幾段，每段只放相鄰的行，各以一行 @@ 開始。",
            )
        case "context_out_of_order":
            return (
                "這段原文在計畫裡，但排在前一段修改的前面。",
                "各段照原文先後排列，再送出。",
            )
        case "context_not_at_end":
            return (
                "這段後面寫了 *** End of File，但它不是計畫的最後幾行。",
                "拿掉 *** End of File，其他不變，再送出。",
            )
        case "anchor_not_found" | "blank_anchor":
            return (
                "在計畫裡找不到 @@ 後面的原文。",
                "@@ 單獨一行，後面不寫字；要用來定位的原文放在下一行，前面加一個空白。",
            )
        case "multiple_matches":
            return (
                "計畫裡不只一處有這段文字。",
                "多放前後相鄰的一兩行當保留行，讓它只對得到一處。",
            )
        case "missing_line_prefix":
            return (
                "有一行開頭沒有記號。",
                "刪除的行加「-」，新增的行加「+」，照原樣保留的行加一個空白。",
            )
        case "missing_hunk_header":
            return (
                "有一段前面沒有 @@。",
                "每段前面都加上獨立一行 @@，再送出。",
            )
        case "hunk_without_edit_or_context":
            return (
                "有一段沒有要增刪的行，或沒有原文可以定位。",
                "每段至少放一行新增或刪除，加上一行相鄰的原文；"
                "要加在計畫最後，就在段尾寫 *** End of File。",
            )
        case "content_after_end_of_file":
            return (
                "*** End of File 後面還有內容。",
                "把它移到整份修改的最後一行。",
            )
        case "empty_hunk":
            return ("@@ 後面沒有任何要改的行。", "多出來的 @@ 拿掉，再送出。")
        case "empty_update":
            return ("沒有寫要改什麼。", "從一行 @@ 開始，寫出要增刪的行。")
        case "numeric_header":
            return ("@@ 後面不能放行號。", "@@ 單獨一行，用原文定位。")
        case "file_envelope":
            return (
                "多寫了檔名或外層標記。",
                "只留 @@ 開始的修改段落，再送出。",
            )
        case "unsupported_control_character":
            return (
                "diff 裡有特殊控制字元。",
                "拿掉特殊控制字元，其他文字不變，再送出。",
            )
        case "body_too_long" | "revised_body_too_long":
            return (
                "改好的計畫太長。",
                "把文字寫短；整份計畫最多 16,000 字元。",
            )
        case "patch_too_long" | "too_many_hunks" | "scan_too_large":
            return (
                "這次修改太長或太多段。",
                "分成幾次改，每次少改幾段、少放保留行。",
            )
        case _:
            assert_never(reason)
