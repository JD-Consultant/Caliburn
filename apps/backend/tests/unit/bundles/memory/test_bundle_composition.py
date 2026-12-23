"""Memory 的 Prompt 可單獨選用，不攜帶工具、資料注入或背景工作。"""

import pytest

from caliburn.bundles.memory import create_bundle
from caliburn.modules.agent.bootstrap import BundleConfig, load_plugins
from caliburn.modules.agent.infrastructure.openai.request_initialization import (
    OpenAIRequestInitializer,
)
from tests.unit.modules.agent.offline_openai import MODEL_REQUEST


@pytest.mark.parametrize("role", ["consultant", "situation", "understanding"])
def test_role_prompt_is_independent_of_business_capabilities(role: str) -> None:
    bundle = create_bundle({"role": role})
    (prompt,) = [plugin for plugin in bundle.plugins if plugin.prompt_sections]
    assert prompt.name == (
        "memory_prompt" if role == "consultant" else f"memory_{role}_prompt"
    )
    assert not prompt.tools
    assert not prompt.required_services
    assert not prompt.provided_services
    assert prompt.open_services is None
    assert prompt.state_schema is None
    assert not prompt.on_turn_start
    assert not prompt.before_model_step
    assert not prompt.on_turn_end
    assert prompt.on_turn_cancel is None


@pytest.mark.parametrize("can_register", [False, True], ids=["read-only", "with-tool"])
def test_consultant_registration_guidance_matches_selected_tools(
    can_register: bool,
) -> None:
    selection: tuple[str, ...] = ("memory_context", "memory_prompt", "memory_read")
    if can_register:
        selection += ("memory_consolidation",)
    plugins = load_plugins(
        (BundleConfig("caliburn.bundles.memory", plugins=selection),)
    )
    request = OpenAIRequestInitializer(
        MODEL_REQUEST,
        tuple(tool for plugin in plugins for tool in plugin.tools),
        tuple(section for plugin in plugins for section in plugin.prompt_sections),
    ).initialize({"turn_input": "接續訪談"})["model_request"]

    instructions = request["instructions"]
    assert instructions is not None
    assert "本輪提供工作記憶整理工具" in instructions
    assert "request_memory_consolidation" not in instructions
    assert "員工更正了已整理的內容" in instructions
    assert "同一項工作還在追問時先不登記" in instructions
    registration_tools = [
        tool
        for tool in request["tools"]
        if tool["type"] == "function" and tool["name"] == "request_memory_consolidation"
    ]
    assert len(registration_tools) == int(can_register)
    for tool in registration_tools:
        assert tool["description"] is not None
        assert "傳 {} 登記" in tool["description"]
        assert "只需呼叫一次" in tool["description"]
