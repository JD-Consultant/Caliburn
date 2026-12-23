"""JD 的提示、工具與流程可獨立選取，仍沿同一正式請求初始化器。"""

import asyncio

import httpx2
import pytest
from langgraph.checkpoint.memory import InMemorySaver
from openai.types.responses.response_create_params import ResponseCreateParamsBase

from caliburn.bundles.job_description import create_bundle
from caliburn.bundles.job_description.instructions import JD_INSTRUCTIONS
from caliburn.modules.agent.bootstrap import BundleConfig, load_plugins, open_agent
from caliburn.modules.agent.infrastructure.openai.request_initialization import (
    OpenAIRequestInitializer,
)
from caliburn.modules.agent.plugins.contracts import AgentBundle, AgentPlugin
from caliburn.modules.agent.plugins.services import ServiceBinding
from tests.unit.modules.agent.offline_openai import MODEL_REQUEST, offline_client


def request_for(plugins: tuple[AgentPlugin, ...]) -> ResponseCreateParamsBase:
    initializer = OpenAIRequestInitializer(
        MODEL_REQUEST,
        tuple(tool for plugin in plugins for tool in plugin.tools),
        tuple(section for plugin in plugins for section in plugin.prompt_sections),
    )
    return initializer.initialize({"turn_input": "讀取目前 JD"})["model_request"]


def test_combined_instructions_keep_pause_and_partial_delivery_compatible() -> None:
    """驗證正式請求攜帶兩個角色的交付條件，不推論模型一定遵循。"""
    plugins = load_plugins(
        (
            BundleConfig("caliburn.bundles.consultant"),
            BundleConfig("caliburn.bundles.job_description"),
        )
    )
    instructions = str(request_for(plugins)["instructions"])
    assert "員工要求暫停或結束時，立即停止追問" in instructions
    assert "先保存基準級別，" not in instructions
    assert "基準級別尚未確定也可交付初稿" in instructions
    assert "無法確認時保留未分類任務" in instructions
    assert "員工選定的職責才算歸屬" not in instructions
    assert "員工不確定，由主管決定" not in instructions


def test_consultant_request_distinguishes_task_scope_from_authority() -> None:
    plugins = load_plugins((BundleConfig("caliburn.bundles.consultant"),))
    instructions = str(request_for(plugins)["instructions"])
    assert "先寫各種解釋共同支持的內容" in instructions
    assert "每次只比較一項責任是否由本人承擔" in instructions
    assert "低頻不能抵銷高風險" in instructions
    assert "先問答案會影響多項任務的共同條件" in instructions
    assert "若改由本人核決，重新判斷本人交付的結果與級別" in instructions
    assert "逐一核對共用該說法的任務" in instructions
    assert "優先釐清可能錯列本人決定權或漏掉高風險交接的缺口" in instructions


def test_interview_covers_every_work_item_and_keeps_answered_unknowns() -> None:
    """盤點、逐項問過一輪與已問過的未知須同時出現在正式請求。"""
    plugins = load_plugins(
        (
            BundleConfig("caliburn.bundles.consultant"),
            BundleConfig("caliburn.bundles.plan", plugins=("plan_prompt",)),
        )
    )
    instructions = str(request_for(plugins)["instructions"])
    assert "直到員工明確表示沒有了或想不到了，才轉入階段三" in instructions
    assert "一項工作問過一輪就換下一項" in instructions
    assert "一點答不出，不代表整項工作問完" in instructions
    assert "每項工作從平常的做法問起" in instructions
    assert "目前只知道名稱的工作，也先用員工的說法建立任務" in instructions
    assert "改寫或濃縮工作計畫時照樣保留" in instructions
    assert "已給員工補充其他範圍的機會" not in instructions


def test_jd_request_keeps_level_and_reference_decisions_explicit() -> None:
    instructions = str(request_for(create_bundle({}).plugins)["instructions"])
    assert "同一結果的操作步驟只算一項" in instructions
    assert "即使任務數較少也採主要工作的級別" in instructions
    assert "以最多數為準" not in instructions
    assert "領先數必須大於未定級任務數" in instructions
    assert "重開主題有新事實時重新判斷" in instructions
    assert "修改正文不會解除引用的待核對標記" in instructions


def test_replacing_prompt_preserves_tool_declarations_and_lifecycle() -> None:
    original = create_bundle({}).plugins
    replacement = AgentPlugin(name="alternate_jd_prompt", prompt_sections=("替代提示",))
    selected = load_plugins(
        (
            BundleConfig(
                "caliburn.bundles.job_description",
                plugins=tuple(
                    plugin.name for plugin in original if not plugin.prompt_sections
                ),
            ),
        )
    )
    baseline = request_for(original)
    changed = request_for((*selected, replacement))

    assert changed["tools"] == baseline["tools"]
    assert len(list(changed["tools"])) == 8
    assert changed["instructions"] == "替代提示"
    assert JD_INSTRUCTIONS in str(baseline["instructions"])
    assert any(plugin.on_turn_start for plugin in selected)
    assert any(plugin.on_turn_end for plugin in selected)
    assert any(plugin.on_turn_cancel for plugin in selected)


def test_disabling_manual_changes_preserves_tools_and_turn_capture() -> None:
    original = create_bundle({}).plugins
    selected = load_plugins(
        (
            BundleConfig(
                "caliburn.bundles.job_description",
                plugins=tuple(
                    plugin.name for plugin in original if not plugin.before_model_step
                ),
            ),
        )
    )

    assert request_for(selected)["tools"] == request_for(original)["tools"]
    assert any(plugin.on_turn_start for plugin in selected)
    assert any(plugin.on_turn_end for plugin in selected)
    assert any(plugin.on_turn_cancel for plugin in selected)


def test_jd_field_guidance_reaches_consultant_only_with_jd_prompt() -> None:
    consultant = BundleConfig("caliburn.bundles.consultant")
    jd = BundleConfig("caliburn.bundles.job_description")

    consultant_instructions = request_for(load_plugins((consultant,)))["instructions"]
    combined_instructions = request_for(load_plugins((consultant, jd)))["instructions"]

    assert consultant_instructions is not None
    assert combined_instructions is not None
    heading = "### 一、欄位：定義、判斷問題與寫法"
    assert heading not in consultant_instructions
    assert combined_instructions.count(heading) == 1
    assert "你是 Caliburn 的職務顧問。" in combined_instructions


@pytest.mark.parametrize(
    ("selected", "required"),
    [
        ("job_description_tools", "job_description"),
        ("job_description_changes", "job_description"),
        ("job_description_context", "job_description"),
        ("job_description_prompt", "job_description_tools"),
    ],
)
def test_missing_required_plugin_is_rejected_before_execution(
    selected: str, required: str
) -> None:
    plugins = load_plugins(
        (BundleConfig("caliburn.bundles.job_description", plugins=(selected,)),)
    )
    # 本例只核啟動依賴；提供佔位服務以排除無關的缺服務拒絕，不執行業務。
    bindings = tuple(
        ServiceBinding(key, object()) for key in plugins[0].required_services
    )

    def unexpected(request: httpx2.Request) -> httpx2.Response:
        pytest.fail("無效 Plugin 組裝不應呼叫模型")

    async def run() -> None:
        async with offline_client(httpx2.MockTransport(unexpected)) as client:
            with pytest.raises(ValueError, match=required):
                async with open_agent(
                    agent_id="jd-composition",
                    resume_version="v1",
                    client=client,
                    model_settings=MODEL_REQUEST,
                    bundles=(AgentBundle(plugins),),
                    checkpointer=InMemorySaver(),
                    external_services=bindings,
                ):
                    pytest.fail("缺少輪次／工具依賴仍允許啟動")

    asyncio.run(run())
