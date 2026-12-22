"""Local Home Assistant Assist agent for trusted household setup."""
from homeassistant.components import conversation
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import Unauthorized
from homeassistant.helpers import intent, llm
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import DOMAIN, DiscoveryAPI
from .intents import classify


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry[DiscoveryAPI], async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([HomeAgent(entry)])


class HomeAgent(conversation.ConversationEntity, conversation.AbstractConversationAgent):
    _attr_name = "Agentic Home"

    def __init__(self, entry: ConfigEntry[DiscoveryAPI]) -> None:
        self.entry = entry
        self._attr_unique_id = entry.entry_id

    @property
    def supported_languages(self) -> list[str]:
        return ["en", "zh", "zh-Hant", "zh-TW"]

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        conversation.async_set_agent(self.hass, self.entry, self)

    async def async_will_remove_from_hass(self) -> None:
        conversation.async_unset_agent(self.hass, self.entry)
        await super().async_will_remove_from_hass()

    async def _async_handle_message(
        self, user_input: conversation.ConversationInput, chat_log: conversation.ChatLog
    ) -> conversation.ConversationResult:
        zh = user_input.language.startswith("zh")
        try:
            reply = await self.answer(user_input, chat_log.conversation_id, zh)
        except Unauthorized:
            reply = "請使用管理員帳號。" if zh else "Please sign in as an administrator."
        chat_log.async_add_assistant_content_without_tools(
            conversation.AssistantContent(agent_id=self.entity_id, content=reply)
        )
        response = intent.IntentResponse(language=user_input.language)
        response.async_set_speech(reply)
        return conversation.ConversationResult(response, chat_log.conversation_id)

    async def answer(self, request: conversation.ConversationInput, thread: str, zh: bool) -> str:
        context = request.as_llm_context(DOMAIN)
        tools = await llm.async_get_api(self.hass, DOMAIN, context)
        action = classify(request.text)
        if action == "scan":
            report = (await tools.async_call_tool(llm.ToolInput("scan_home", {}))).data
            if zh:
                return (f"已登錄 {report['registered']} 台，待設定 {report['discovered']} 筆，"
                        f"可加入 {report['ready']} 筆，手動處理 {report['manual']} 筆。")
            return (f"{report['registered']} registered devices, {report['discovered']} pending flows, "
                    f"{report['ready']} ready, {report['manual']} manual.")
        return "試試「掃描家裡的設備」。" if zh else "Try “scan home”."
