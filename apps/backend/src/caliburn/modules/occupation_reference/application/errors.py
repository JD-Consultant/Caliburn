"""公版查讀失敗；由各接入方式轉譯，不當成沒有結果。"""


class ReferenceNotFoundError(LookupError):
    """目前的索引沒有這份公版，或公版沒有這項任務。"""


class ReferenceIndexError(RuntimeError):
    """索引尚未建好，或與目前的模型、前處理不相容。"""


class ReferenceProviderError(RuntimeError):
    """模型或向量資料庫沒有完成這次工作。"""


class ReferenceUnavailableError(RuntimeError):
    """模型或向量資料庫沒有備妥，或無法連線。"""
