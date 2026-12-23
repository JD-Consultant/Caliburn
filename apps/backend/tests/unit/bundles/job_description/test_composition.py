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
            BundleConfig("caliburn.bundles.interview", plugins=("interview_method",)),
            BundleConfig("caliburn.bundles.job_description"),
        )
    )
    instructions = str(request_for(plugins)["instructions"])
    assert "員工要停就停，不再提問" in instructions
    assert "有根據就寫，不等員工要求，也不等訪談結束" in instructions
    assert "看不出目的時，先放在「未分類」" in instructions
    assert "說不準由誰做的步驟，不寫成這個職位做" in instructions


def test_interview_and_jd_distinguish_task_scope_from_authority() -> None:
    plugins = load_plugins(
        (
            BundleConfig("caliburn.bundles.interview", plugins=("interview_method",)),
            BundleConfig(
                "caliburn.bundles.job_description", plugins=("job_description_prompt",)
            ),
        )
    )
    instructions = str(request_for(plugins)["instructions"])
    assert "遇到規定沒寫的情況，你自己決定，還是要問別人？" in instructions
    assert "一年一次的也可能是" in instructions
    assert "有開始、有結束的一件工作，做完有自己的結果" in instructions
    assert "這個職位長期負責的一塊範圍" in instructions
    assert "把雙方的分工寫進行為指標" in instructions


def test_interview_covers_every_work_item_and_keeps_answered_unknowns() -> None:
    """盤點、逐項問過一輪與已問過的未知須同時出現在正式請求。"""
    plugins = load_plugins(
        (
            BundleConfig("caliburn.bundles.interview", plugins=("interview_method",)),
            BundleConfig("caliburn.bundles.plan", plugins=("plan_prompt",)),
        )
    )
    instructions = str(request_for(plugins)["instructions"])
    assert "每種線索都用過，員工仍說沒有或想不到" in instructions
    assert "就換到還沒談的工作" in instructions
    assert "先問平常怎麼做，再問最近一次" in instructions
    assert "員工提過的每一件工作都有一行，只聽到名稱也算" in instructions
    assert "這一段保留到 JD 完成" in instructions
    assert "寫出還沒用過的線索" in instructions


def test_jd_request_keeps_level_and_reference_decisions_explicit() -> None:
    instructions = str(request_for(create_bundle({}).plugins)["instructions"])
    assert "為了同一個結果的動作，合成一項任務；這些動作寫進行為指標" in instructions
    assert "基準級別取最主要任務的級別" in instructions
    assert "還沒定級的任務可能改變結果，或兩個級別一樣多時，留空" in instructions
    assert "只改文字不會解除標示；核對過才確認" in instructions


def test_replacing_prompt_preserves_tool_declarations_and_lifecycle() -> None:
    original = create_bundle({}).plugins
    replacement = AgentPlugin(name="alternate_jd_prompt", prompt_sections=("替代提示",))
    selected = load_plugins(
        (
            BundleConfig(
                "caliburn.bundles.job_description",
                plugins=tuple(
                    plugin.name
                    for plugin in original
                    if plugin.name != "job_description_prompt"
                ),
            ),
        )
    )
    baseline = request_for(original)
    changed = request_for((*selected, replacement))

    assert changed["tools"] == baseline["tools"]
    assert len(list(changed["tools"])) == 8
    assert str(changed["instructions"]).endswith("\n\n替代提示")
    assert JD_INSTRUCTIONS not in str(changed["instructions"])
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
    heading = "## 欄位的意思"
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
