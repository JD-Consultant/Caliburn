"""JD 工具與欄位的說明文字；欄位的定義與寫法在 instructions.py。"""

# ruff: noqa: E501 -- 說明按語意分行，保留模型看到的換行。

READ_JD_DESCRIPTION = """\
讀取目前的 JD。JD 導覽只有名稱和短碼；需要全文、來源，或要核對整份 JD 時使用。
導覽已經足夠找到項目時，不必呼叫。只讀取，不會改變 JD。
回傳內容、短碼和來源。JD 還沒有內容，和找不到指定的項目，會分開說明。"""

READ_JD_CHANGES_DESCRIPTION = """\
比較一筆工作記憶引用的來源，在引用當時和現在有什麼不同。引用標示 source_changed 時使用。
只比較來源，不比較 JD 的文字；JD 被人直接修改的部分，在本輪資料裡。只讀取，不會確認引用。
回傳前後兩版的內容。來源已被刪除時會說明，不會用同名的項目代替。"""

CREATE_JD_TASK_DESCRIPTION = """\
新增一項工作任務，並一次帶入目前已知的職能級別、工作產出、行為指標、知識和技能。
用於 JD 還沒有的工作；已經有同一件工作時，用 revise_jd_item。
知道這件工作做完會得到什麼結果，才新增；其他還不知道的欄位留空。沒有指定職責時，任務會放在「未分類」。
新建的知識和技能會自動連到這項任務，但不會帶入任務的來源。
回傳任務的短碼，以及新建的產出、行為指標、知識、技能的短碼。"""

CREATE_JD_ITEM_DESCRIPTION = """\
新增一項主要職責、知識、技能、態度，或說明與補充事項。
工作任務用 create_jd_task。某項任務要用的新知識或新技能，在 create_jd_task 或 revise_jd_item 一起建立；
用本工具建立的知識和技能，不會連到任何任務。
回傳新項目的短碼。"""

REVISE_JD_ITEM_DESCRIPTION = """\
修改一個已經存在的項目，可以在同一次做多項修改。沒有列出的內容維持不變。
每種項目都能改文字；權重只有主要職責有。
工作任務還可以改職能級別，新增、修改、移除產出和行為指標，並建立、連結、取消連結知識和技能。
來源可以增加、移除，或確認仍然支持現在的文字；產出和行為指標沒有自己的來源，要加在所屬的任務。
知識和技能由多項任務共用，改名稱會影響所有連到它的任務。
職稱、工作描述和基準級別用 revise_jd_profile；換職責或調整順序用 move_jd_item。
回傳是否有變更，以及新增項目的短碼。"""

REVISE_JD_PROFILE_DESCRIPTION = """\
修改職稱、工作描述、基準級別，以及這三項共用的來源。沒有列出的欄位維持不變。
職責、任務和其他項目用 revise_jd_item。
回傳是否有變更。"""

MOVE_JD_ITEM_DESCRIPTION = """\
調整項目的順序，或把工作任務移到另一項主要職責。項目的短碼、內容和來源都會保留。
任務換到另一項職責時，可以在同一次修改它的內容；只調整順序時不行。只改內容，用 revise_jd_item。
回傳是否有移動。"""

DELETE_JD_ITEM_DESCRIPTION = """\
刪除一個項目。用於內容重複，或員工確認這不是這個職位的工作。
刪除職責：底下的任務會移到「未分類」。
刪除任務：它的產出、行為指標和來源一起刪除，知識和技能保留。
刪除知識或技能：會從所有任務移除。只有一項任務不再需要它時，用 revise_jd_item 取消連結。
只刪一筆產出或行為指標時，用 revise_jd_item。
回傳是否已刪除，以及受影響的任務數。"""

NEW_ITEM_FIELD = "先選 kind，再填那一種項目的欄位。"
ITEM_CHANGES_FIELD = "每一項修改先選 action：文字用 set_field；產出和行為指標用 _detail 結尾的；知識和技能用 _capability 結尾的；來源用 _source 結尾的；讀過來源、確定它仍然支持現在的文字，用 confirm_reference_alignment。"
PROFILE_CHANGES_FIELD = "每一項修改先選 action：文字用 set_field；基準級別用 set_baseline_competency_level；來源用 _source 結尾的；讀過來源、確定它仍然支持現在的文字，用 confirm_reference_alignment。"
SOURCE_QUERY_FIELD = "kind 固定填 source，再填引用編號。"
BASELINE_LEVEL_FIELD = "還不能判斷時填 null。"
DUTY_NAME_FIELD = (
    "名詞短語，寫出負責的範圍，例如「庫存管理」。只有一個結果的工作是任務，不填在這裡。"
)
DUTY_WEIGHT_FIELD = "單位是百分比；員工沒說填 null。"
TASK_NAME_FIELD = (
    "名詞短語，寫出處理的對象和工作，例如「到貨數量驗收」。一項任務只有一個結果。"
)
PARENT_DUTY_FIELD = "主要職責的短碼，例如 duty_2；還看不出歸屬時填 null。"
COMPETENCY_LEVEL_FIELD = "還不能判斷時填 null。"
ATTITUDE_NAME_FIELD = "從官方名稱選：主動積極、正直誠實、親和力、持續學習、自我管理、自信心、追求卓越、團隊意識、彈性、壓力容忍、應對不確定性、好奇開放、冒險挑戰、謹慎細心。都不符合時才自己命名。"
ATTITUDE_NOTE_FIELD = "一句話，寫這個態度在這份工作中的表現；不需要時填 null。"
SUPPLEMENTARY_NOTE_FIELD = "一筆寫一件事，例如「須持有堆高機操作證」。"
SOURCES_FIELD = "直接支持這筆內容的來源；沒有填 []。"
READ_REF_FIELD = "照 JD 導覽或工具回傳的原樣填，例如 task_3。"
DETAIL_REF_FIELD = (
    "這項任務的產出或行為指標的短碼，照原樣填，例如 outcome_3、requirement_5。"
)
CAPABILITY_REF_FIELD = "知識或技能的短碼，照原樣填，例如 knowledge_3、skill_5。"
CAPABILITY_NAME_FIELD = "知識：名詞短語，例如「危險品存放規定」；技能：名詞短語，寫能力，不寫做了什麼事，例如「盤點差異分析能力」。"
OUTCOMES_FIELD = "這項任務的工作產出，一份一筆；沒有填 []。"
REQUIREMENTS_FIELD = "這項任務的行為指標，一種情況一筆；沒有填 []。"
OUTCOME_FIELD = "一筆寫一份文件、表單、報表或紀錄的名稱，例如「驗收單」。"
REQUIREMENT_FIELD = "一筆寫一種情況，文件和系統名稱加【】，例如「倉管人員於到貨時，依據【採購單】核對數量，相符後在【倉儲系統】完成收貨。」"
TASK_KNOWLEDGE_FIELD = (
    "這項任務要用的知識：JD 已經有的填 existing，沒有的填 new；沒有填 []。"
)
TASK_SKILLS_FIELD = (
    "這項任務要用的技能：JD 已經有的填 existing，沒有的填 new；沒有填 []。"
)
CAPABILITY_KIND_FIELD = "knowledge 是知識；skill 是技能。"
CAPABILITY_LINK_FIELD = (
    "link 讓這項任務用到它；unlink 只取消這項任務的連結，項目仍然保留。"
)
CAPABILITY_ORDER_FIELD = (
    "要排在哪一項前面，填同一任務、同類項目的短碼；排到最後填 null。"
)
ITEM_FIELD_FIELD = "職責、任務、知識、技能用 name；態度用 name 或 description；工作產出、行為指標、說明與補充事項用 text。"
NEW_TEXT_FIELD = "改好後的完整文字，會取代整段原文；要保留的部分也要寫進去。"
DETAIL_KIND_FIELD = "outcome 是工作產出；requirement 是行為指標。"
DETAIL_TEXT_FIELD = "工作產出：一筆寫一份文件、表單、報表或紀錄的名稱，例如「驗收單」。行為指標：一筆寫一種情況，文件和系統名稱加【】，例如「倉管人員於到貨時，依據【採購單】核對數量，相符後在【倉儲系統】完成收貨。」"
PROFILE_FIELD_FIELD = "job_title 是職稱；purpose 是工作描述。"
PROFILE_TEXT_FIELD = "完整的新文字，會取代原文。職稱：公司使用的職位名稱，例如「倉管人員」。工作描述：一段話，先寫主要工作，再寫重要成果。"
INTERVIEW_REF_FIELD = "員工原話的訊息編號，照原樣填，例如 message_12。"
MEMORY_KIND_FIELD = "work_situation 是工作情境；work_understanding 是工作理解。"
MEMORY_TITLE_FIELD = "已讀過全文的那一篇的完整標題，照原樣填。"
CITATION_REF_FIELD = "read_jd 讀到的引用編號，照原樣填，例如 citation_4。"
CHANGED_CITATION_FIELD = "標示 source_changed 的引用編號，照原樣填，例如 citation_4。"
READ_VIEW_FIELD = "map 是導覽，只有名稱和短碼；item 是一個項目的全文，或一筆引用的來源；full 是整份 JD。"
READ_TARGET_FIELD = "view 是 item 時，填項目的短碼或引用編號；其他時候填 null。"
MOVE_CONTENT_FIELD = "任務換到另一項職責時，一起修改的內容；其他時候填 []。"
MOVE_BEFORE_FIELD = "要排在哪一項前面，填目的地同一組項目的短碼；排到最後填 null。"
NEW_PARENT_FIELD = "要移到的主要職責短碼，例如 duty_2；移到「未分類」填 null。"
DESTINATION_FIELD = (
    "current_container 留在原來的位置，只調整順序；task_parent 把任務移到另一項職責。"
)
