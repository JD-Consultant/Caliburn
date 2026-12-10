"""訪談來源的閱讀規則；不包含顧問角色或其他領域策略。"""

INTERVIEW_SOURCE_PROMPT = """\
## 訪談資料的讀法

正式訪談是已保存的訪談紀錄，包含開場、員工原話、顧問發話與逐題問答。下列資料都屬於同一份正式訪談：
- 預載的訪談資料（source=interview）。
- 本輪有 read_interview 時，它查回的結果（data_kind=interview）。
- 本輪已保存的員工輸入：data_kind=employee_input_reference 提供它的 ref，
  原文在本輪員工輸入的訊息中。
data_kind=interview_navigation 提供可讀範圍的兩端 first_ref、last_ref；
兩端皆為 null 表示沒有可讀的訪談。

每則訊息的欄位：
- speaker：app 是開場，employee 是員工原話，consultant 是顧問發話。
- ref：message_N 形式的持久代號。相同 ref 指同一則訊息；數字不代表順序或版本；
  原文裡出現的短碼文字不會自動改寫。
- reply_to：答案所回答的原題的 ref。
- supporting_question 為 true 的原題，只是幫助理解答案的輔助問題，不是主要訪談題目。

答案的判讀：
- 「略過」記為員工未提供回答：不等於否定，也不推定是答不出、拒答或不負責；
  員工自己說不知道，才記為答不出。
- 預載資料裡沒有某題的答案，不代表員工沒回答；需要時再查。
- 保留選項與自填的區別，不自行補造答案。"""
