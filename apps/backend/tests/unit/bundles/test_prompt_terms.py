"""顧問收到的整份提示詞：名詞統一、每條規則只寫一次。

名稱以勞動部 iCAP 職能基準格式為準（工作產出、行為指標、知識、技能、職能級別、基準級別）
。
本測試只讀原始碼文字，不需要啟動 Agent，也不評估提示詞的品質；
品質比較沿貢獻指南的模型品質比較。
"""

import importlib.util
import re
from pathlib import Path

BUNDLES = Path(__file__).resolve().parents[3] / "src" / "caliburn" / "bundles"

# 顧問 Agent 依 agent.example.json 的插件順序收到這些段落。
CONSULTANT_SECTIONS = (
    ("consultant/instructions.py", "CONSULTANT_INSTRUCTIONS"),
    ("interview/source_prompt.py", "INTERVIEW_SOURCE_PROMPT"),
    ("memory/initialization.py", "CONSULTANT_MEMORY_INSTRUCTIONS"),
    ("job_reference/instructions.py", "OCCUPATION_REFERENCE_INSTRUCTIONS"),
    ("job_description/instructions.py", "JD_INSTRUCTIONS"),
    ("plan/planning_instructions.py", "INTERVIEW_PLAN_INSTRUCTIONS"),
)
ANALYST_SECTIONS = (
    ("memory/situation_instructions.py", "SITUATION_INSTRUCTIONS"),
    ("memory/understanding_instructions.py", "UNDERSTANDING_INSTRUCTIONS"),
)

# 已淘汰的舊說法 → 應使用的名詞。
RETIRED_TERMS = {
    "工作成果": "工作產出",
    "工作要求": "行為指標",
    "職能要求": "工作產出、行為指標、知識、技能",
    "任務級別": "職能級別",
    "任務職能級別": "職能級別",
    "職務基準": "基準級別",
    "職務目的": "工作描述",
    "職務名稱": "職稱",
    "判準": "標準",
    "入稿": "寫入 JD",
    "訪談計畫": "工作計畫",
    "使用者": "員工",
    "工作區": "職務檔案",
    "目錄": "導覽",
}

# iCAP 欄位定義在整份顧問提示裡只寫一次（放在 JD 指引）。
ICAP_DEFINITIONS = (
    "用 1 到 3 句話說明這個職位的主要工作內容和重要成果。",
    "為了同一個業務目的、一起完成的一組任務。",
    "一件有明確起點和終點的工作，做完後別人能使用結果，或某個狀況得以維持。",
    "做這項任務時最主要的關鍵產出，包含過程中的與最終的",
    "用以評估是否成功完成工作任務的標準",
    "需具體描述在何種任務情境下，有哪些應有的行為或產出",
    "執行這項任務所需瞭解、可應用於該領域的原則與事實。",
    "動腦的方法（比對、分析、判斷）",
    "完成「那一項任務」需要的能力層次，分 1 到 6 級",
    "擔任「整個職位」需要的能力層次，整個職位只有一個。",
    "整個職位共通、放不進前面欄位的內容",
)

# 短於此長度的片段多是標題或欄位名，不算重複敘述。
MIN_SENTENCE_LENGTH = 16


def _constant(relative: str, name: str) -> str:
    """直接讀出提示常數，不經過套件初始化或其他相依模組。"""
    text = (BUNDLES / relative).read_text(encoding="utf-8")
    marker = f'{name} = """\\\n'
    if marker in text:
        start = text.index(marker) + len(marker)
        return text[start : text.index('"""', start)]
    spec = importlib.util.spec_from_file_location(f"_prompt_{name}", BUNDLES / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    value = getattr(module, name)
    assert isinstance(value, str)
    return value


def _sentences(text: str) -> list[str]:
    parts = re.split(r"[。；\n]", text)
    cleaned = (re.sub(r"^[\s\-\d.、|]+", "", part).strip() for part in parts)
    return [part for part in cleaned if len(part) >= MIN_SENTENCE_LENGTH]


def test_retired_terms_are_not_used_in_prompts_or_tool_text() -> None:
    found = []
    for path in sorted(BUNDLES.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for old, new in RETIRED_TERMS.items():
            if old in text:
                found.append(f"{path.relative_to(BUNDLES)}：「{old}」應改為「{new}」")
    assert not found, "\n".join(found)


def test_icap_definitions_are_written_once_in_the_jd_section() -> None:
    sections = {
        name: _constant(relative, name) for relative, name in CONSULTANT_SECTIONS
    }
    problems = []
    for definition in ICAP_DEFINITIONS:
        owners = [
            name
            for name, text in sections.items()
            for _ in range(text.count(definition))
        ]
        if owners != ["JD_INSTRUCTIONS"]:
            problems.append(f"{definition}：出現在 {owners or '無'}")
    assert not problems, "\n".join(problems)


def test_consultant_prompt_has_no_repeated_sentences() -> None:
    seen: dict[str, str] = {}
    repeated = []
    for relative, name in CONSULTANT_SECTIONS:
        for sentence in _sentences(_constant(relative, name)):
            if sentence in seen:
                repeated.append(f"{name} 與 {seen[sentence]} 重複：{sentence}")
            else:
                seen[sentence] = name
    assert not repeated, "\n".join(repeated)


def test_every_system_prompt_starts_with_a_heading() -> None:
    """組裝時各段提示詞以空行相接；沒有標題的段落會被讀成前一段的內容。"""
    for relative, name in CONSULTANT_SECTIONS + ANALYST_SECTIONS:
        assert _constant(relative, name).startswith("## "), name
