from pathlib import Path
from typing import Any, Dict, List, Optional, Set
import asyncio
import difflib
import json
import re
import random
import time
import aiohttp
import base64
from urllib.parse import unquote
from PIL import ImageFont
if __package__:
    from .voice_cards import PAGE_SIZE as CARD_PAGE_SIZE, background, render_help, render_list, help_groups, mode_hint
else:
    from voice_cards import PAGE_SIZE as CARD_PAGE_SIZE, background, render_help, render_list, help_groups, mode_hint
from pydantic import Field
from pydantic.dataclasses import dataclass

from astrbot.api import logger
from astrbot.api.event import AstrMessageEvent, filter, MessageChain
from astrbot.api.message_components import Record, Reply, Plain, Image as AstrImage
from astrbot.api.star import Context, Star, StarTools, register
from astrbot.core.agent.run_context import ContextWrapper
from astrbot.core.agent.tool import FunctionTool, ToolExecResult
from astrbot.core.astr_agent_context import AstrAgentContext
if __package__:
    from .audio_compat import AudioSendCompat, prepare_voice_path
    from .web_api import dashboard_request_is_admin, register_web_features
    from .request_parser import claim_random_dispatch, match_trigger_keyword, parse_request, is_voice_command, compact_list_page, COMPACT_LIST_PATTERN
    from .voice_catalog import ALLOWED_EXTENSIONS, CatalogError, VoiceCatalog
else:
    from audio_compat import AudioSendCompat, prepare_voice_path
    from web_api import dashboard_request_is_admin, register_web_features
    from request_parser import claim_random_dispatch, match_trigger_keyword, parse_request, is_voice_command, compact_list_page, COMPACT_LIST_PATTERN
    from voice_catalog import ALLOWED_EXTENSIONS, CatalogError, VoiceCatalog

try:
    from astrbot.api.provider import ProviderRequest
except Exception:
    ProviderRequest = Any

ALLOWED_EXT = ALLOWED_EXTENSIONS
PAGE_SIZE = 15
IMAGE_PAGE_SIZE = CARD_PAGE_SIZE

def _tool_json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))

def _tool_ok(data: dict) -> str:
    return _tool_json({"ok": True, "data": data})

def _tool_err(code: str, message: str, meta: Optional[dict] = None) -> str:
    payload = {"ok": False, "error": {"code": code, "message": message}}
    if meta:
        payload["error"]["meta"] = meta
    return _tool_json(payload)

def _llm_voice_limit(plugin: Any) -> int:
    try:
        v = int(getattr(plugin, "llm_max_voices_per_request", 0) or 0)
    except Exception:
        v = 0
    return max(0, v)

def _llm_voice_used(event: Any) -> int:
    try:
        v = int(getattr(event, "__airi_llm_voice_sent_count__", 0) or 0)
    except Exception:
        v = 0
    return max(0, v)

def _llm_voice_remaining(plugin: Any, event: Any) -> tuple[int, int, int]:
    limit = _llm_voice_limit(plugin)
    used = _llm_voice_used(event)
    if limit <= 0:
        return limit, used, 2**31 - 1
    return limit, used, max(0, limit - used)

def _llm_voice_incr(event: Any, n: int = 1) -> None:
    try:
        used = _llm_voice_used(event)
        setattr(event, "__airi_llm_voice_sent_count__", used + max(0, int(n)))
    except Exception:
        pass

_LLM_TOOL_NAMES = {
    "airi_list_all_voices",
    "airi_search_voices",
    "airi_send_voice",
    "airi_send_random_voice",
    "airi_send_voices",
}

_VOICE_QUESTION_MARKERS = ("是什么意思", "什么意思", "含义")

def _llm_allowed_tools_for_text(text: str, voice_keys: Optional[List[str]] = None, select_mode: str = "list") -> Set[str]:
    t = (text or "").strip()
    if not t:
        return set()
    if any(m in t for m in _VOICE_QUESTION_MARKERS) and not re.search(r"(?:发送|发|来一条|来个)", t):
        return set()
    if t in {"再来", "再来一次", "再来一条", "再来条", "再来一个", "再来个", "再发一次"}:
        return {"airi_send_random_voice"}
    if t.startswith("随机"):
        rest = t[2:].strip()
        if not rest:
            return {"airi_send_random_voice"}
        if "语音" in rest or "发" in rest:
            return {"airi_send_random_voice"}
        if voice_keys:
            rest_norm = _normalize_for_match(rest)
            if rest_norm and any(rest_norm in _normalize_for_match(k) for k in voice_keys):
                return {"airi_send_random_voice"}
            if _fuzzy_suggest(rest, list(voice_keys), limit=3):
                return {"airi_send_random_voice"}
        return set()
    if "随机" in t and ("语音" in t or "发" in t):
        return {"airi_send_random_voice"}
    if re.match(r"^(?:发送|发)\s*.+$", t):
        return {"airi_send_voices", "airi_send_voice"}
    if any(k in t for k in ("语音列表", "全部语音", "有哪些语音", "有哪些语音包", "有哪些语音呢", "语音有哪些")):
        return {"airi_list_all_voices"}
    if any(k in t for k in ("搜索语音", "查语音", "查找语音", "语音搜索")):
        return {"airi_search_voices"}
    if "#voice" in t.lower() or "语音" in t:
        if select_mode == "list":
            return {"airi_list_all_voices", "airi_search_voices"}
        return _LLM_TOOL_NAMES.copy()
    return set()

def _extract_tool_name(item: Any) -> Optional[str]:
    if isinstance(item, dict):
        fn = item.get("function")
        if isinstance(fn, dict):
            n = fn.get("name")
            return str(n) if n else None
        n = item.get("name")
        return str(n) if n else None
    n = getattr(item, "name", None)
    return str(n) if n else None

def _filter_req_tools(req: Any, allow: Set[str]) -> None:
    for attr in ("tools", "tool_list", "openai_tools", "function_tools"):
        tools = getattr(req, attr, None)
        if not isinstance(tools, list):
            continue
        kept = []
        for it in tools:
            n = _extract_tool_name(it)
            if n is None:
                kept.append(it)
                continue
            if n in _LLM_TOOL_NAMES and n not in allow:
                continue
            kept.append(it)
        try:
            setattr(req, attr, kept)
        except Exception:
            pass

def _normalize_for_match(text: str) -> str:
    if text is None:
        return ""
    s = str(text).strip().lower()
    s = re.sub(r"[\s`~!@#$%^&*()\-=+[\]{}\\|;:'\",.<>/?，。！？：；“”‘’（）【】《》、·…]+", "", s)
    return s

def _fuzzy_suggest(keyword: str, choices: List[str], limit: int = 5, cutoff: float = 0.45) -> List[str]:
    kw = _normalize_for_match(keyword)
    scored = []
    for c in choices:
        cc = _normalize_for_match(c)
        if not cc:
            continue
        r = difflib.SequenceMatcher(None, kw, cc).ratio()
        scored.append((r, c))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [c for r, c in scored if r >= cutoff][:limit]

def _resolve_voice_name(raw_name: str, voice_map: Dict[str, str]) -> tuple[Optional[str], List[str]]:
    if raw_name in voice_map:
        return raw_name, []
    keys = list(voice_map.keys())
    target = _normalize_for_match(raw_name)
    if target:
        exact_norm = [k for k in keys if _normalize_for_match(k) == target]
        if len(exact_norm) == 1:
            return exact_norm[0], []
        if len(exact_norm) > 1:
            return None, exact_norm[:5]
    suggestions = _fuzzy_suggest(raw_name, keys)
    return None, suggestions

def _extract_send_context(wrapper: Any):
    agent_ctx = None
    event = None
    for candidate in (wrapper, getattr(wrapper, "context", None), getattr(getattr(wrapper, "context", None), "context", None)):
        if candidate is None:
            continue
        if event is None:
            ev = getattr(candidate, "event", None)
            if ev is not None and hasattr(ev, "unified_msg_origin"):
                event = ev
        if agent_ctx is None:
            ctx = getattr(candidate, "context", None)
            if ctx is not None and hasattr(ctx, "send_message"):
                agent_ctx = ctx
        if event is not None and agent_ctx is not None:
            break
    return agent_ctx, event

def _is_timeout_error(e: Exception) -> bool:
    if isinstance(e, TimeoutError):
        return True
    msg = str(e).lower()
    return "timed out" in msg or "timeout" in msg

async def _send_message_with_retry(agent_ctx: Any, origin: Any, chain: MessageChain, max_attempts: int = 3) -> None:
    last_exc: Optional[Exception] = None
    for attempt in range(1, max_attempts + 1):
        try:
            await agent_ctx.send_message(origin, chain)
            return
        except Exception as e:
            last_exc = e
            if _is_timeout_error(e) and attempt < max_attempts:
                await asyncio.sleep(0.6 * attempt)
                continue
            raise
    if last_exc is not None:
        raise last_exc


@dataclass
class AiriListAllVoicesTool(FunctionTool[AstrAgentContext]):
    """列出当前插件中所有可用的语音名称。"""
    name: str = "airi_list_all_voices"
    description: str = "列出语音名称。"
    parameters: dict = Field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "page": {
                    "type": "integer",
                    "description": "页码",
                    "default": 1,
                },
                "page_size": {
                    "type": "integer",
                    "description": "每页数量",
                    "default": 30,
                },
            },
            "required": [],
        }
    )
    plugin: Any = None

    async def call(self, context: ContextWrapper[AstrAgentContext], **kwargs) -> ToolExecResult:
        if not self.plugin or getattr(self.plugin, "trigger_mode", None) != "llm":
            return _tool_err("llm_mode_disabled", "当前未开启 LLM 触发模式，本工具暂不可用。")
        if not self.plugin.voice_map:
            return _tool_err("no_voices", "当前没有可用语音。")
        try:
            page = int(kwargs.get("page") or 1)
        except Exception:
            page = 1
        try:
            page_size = int(kwargs.get("page_size") or 30)
        except Exception:
            page_size = 30

        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 30
        if page_size > 100:
            page_size = 100

        names = sorted(self.plugin.primary_voice_map.keys())
        total = len(names)
        total_pages = max(1, (total + page_size - 1) // page_size)
        if page > total_pages:
            return _tool_err("page_out_of_range", "页码超出范围。", {"total_pages": total_pages})

        start = (page - 1) * page_size
        end = start + page_size
        page_names = names[start:end]
        payload: dict = {"total": total, "names": page_names}
        if total_pages > 1:
            payload.update({"page": page, "total_pages": total_pages})
        return _tool_ok(payload)


@dataclass
class AiriSearchVoicesTool(FunctionTool[AstrAgentContext]):
    """根据关键词筛选语音名称。"""
    name: str = "airi_search_voices"
    description: str = "搜索语音名称。"
    parameters: dict = Field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "关键词",
                },
                "page": {
                    "type": "integer",
                    "description": "页码",
                    "default": 1,
                },
                "page_size": {
                    "type": "integer",
                    "description": "每页数量",
                    "default": 30,
                },
            },
            "required": ["keyword"],
        }
    )
    plugin: Any = None

    async def call(self, context: ContextWrapper[AstrAgentContext], **kwargs) -> ToolExecResult:
        if not self.plugin or getattr(self.plugin, "trigger_mode", None) != "llm":
            return _tool_err("llm_mode_disabled", "当前未开启 LLM 触发模式，本工具暂不可用。")
        if not self.plugin.voice_map:
            return _tool_err("no_voices", "当前没有可用语音。")
        keyword = (kwargs.get("keyword") or "").strip()
        if not keyword:
            return _tool_err("invalid_keyword", "请提供要搜索的语音关键词。")
        try:
            page = int(kwargs.get("page") or 1)
        except Exception:
            page = 1
        try:
            page_size = int(kwargs.get("page_size") or 30)
        except Exception:
            page_size = 30
        if page < 1:
            page = 1
        if page_size < 1:
            page_size = 30
        if page_size > 100:
            page_size = 100

        keyword_lower = keyword.lower()
        matched = []
        for name in self.plugin.primary_voice_map.keys():
            nl = name.lower()
            if keyword_lower in nl:
                if nl == keyword_lower:
                    rank = 0
                elif nl.startswith(keyword_lower):
                    rank = 1
                else:
                    rank = 2
                matched.append((rank, name))
        if not matched:
            suggestions = _fuzzy_suggest(keyword, list(self.plugin.primary_voice_map.keys()))
            meta = {"keyword": keyword}
            if suggestions:
                meta["suggestions"] = suggestions
            return _tool_err("not_found", f"未找到包含「{keyword}」的语音名称。", meta)
        matched.sort(key=lambda x: (x[0], x[1]))
        matched_names = [name for _, name in matched]
        total = len(matched_names)
        total_pages = max(1, (total + page_size - 1) // page_size)
        if page > total_pages:
            return _tool_err("page_out_of_range", "页码超出范围。", {"total_pages": total_pages})
        start = (page - 1) * page_size
        end = start + page_size
        page_names = matched_names[start:end]
        payload: dict = {"keyword": keyword, "total": total, "names": page_names}
        if total_pages > 1:
            payload.update({"page": page, "total_pages": total_pages})
        return _tool_ok(payload)


@dataclass
class AiriSendVoiceTool(FunctionTool[AstrAgentContext]):
    """根据指定名称直接向当前会话发送语音。"""
    name: str = "airi_send_voice"
    description: str = "发送一条语音。"
    parameters: dict = Field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "语音名称",
                }
            },
            "required": ["name"],
        }
    )
    plugin: Any = None

    async def call(self, context: ContextWrapper[AstrAgentContext], **kwargs) -> ToolExecResult:
        if not self.plugin or getattr(self.plugin, "trigger_mode", None) != "llm":
            return _tool_err("llm_mode_disabled", "当前未开启 LLM 触发模式，本工具暂不可用。")
        if not self.plugin.voice_map:
            return _tool_err("no_voices", "当前没有可用语音。")
        name = (kwargs.get("name") or "").strip()
        if not name:
            return _tool_err("invalid_name", "请提供要发送的语音名称。")
        resolved_name, suggestions = _resolve_voice_name(name, self.plugin.voice_map)
        auto_corrected = False
        if not resolved_name:
            if len(suggestions) == 1:
                resolved_name = suggestions[0]
                auto_corrected = True
            else:
                meta = {"name": name}
                if suggestions:
                    meta["suggestions"] = suggestions
                return _tool_err("voice_not_found", f"语音「{name}」不存在，请先使用列出/搜索工具确认可用名称。", meta)
        agent_ctx, event = _extract_send_context(context)
        if agent_ctx is None or event is None:
            return _tool_err("missing_context", f"无法获取当前会话上下文，未能发送语音「{resolved_name}」。", {"name": resolved_name})
        limit, used, remaining = _llm_voice_remaining(self.plugin, event)
        if limit > 0 and remaining < 1:
            return _tool_err("quota_exceeded", "已达到本次请求语音发送上限。", {"limit": limit, "sent": used})
        path = self.plugin._choose_voice_path(resolved_name, event)
        if not path:
            return _tool_err('cooldown', '语音冷却中，请勿重复发送。')
        try:
            await _send_message_with_retry(
                agent_ctx,
                event.unified_msg_origin,
                MessageChain([await self.plugin._record_for_voice(path, event)]),
            )
            logger.debug(f"[AiriVoice] LLM 工具发送语音：'{resolved_name}' → {path}")
            setattr(event, "__airi_voice_sent_by_tool__", True)
            _llm_voice_incr(event, 1)
            payload: dict = {"sent": resolved_name}
            if resolved_name != name:
                payload["alias"] = name
            if auto_corrected:
                payload["auto_corrected"] = True
            return _tool_ok(payload)
        except FileNotFoundError as e:
            logger.error(f"[AiriVoice] 文件不存在（LLM 工具） '{resolved_name}': {e}")
            return _tool_err("file_not_found", f"语音文件不存在：{resolved_name}", {"name": resolved_name})
        except Exception as e:
            if _is_timeout_error(e):
                logger.error(f"[AiriVoice] LLM 工具发送超时 '{resolved_name}': {e}")
                return _tool_err("send_timeout", "语音发送超时，请稍后重试。", {"name": resolved_name})
            logger.error(f"[AiriVoice] LLM 工具发送失败 '{resolved_name}': {e}")
            return _tool_err("send_failed", f"语音发送失败：{type(e).__name__}", {"name": resolved_name})


@dataclass
class AiriSendRandomVoiceTool(FunctionTool[AstrAgentContext]):
    """随机发送一条语音（可选按关键词过滤）。"""
    name: str = "airi_send_random_voice"
    description: str = "随机发送一条语音。"
    parameters: dict = Field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "keyword": {
                    "type": "string",
                    "description": "可选关键词",
                }
            },
            "required": [],
        }
    )
    plugin: Any = None

    async def call(self, context: ContextWrapper[AstrAgentContext], **kwargs) -> ToolExecResult:
        if not self.plugin or getattr(self.plugin, "trigger_mode", None) != "llm":
            return _tool_err("llm_mode_disabled", "当前未开启 LLM 触发模式，本工具暂不可用。")
        if not self.plugin.voice_map:
            return _tool_err("no_voices", "当前没有可用语音。")

        keyword = (kwargs.get("keyword") or "").strip()
        candidates = self.plugin._random_voice_paths(keyword)
        if not candidates:
            return _tool_err("not_found", "没有匹配语音。")

        agent_ctx, event = _extract_send_context(context)
        if agent_ctx is None or event is None:
            return _tool_err("missing_context", "无法获取当前会话上下文，未能发送随机语音。", {"keyword": keyword})
        limit, used, remaining = _llm_voice_remaining(self.plugin, event)
        if limit > 0 and remaining < 1:
            return _tool_err("quota_exceeded", "已达到本次请求语音发送上限。", {"limit": limit, "sent": used})
        path = self.plugin._choose_available_path(candidates, event)
        if not path:
            return _tool_err('cooldown', '语音冷却中，请勿重复发送。')
        name = Path(path).stem
        try:
            await _send_message_with_retry(
                agent_ctx,
                event.unified_msg_origin,
                MessageChain([await self.plugin._record_for_voice(path, event)]),
            )
            logger.debug(f"[AiriVoice] LLM 工具随机发送语音：'{name}' → {path}")
            setattr(event, "__airi_voice_sent_by_tool__", True)
            _llm_voice_incr(event, 1)
            payload: dict = {"sent": name, "random": True}
            if keyword:
                payload["keyword"] = keyword
            return _tool_ok(payload)
        except FileNotFoundError as e:
            logger.error(f"[AiriVoice] 文件不存在（LLM 工具） '{name}': {e}")
            return _tool_err("file_not_found", f"语音文件不存在：{name}", {"name": name})
        except Exception as e:
            if _is_timeout_error(e):
                logger.error(f"[AiriVoice] LLM 工具发送超时 '{name}': {e}")
                return _tool_err("send_timeout", "语音发送超时，请稍后重试。", {"name": name})
            logger.error(f"[AiriVoice] LLM 工具发送失败 '{name}': {e}")
            return _tool_err("send_failed", f"语音发送失败：{type(e).__name__}", {"name": name})


@dataclass
class AiriSendVoicesTool(FunctionTool[AstrAgentContext]):
    """批量发送语音（按顺序）。"""
    name: str = "airi_send_voices"
    description: str = "批量发送语音。"
    parameters: dict = Field(
        default_factory=lambda: {
            "type": "object",
            "properties": {
                "names": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "语音名称列表",
                }
            },
            "required": ["names"],
        }
    )
    plugin: Any = None

    async def call(self, context: ContextWrapper[AstrAgentContext], **kwargs) -> ToolExecResult:
        if not self.plugin or getattr(self.plugin, "trigger_mode", None) != "llm":
            return _tool_err("llm_mode_disabled", "当前未开启 LLM 触发模式，本工具暂不可用。")
        if not self.plugin.voice_map:
            return _tool_err("no_voices", "当前没有可用语音。")
        names = kwargs.get("names")
        if not isinstance(names, list) or not names:
            return _tool_err("invalid_names", "请提供要发送的语音名称列表。")

        agent_ctx, event = _extract_send_context(context)
        if agent_ctx is None or event is None:
            return _tool_err("missing_context", "无法获取当前会话上下文，未能批量发送语音。")

        limit, used, remaining = _llm_voice_remaining(self.plugin, event)
        results: List[dict] = []
        for raw in names:
            raw_name = str(raw or "").strip()
            if not raw_name:
                results.append({"ok": False, "error": {"code": "invalid_name", "message": "语音名称为空。"}})
                continue
            if limit > 0 and remaining < 1:
                results.append({"ok": False, "error": {"code": "quota_exceeded", "message": "已达到本次请求语音发送上限。", "meta": {"limit": limit, "sent": used}}})
                continue

            resolved_name, suggestions = _resolve_voice_name(raw_name, self.plugin.voice_map)
            auto_corrected = False
            if not resolved_name:
                if len(suggestions) == 1:
                    resolved_name = suggestions[0]
                    auto_corrected = True
                else:
                    item = {"ok": False, "error": {"code": "voice_not_found", "message": f"语音「{raw_name}」不存在。", "meta": {"name": raw_name}}}
                    if suggestions:
                        item["error"]["meta"]["suggestions"] = suggestions
                    results.append(item)
                    continue

            path = self.plugin._choose_voice_path(resolved_name, event)
            if not path:
                results.append({"ok": False, "error": {"code": "cooldown", "message": f"语音「{resolved_name}」暂不可用或冷却中。", "meta": {"name": resolved_name}}})
                continue

            try:
                await _send_message_with_retry(
                    agent_ctx,
                    event.unified_msg_origin,
                    MessageChain([await self.plugin._record_for_voice(path, event)]),
                )
                setattr(event, "__airi_voice_sent_by_tool__", True)
                if limit > 0:
                    used += 1
                    remaining = max(0, limit - used)
                    _llm_voice_incr(event, 1)
                item: dict = {"ok": True, "data": {"sent": resolved_name}}
                if resolved_name != raw_name:
                    item["data"]["alias"] = raw_name
                if auto_corrected:
                    item["data"]["auto_corrected"] = True
                results.append(item)
                await asyncio.sleep(0.2)
            except FileNotFoundError:
                results.append({"ok": False, "error": {"code": "file_not_found", "message": f"语音文件不存在：{resolved_name}", "meta": {"name": resolved_name}}})
            except Exception as e:
                if _is_timeout_error(e):
                    results.append({"ok": False, "error": {"code": "send_timeout", "message": "语音发送超时，请稍后重试。", "meta": {"name": resolved_name}}})
                else:
                    results.append({"ok": False, "error": {"code": "send_failed", "message": f"语音发送失败：{type(e).__name__}", "meta": {"name": resolved_name}}})

        return _tool_ok({"results": results})


@register(
    "airi_voice",
    "lidure",
    "输入关键词发送对应语音",
    "2.15.1",
    "https://github.com/Lidure/astrbot_plugin_airi_voice",
)
class AiriVoice(Star):
    def __init__(self, context: Context, config: dict = None):
        super().__init__(context)
        self.plugin_dir = Path(__file__).parent
        self.voice_dir = self.plugin_dir / "voices"
        self.voice_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir = StarTools.get_data_dir("astrbot_plugin_airi_voice")
        self.user_added_dir = self.data_dir / "user_added"
        self.user_added_dir.mkdir(parents=True, exist_ok=True)
        self.extra_voice_dir = self.data_dir / "extra_voices"
        self.extra_voice_dir.mkdir(parents=True, exist_ok=True)
        self.audio_send_compat = AudioSendCompat(self.data_dir / "send_cache")

        logger.info(f"[AiriVoice] 数据目录：{self.data_dir}")

        self.config = config or {}
        self.trigger_mode = self.config.get("trigger_mode", "direct")
        if self.trigger_mode not in {"prefix", "direct", "llm"}:
            logger.warning(f"[AiriVoice] 无效 trigger_mode，强制使用 direct")
            self.trigger_mode = "direct"


        # “随机”关键词的前缀开关。默认关闭，避免改变其他语音关键词的触发行为。
        # 开启后仅使用 /随机... 触发随机相关语音，例如：/随机语音。
        # 兼容早期误写的 enble_prefix 配置名，正式配置名仍为 enable_prefix。
        prefix_value = self.config.get("enable_prefix")
        if prefix_value is None:
            prefix_value = self.config.get("enble_prefix", False)
        if isinstance(prefix_value, str):
            self.enable_prefix = prefix_value.strip().lower() in {
                "true", "1", "yes", "on", "是", "开启"
            }
        else:
            self.enable_prefix = bool(prefix_value)
        
        # 权限控制
        self.admin_mode = self.config.get("admin_mode", "whitelist")
        if self.admin_mode not in {"all", "admin", "whitelist"}:
            self.admin_mode = "whitelist"

        whitelist_raw = self.config.get("admin_whitelist", "")
        if isinstance(whitelist_raw, str):
            self.admin_whitelist: Set[str] = set(
                line.strip() for line in whitelist_raw.splitlines() if line.strip()
            )
        elif isinstance(whitelist_raw, list):
            self.admin_whitelist: Set[str] = set(str(x).strip() for x in whitelist_raw if str(x).strip())
        else:
            self.admin_whitelist: Set[str] = set()

        self.llm_select_mode = self.config.get("llm_select_mode", "list")
        if self.llm_select_mode not in {"list", "keyword"}:
            logger.warning(f"[AiriVoice] 无效 llm_select_mode，强制使用 list")
            self.llm_select_mode = "list"

        self.llm_tools_inject_mode = self.config.get("llm_tools_inject_mode", "always")
        if self.llm_tools_inject_mode not in {"always", "on_demand"}:
            self.llm_tools_inject_mode = "always"

        try:
            self.llm_max_voices_per_request = int(self.config.get("llm_max_voices_per_request", 2) or 0)
        except Exception:
            self.llm_max_voices_per_request = 2
        if self.llm_max_voices_per_request < 0:
            self.llm_max_voices_per_request = 0

        self.fuzzy_keyword_match = bool(self.config.get("fuzzy_keyword_match", False))
        self.convert_audio_to_wav = bool(self.config.get("convert_audio_to_wav", False))
        self.auto_reply_voice_enabled = self.config.get("auto_reply_voice_on_bot_message", False)
        self.list_as_image = self.config.get("list_as_image", True)

        self.primary_voice_map: Dict[str, str] = {}
        self.voice_map: Dict[str, str] = {}
        self.sorted_keys: List[str] = []

        self.catalog = VoiceCatalog(self.voice_dir, self.data_dir, self._configured_extra_voice_pool())
        self._sync_catalog_state()
        self.last_extra_voice_pool = self._configured_extra_voice_pool()
        self.web_features = register_web_features(self.context, self)

        if self.trigger_mode == "llm":
            llm_tools = []
            llm_tools.append(AiriListAllVoicesTool(plugin=self))
            llm_tools.append(AiriSearchVoicesTool(plugin=self))
            llm_tools.append(AiriSendVoiceTool(plugin=self))
            llm_tools.append(AiriSendRandomVoiceTool(plugin=self))
            llm_tools.append(AiriSendVoicesTool(plugin=self))
            try:
                self.context.add_llm_tools(*llm_tools)
                logger.info(f"[AiriVoice] 已为 LLM 注册 {len(llm_tools)} 个语音工具，模式：{self.llm_select_mode}")
            except Exception as e:
                logger.error(f"[AiriVoice] 注册 LLM 工具失败：{e}")

    @filter.on_llm_request()
    async def on_llm_request_filter_tools(self, event: AstrMessageEvent, req: ProviderRequest):
        if self.trigger_mode != "llm":
            return
        if getattr(self, "llm_tools_inject_mode", "always") != "on_demand":
            return
        text = (event.message_str or "").strip()
        voice_keys = list(self.voice_map.keys())
        allow = _llm_allowed_tools_for_text(text, voice_keys, getattr(self, "llm_select_mode", "list"))
        _filter_req_tools(req, allow)

        if self.auto_reply_voice_enabled:
            logger.info("[AiriVoice] 已启用 bot 回复自动追加语音功能")

        logger.info(f"[AiriVoice] 初始化完成，共 {len(self.primary_voice_map)} 个语音，权限模式：{self.admin_mode}，列表图片模式：{'开启' if self.list_as_image else '关闭'}")

    # ==================== 原有辅助方法（未修改） ====================

    def _get_user_id(self, event: AstrMessageEvent) -> Optional[str]:
        try:
            return event.get_sender_id()
        except (AttributeError, TypeError):
            pass
        try:
            return event.message_obj.sender.user_id
        except AttributeError:
            pass
        user_id = getattr(event, 'sender_id', None) or getattr(event, 'user_id', None)
        return str(user_id) if user_id else None

    def _get_reply_id(self, event: AstrMessageEvent) -> Optional[int]:
        for seg in event.get_messages():
            if isinstance(seg, Reply):
                try:
                    return int(seg.id)
                except (ValueError, TypeError):
                    pass
        return None

    async def _get_audio_url(self, event: AstrMessageEvent) -> Optional[str]:
        """
        【核心修改】直接提取语音消息的本地 path。
        不再使用 url 或 file 字段，直接使用 path 可以绕过下载环节。
        """
        chain = event.get_messages()
        
        # 1. 优先从引用消息中提取
        reply_seg = next((seg for seg in chain if isinstance(seg, Reply)), None)
        if reply_seg and hasattr(reply_seg, 'chain') and reply_seg.chain:
            for seg in reply_seg.chain:
                if isinstance(seg, Record):
                    # 直接返回本地 path
                    if getattr(seg, "path", None):
                        return seg.path

        # 2. 如果引用里没找到，尝试通过 bot.get_msg 接口获取 (备用方案)
        if hasattr(event, 'bot'):
            if msg_id := self._get_reply_id(event):
                try:
                    raw = await event.bot.get_msg(message_id=msg_id)
                    messages = raw.get("message", [])
                    for seg in messages:
                        if isinstance(seg, dict) and seg.get("type") == "record":
                            data = seg.get("data", {})
                            path = data.get("path")
                            if path:
                                return path
                except Exception as e:
                    logger.error(f"[AiriVoice] 通过 bot.get_msg 获取引用消息失败：{e}")

        return None

    async def _download_audio(self, local_path: str) -> Optional[bytes]:
        """
        【核心修改】因为传入的是本地 path，直接读取文件。
        """
        try:
            path_obj = Path(local_path)
            if path_obj.is_file():
                with open(path_obj, "rb") as f:
                    content = f.read()
                # 获取文件后缀用于判断类型
                ext = path_obj.suffix.lower()
                content_type = f"audio/{ext[1:]}" if ext else "audio/octet-stream"
                return content, content_type
            else:
                logger.error(f"[AiriVoice] 本地文件不存在: {local_path}")
                return None
        except Exception as e:
            logger.error(f"[AiriVoice] 读取本地音频文件失败：{e}")
            return None

    def _get_file_ext_from_url(self, url: str) -> str:
        url_lower = url.lower()
        if ".wav" in url_lower: return ".wav"
        elif ".ogg" in url_lower: return ".ogg"
        elif ".silk" in url_lower: return ".silk"
        elif ".amr" in url_lower: return ".amr"
        return ".mp3"

    def _update_sorted_keys(self):
        self.sorted_keys = sorted(self.primary_voice_map.keys())

    def _configured_extra_voice_pool(self) -> tuple[str, ...]:
        pool = self.config.get("extra_voice_pool", [])
        if not isinstance(pool, (list, tuple)):
            return ()
        return tuple(item for item in pool if isinstance(item, str))

    async def _record_for_voice(self, path: str, event=None):
        key = (event.unified_msg_origin, str(Path(path).resolve())) if event is not None else None
        history = getattr(self, "_audio_cooldown_history", {})
        stamp = history.get(key)
        try:
            prepared_path = await prepare_voice_path(
                path,
                self.convert_audio_to_wav,
                self.audio_send_compat,
            )
            if self.convert_audio_to_wav and prepared_path != str(path):
                logger.debug(f"[AiriVoice] 发送前已转换为 WAV：{path} -> {prepared_path}")
            return Record.fromFileSystem(prepared_path)
        except BaseException:
            if stamp is not None and history.get(key) == stamp:
                history.pop(key, None)
            raise

    def _sync_catalog_state(self):
        self.catalog.allow_shared_aliases = bool(self.config.get("allow_shared_aliases", False))
        self.primary_voice_map = self.catalog.refresh()
        self.voice_map = self.catalog.trigger_map()
        self._update_sorted_keys()

    def web_request_is_admin(self, username: Optional[str]) -> bool:
        """Apply the config-backed trusted AstrBot Dashboard identity boundary."""

        return dashboard_request_is_admin(self, username)

    def refresh_voice_catalog(self) -> None:
        """Synchronize catalog-backed chat state after a WebUI mutation."""

        self._load_web_voices(self.config)
        self.last_extra_voice_pool = self._configured_extra_voice_pool()

    # === 图像渲染辅助函数 ===
    def _airi_image_font_path(self):
        shared = self.data_dir.parent / "airi_shared" / "fonts" / "KNMaiyuan-Regular.ttf"
        return shared if shared.is_file() else self.data_dir / "fonts" / "KNMaiyuan-Regular.ttf"

    def _load_image_font(self, size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
        candidates = [
            "C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc",
            "msyhbd.ttc" if bold else "msyh.ttc",
            "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
            "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]
        for p in candidates:
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                continue
        return ImageFont.load_default()

    def _load_local_voices(self):
        self._sync_catalog_state()

    def _load_user_added_voices(self):
        self._sync_catalog_state()

    def _load_web_voices(self, config: dict = None):
        if config is not None:
            self.config = config
        self.catalog.set_extra_voice_pool(self._configured_extra_voice_pool())
        self._sync_catalog_state()

    def _check_admin(self, event: AstrMessageEvent) -> bool:
        if self.admin_mode == "all":
            return True
        if self.admin_mode == "admin":
            if getattr(event, 'is_admin', False) or getattr(event, 'is_master', False):
                return True
            try:
                role = event.get_platform_user_role()
                if role in ('admin', 'owner', 'master'):
                    return True
            except AttributeError:
                pass
            return False
        if self.admin_mode == "whitelist":
            user_id = self._get_user_id(event)
            if user_id and user_id in self.admin_whitelist:
                return True
            uname = getattr(event, 'sender_name', None) or getattr(event, 'nickname', None)
            if uname and uname in self.admin_whitelist:
                return True
            return False
        return False

    # ==================== 新增：图片生成方法（现代两栏样式） ====================
    def _card_background(self):
        return background(self.plugin_dir, self.data_dir, self.config)

    def _help_example(self):
        return next((name for name in self.primary_voice_map if len(name) <= 16), "语音名称")

    @filter.command("语音列表", alias={"voice.list", "音频列表"})
    async def list_voices(self, event: AstrMessageEvent):
        """查看语音列表，可指定页码或关键词。"""
        args = (event.message_str or "").strip().split(maxsplit=1)
        page_text = args[1].strip() if len(args) > 1 else "1"
        async for result in self._render_voice_list(event, page_text):
            yield result

    @filter.regex(COMPACT_LIST_PATTERN)
    async def list_voices_compact(self, event: AstrMessageEvent):
        """Accept compact numeric or all-page commands with normal wake rules."""
        if not getattr(event, "is_at_or_wake_command", False):
            return
        # A double slash is not a valid single-prefix command.
        raw = getattr(getattr(event, "message_obj", None), "raw_message", None)
        if isinstance(raw, str) and raw.strip().startswith("//"):
            return
        if event.message_str.strip().startswith("/") and event.get_extra("_consumed_wake_prefix") == "/":
            return
        page_text = compact_list_page(event.message_str)
        if page_text is None:
            return
        async for result in self._render_voice_list(event, page_text):
            yield result

    async def _render_voice_list(self, event: AstrMessageEvent, page_text: str):
        # One shared dispatch path for both forms; avoid duplicate replies if
        # an adapter or future filter matches the same event twice.
        if getattr(event, "_airi_voice_list_dispatched", False):
            return
        event._airi_voice_list_dispatched = True
        keys = list(self.sorted_keys)
        if not keys:
            yield event.plain_result("现在还没有语音哦～ 请管理员上传音频。")
            return
        filtered = False
        all_pages = page_text.casefold() == "all"
        if not all_pages:
            try:
                page = int(page_text)
            except ValueError:
                # Search names and stored aliases, not just active trigger
                # candidates: shared aliases may belong to multiple entries.
                needle = page_text.casefold()
                keys = sorted({
                    entry.name for entry in self.catalog.list_entries()
                    if entry.available and any(
                        needle in keyword.casefold()
                        for keyword in (entry.name, *entry.aliases)
                    )
                })
                if not keys:
                    yield event.plain_result("没有找到匹配的语音～ 试试其他关键词。")
                    return
                filtered = all_pages = True
            else:
                if page < 1:
                    yield event.plain_result("请输入正确页码，例如：/语音列表 2、/语音列表2 或 /语音列表all")
                    return
        size = IMAGE_PAGE_SIZE if self.list_as_image else PAGE_SIZE
        pages = max(1, (len(keys) + size - 1) // size)
        if all_pages:
            if pages == 1:
                yield self._voice_page_result(event, await self._voice_list_page(keys, 1, size, pages, filtered=filtered))
            else:
                await self._send_all_voice_pages(event, keys, size, pages, filtered=filtered)
            return
        if page > pages:
            yield event.plain_result(f"只有 {pages} 页哦～ 试试 /语音列表 {pages}")
            return
        yield self._voice_page_result(event, await self._voice_list_page(keys, page, size, pages))

    @staticmethod
    def _voice_page_result(event, content):
        if len(content) == 1 and isinstance(content[0], Plain):
            return event.plain_result(content[0].text)
        return event.chain_result(content)

    async def _voice_list_page(self, keys, page, size, pages, background_state=None, filtered=False):
        """Render exactly one page, with the original text fallback."""
        names = keys[(page - 1) * size:page * size]
        if self.list_as_image:
            try:
                dark, art = background_state if background_state is not None else await asyncio.to_thread(self._card_background)
                png = await asyncio.to_thread(render_list, self._load_image_font, names,
                                              page, len(keys), pages, self.trigger_mode, dark, art,
                                              self._airi_image_font_path(), filtered=filtered)
                return [AstrImage.fromBytes(png)]
            except Exception as exc:
                logger.warning(f"[AiriVoice] 列表图片生成失败，使用文字：{exc}")
        nav = []
        if not filtered and page > 1:
            nav.append(f"上一页：/语音列表 {page - 1}")
        if not filtered and page < pages:
            nav.append(f"下一页：/语音列表 {page + 1}")
        title = "语音筛选结果" if filtered else "语音列表"
        return [Plain(
            f"{title} · {page}/{pages} 页 · 共 {len(keys)} 个关键词\n"
            + mode_hint(self.trigger_mode) + "\n\n"
            + "\n".join(names) + "\n\n" + "\n".join(nav + ["帮助：/语音帮助"])
        )]

    async def _send_all_voice_pages(self, event, keys, size, pages, filtered=False):
        """Use native OneBot forwarding; otherwise send pages individually.

        Limit each forward to ten pages so large catalogs do not accumulate
        unbounded image payloads in memory. Never repeat successful batches.
        """
        mode = self.config.get("voice_list_all_send_mode", "forward")
        forward = mode != "separate" and event.get_platform_name() == "aiocqhttp"
        if forward:
            try:
                from astrbot.api.message_components import Node, Nodes
            except ImportError:
                forward = False
        background_state = None
        if self.list_as_image:
            try:
                background_state = await asyncio.to_thread(self._card_background)
            except Exception as exc:
                logger.warning(f"[AiriVoice] 全部列表背景加载失败：{exc}")
                background_state = (False, None)

        async def send_page(content):
            await event.send(self._voice_page_result(event, content))

        page = 1
        while page <= pages:
            if not forward:
                content = await self._voice_list_page(keys, page, size, pages, background_state, filtered=filtered)
                await send_page(content)
                page += 1
                continue
            batch = []
            end = min(page + 9, pages)
            for number in range(page, end + 1):
                content = await self._voice_list_page(keys, number, size, pages, background_state, filtered=filtered)
                batch.append(content)
            try:
                bot_id = str(event.get_self_id() or "0")
                nodes = [
                    Node(uin=bot_id, name="Airi 语音列表",
                         content=[Plain(f"{'语音筛选结果' if filtered else '语音列表'} · {number}/{pages} 页")] + content)
                    for number, content in zip(range(page, end + 1), batch)
                ]
                await send_page([Nodes(nodes)])
            except Exception as exc:
                logger.warning(f"[AiriVoice] 合并转发失败，回退逐页发送：{exc}")
                forward = False
                for content in batch:
                    await send_page(content)
            page = end + 1

    @filter.command("语音帮助", alias={"voice.help", "音频帮助"})
    async def help(self, event: AstrMessageEvent):
        """新手语音使用指南。"""
        admin = self._check_admin(event)
        example = self._help_example()
        try:
            dark, art = await asyncio.to_thread(self._card_background)
            png = await asyncio.to_thread(render_help, self._load_image_font,
                                          self.trigger_mode, admin, example, dark, art,
                                          self._airi_image_font_path())
            yield event.chain_result([AstrImage.fromBytes(png)])
            return
        except Exception as exc:
            logger.warning(f"[AiriVoice] 帮助图片生成失败，使用文字：{exc}")
        lines = ["语音使用指南", mode_hint(self.trigger_mode)]
        for heading, rows in help_groups(self.trigger_mode, admin, example):
            lines.append("\n" + heading)
            lines.extend(f"{cmd}：{desc}" for cmd, desc in rows)
        yield event.plain_result("\n".join(lines))

    @filter.command("语音", alias={"voice.send"})
    async def voice_send_command(self, event: AstrMessageEvent):
        """按名称发送语音；仅在非 LLM 模式启用。"""
        if self.trigger_mode == "llm":
            yield event.plain_result("当前为 AI 语音模式，请让 AI 帮你发送语音。")
            return
        parts = (event.message_str or "").strip().split(maxsplit=1)
        if len(parts) < 2:
            yield event.plain_result("请输入 /语音 名称，或发送 /语音列表 查看可用语音。")
            return
        name = match_trigger_keyword(parts[1].strip(), self.voice_map.keys(), False,
                                     bool(self.config.get("case_insensitive_keyword_match", False)))
        if name is None:
            yield event.plain_result("没有找到这条语音～ 发送 /语音列表 看看其他语音。")
            return
        try:
            path = self._choose_voice_path(name, event)
            if path:
                yield event.chain_result([await self._record_for_voice(path, event)])
        except Exception as exc:
            logger.warning(f"[AiriVoice] 点播失败：{exc}")
            yield event.plain_result("这条语音暂时无法发送，请稍后再试。")

    def _choose_voice_path(self, keyword: str, event):
        insensitive = bool(self.config.get('case_insensitive_keyword_match', False))
        paths = [path for name, candidates in self.catalog.trigger_candidates().items()
                 if (name.casefold() == keyword.casefold() if insensitive else name == keyword)
                 for path in candidates]
        return self._choose_available_path(paths, event)

    def _choose_available_path(self, paths, event):
        paths = list(dict.fromkeys(paths))
        seconds = max(0, int(self.config.get('audio_cooldown_seconds', 60)))
        if not self.config.get('audio_cooldown_enabled', True) or not seconds:
            return random.choice(paths) if paths else None
        now = time.monotonic()
        history = getattr(self, '_audio_cooldown_history', {})
        self._audio_cooldown_history = history
        for key, stamp in list(history.items()):
            if now - stamp >= seconds:
                del history[key]
        origin = event.unified_msg_origin
        available = [p for p in paths if (origin, str(Path(p).resolve())) not in history]
        if not available:
            return None
        path = random.choice(available)
        history[(origin, str(Path(path).resolve()))] = now
        return path

    def _random_voice_paths(self, keyword: str) -> list[str]:
        insensitive = bool(self.config.get("case_insensitive_keyword_match", False))
        needle = keyword.casefold() if insensitive else keyword
        return list(dict.fromkeys(
            path for name, paths in self.catalog.trigger_candidates().items()
            if needle in (name.casefold() if insensitive else name)
            for path in paths
        ))

    @filter.command("抽语音", alias={"voice.random"})
    async def voice_random_command(self, event: AstrMessageEvent):
        """随机抽取一条语音，可按名称筛选。"""
        if self.trigger_mode == "llm":
            yield event.plain_result("当前为 AI 语音模式，请让 AI 帮你随机发送语音。")
            return
        if not claim_random_dispatch(event):
            return
        parts = (event.message_str or "").strip().split(maxsplit=1)
        keyword = parts[1].strip() if len(parts) > 1 else ""
        candidates = self._random_voice_paths(keyword)
        if not candidates:
            yield event.plain_result("没有找到匹配的语音～ 发送 /语音列表 查看。")
            return
        try:
            path = self._choose_available_path(candidates, event)
            if path:
                yield event.chain_result([await self._record_for_voice(path, event)])
        except Exception as exc:
            logger.warning(f"[AiriVoice] 抽取语音失败：{exc}")
            yield event.plain_result("语音暂时无法发送，请稍后再试。")

    # ==================== 以下为消息处理与管理命令 ====================

    @filter.regex(r"^\s*.+\s*$")
    async def voice_handler(self, event: AstrMessageEvent):
        """处理普通文本触发、随机语音和前缀模式。"""
        # LLM 模式下由大模型工具调用处理，此处不做任何关键词匹配，避免与工具流冲突
        if self.trigger_mode == "llm":
            return
        text = (event.message_str or "").strip()
        if not text:
            return

        # AstrBot 的命令解析可能会把用户输入的首个 / 从 message_str 中移除。
        # 优先使用原始消息判断前缀，避免用户必须发送 //随机...。
        raw_text = getattr(getattr(event, "message_obj", None), "raw_message", None)
        raw_text = raw_text.strip() if isinstance(raw_text, str) else None
        if is_voice_command(text, raw_text, getattr(event, "is_at_or_wake_command", False)):
            return
        current_extra_voice_pool = self._configured_extra_voice_pool()
        if current_extra_voice_pool != self.last_extra_voice_pool:
            logger.info("[AiriVoice] 检测到网页配置变化，自动刷新语音列表")
            self._load_web_voices(self.config)
            self.last_extra_voice_pool = current_extra_voice_pool

        request = parse_request(
            text,
            self.enable_prefix,
            self.trigger_mode,
            raw_text,
            known_keywords=self.voice_map.keys(),
        )
        if request.kind in {"ignore", "admin_command"}:
            return

        if request.kind in {"random_all", "random_filter"} and self.voice_map:
            if not claim_random_dispatch(event):
                logger.debug("[AiriVoice] 当前随机语音事件已由其他处理器发送，跳过重复发送")
                return
            if request.kind == "random_all":
                name = 'random'
                matched_path = self._choose_available_path(self.primary_voice_map.values(), event)
                if matched_path:
                    try:
                        yield event.chain_result([await self._record_for_voice(matched_path, event)])
                        logger.debug(f"[AiriVoice] 随机发送语音（全局）：'{name}'")
                    except Exception as e:
                        logger.error(f"[AiriVoice] 随机发送失败 '{name}': {e}")
                        yield event.plain_result("语音发送失败")
                return

            kw = request.keyword or ""
            candidates = self._random_voice_paths(kw)
            if not candidates:
                return
            matched_path = self._choose_available_path(candidates, event)
            name = kw
            if matched_path:
                try:
                    yield event.chain_result([await self._record_for_voice(matched_path, event)])
                except Exception as e:
                    logger.error(f"[AiriVoice] 随机发送失败 '{name}': {e}")
                    yield event.plain_result("语音发送失败")
            return

        keyword = match_trigger_keyword(request.keyword or "", self.voice_map.keys(), self.fuzzy_keyword_match, bool(self.config.get("case_insensitive_keyword_match", False)))
        if not keyword:
            return

        matched_path = self._choose_voice_path(keyword, event)
        if matched_path:
            try:
                yield event.chain_result([await self._record_for_voice(matched_path, event)])
                logger.debug(f"[AiriVoice] 发送语音：'{keyword}'")
            except FileNotFoundError as e:
                logger.error(f"[AiriVoice] 文件不存在 '{keyword}': {e}")
                yield event.plain_result("语音文件不存在")
            except Exception as e:
                logger.error(f"[AiriVoice] 发送失败 '{keyword}': {e}")
                yield event.plain_result("语音发送失败")

    @filter.command("随机")
    async def random_command(self, event: AstrMessageEvent, keyword: str = ""):
        """处理 /随机 命令；仅当前缀开关开启时启用。"""
        if not self.enable_prefix:
            return

        raw_text = getattr(getattr(event, "message_obj", None), "raw_message", None)
        raw_text = raw_text.strip() if isinstance(raw_text, str) else None
        if raw_text is not None:
            # 只接受单个 /，避免 //随机关键词绕过前缀限制。
            if not re.match(r"^/(?!/)随机(?!\s)", raw_text):
                return
            text = raw_text[1:].strip()
        else:
            text = (event.message_str or "").strip()
            if text.startswith("/"):
                text = text[1:].strip()
            if not text.startswith("随机"):
                return
        if text == "随机" and keyword:
            text = f"随机 {keyword.strip()}"
        if not text.startswith("随机"):
            text = f"随机 {keyword}".strip()

        if not claim_random_dispatch(event):
            logger.debug("[AiriVoice] 当前随机语音事件已由其他处理器发送，跳过重复发送")
            return

        if not self.voice_map:
            return
        if text in {"随机", "随机语音", "随机发条语音"}:
            matched_path = self._choose_available_path(self.primary_voice_map.values(), event)
            if matched_path:
                yield event.chain_result([await self._record_for_voice(matched_path, event)])
            return

        match = re.match(r"^随机\s*(.+)$", text)
        if not match:
            return
        candidates = self._random_voice_paths(match.group(1).strip())
        if not candidates:
            return
        matched_path = self._choose_available_path(candidates, event)
        if matched_path:
            yield event.chain_result([await self._record_for_voice(matched_path, event)])

    @filter.event_message_type(filter.EventMessageType.ALL)
    async def random_prefix_listener(self, event: AstrMessageEvent):
        """接收无空格的 /随机关键词形式。"""
        if not self.enable_prefix:
            return

        raw_text = getattr(getattr(event, "message_obj", None), "raw_message", None)
        raw_text = raw_text.strip() if isinstance(raw_text, str) else None
        if raw_text is not None:
            if not re.match(r"^/(?!/)随机(?!\s)", raw_text):
                return
        else:
            # 部分适配器不提供 raw_message；此时单个 / 已由 AstrBot 消息解析移除。
            text = (event.message_str or "").strip()
            if text.startswith("/") or not getattr(event, "is_at_or_wake_command", False):
                return
            if not text.startswith("随机"):
                return

        async for result in self.random_command(event):
            yield result

    @filter.command("添加语音", alias={"voice.add"})
    async def voice_add(self, event: AstrMessageEvent, name: str = ""):
        """引用一条语音消息并将其保存为新语音。"""
        
        if not self._check_admin(event):
            yield event.plain_result("❌ 权限不足：此命令仅限管理员使用")
            return
            
        if not self._get_reply_id(event):
            yield event.plain_result("❌ 请引用一条语音消息后再使用此命令")
            return
            
        parts = (event.message_str or "").strip().split(maxsplit=1)
        name = parts[1].strip() if len(parts) > 1 else name
        if not name or name.strip() == "":
            yield event.plain_result("❌ 请提供语音名称，例如：/添加语音 打卡啦摩托")
            return
            
        name = name.strip()

        # 1. 获取本地 Path (由修改后的 _get_audio_url 提供)
        local_path = await self._get_audio_url(event)
        if not local_path:
            yield event.plain_result("❌ 未能从引用的消息中提取到音频路径，请确保引用的是语音消息")
            return

        logger.info(f"[AiriVoice] 获取到本地音频路径: {local_path}")

        # 2. 读取本地文件 (由修改后的 _download_audio 处理)
        res = await self._download_audio(local_path)
        if not res:
            yield event.plain_result("❌ 音频读取失败 (文件不存在或被移动)")
            return
            
        audio_data, content_type = res

        # 3. 确定扩展名 (优先使用原文件后缀，如果没读取到则根据 content_type 判断)
        ext = Path(local_path).suffix
        if not ext:
            # 备用判断逻辑
            if content_type:
                if "silk" in content_type: ext = ".silk"
                elif "wav" in content_type: ext = ".wav"
                elif "ogg" in content_type: ext = ".ogg"
                elif "amr" in content_type: ext = ".amr"
                elif "mp3" in content_type: ext = ".mp3"
            else:
                ext = ".amr" # 最后的兜底

        try:
            entry = self.catalog.save_user_upload(f"upload{ext}", name, audio_data)
            self._sync_catalog_state()
            yield event.plain_result(f"✅ 语音「{name}」添加成功！\n📁 文件：{entry.path.name}\n💾 大小：{len(audio_data) / 1024:.2f} KB")
        except CatalogError as e:
            logger.warning(f"[AiriVoice] 保存语音校验失败：{e.code}")
            yield event.plain_result(f"❌ 保存语音失败：{e.message}")
        except Exception as e:
            logger.error(f"[AiriVoice] 保存语音失败：{e}")
            yield event.plain_result(f"❌ 保存语音失败：{str(e)}")

    @filter.command("删除语音", alias={"voice.delete"})
    async def voice_delete(self, event: AstrMessageEvent, name: str = ""):
        """删除通过 /voice.add 保存到用户目录中的语音。"""
        if not self._check_admin(event):
            yield event.plain_result("❌ 权限不足：此命令仅限管理员使用")
            return
        parts = (event.message_str or "").strip().split(maxsplit=1)
        name = parts[1].strip() if len(parts) > 1 else name
        if not name:
            yield event.plain_result("请输入 /删除语音 名称")
            return
        file_path = self.primary_voice_map.get(name)
        if not file_path:
            yield event.plain_result(f"❌ 语音「{name}」不存在")
            return
        entry = next(
            (
                item
                for item in self.catalog.list_entries(source="user_added")
                if item.name == name and str(item.path) == file_path
            ),
            None,
        )
        if entry is None:
            yield event.plain_result(f"⚠️ 只能删除通过 /添加语音 添加的语音，其他音频请在 Airi音频 Page 管理")
            return
        try:
            self.catalog.delete(entry.id)
            self._sync_catalog_state()
            yield event.plain_result(f"✅ 语音「{name}」已删除")
        except CatalogError as e:
            logger.warning(f"[AiriVoice] 删除语音校验失败：{e.code}")
            yield event.plain_result(f"❌ 删除失败：{e.message}")
        except Exception as e:
            logger.error(f"[AiriVoice] 删除语音失败：{e}")
            yield event.plain_result(f"❌ 删除失败：{str(e)}")

    @filter.command("重载语音", alias={"voice.reload"})
    async def voice_reload(self, event: AstrMessageEvent):
        """重新扫描受支持目录中的语音文件。"""
        if not self._check_admin(event):
            yield event.plain_result("❌ 权限不足：此命令仅限管理员使用")
            return
        self._load_web_voices(self.config)
        self.last_extra_voice_pool = self._configured_extra_voice_pool()
        yield event.plain_result(f"✅ 已重新加载，共 {len(self.primary_voice_map)} 个语音")

    @filter.command("语音权限", alias={"voice.check"})
    async def check_permission(self, event: AstrMessageEvent):
        """查看当前用户是否拥有执行管理命令的权限。"""
        is_admin = self._check_admin(event)
        user_id = self._get_user_id(event) or "未知"
        msg = f"🔐 权限检查\n\n"
        msg += f"用户 ID: {user_id}\n"
        msg += f"权限模式：{self.admin_mode}\n"
        msg += f"是否有权限：{'✅ 是' if is_admin else '❌ 否'}\n"
        if self.admin_mode == "whitelist" and not is_admin:
            msg += f"\n💡 提示：在 AstrBot 网页后台 → 插件配置 → admin_whitelist 中添加您的用户 ID"
        yield event.plain_result(msg)

    # ────────────────────────────────────────────────
    # 新功能：bot 回复自动追加语音（核心部分）
    # ────────────────────────────────────────────────

    @filter.on_decorating_result()
    async def on_bot_reply_auto_voice(self, event: AstrMessageEvent):
        """在 bot 回复文本中命中语音关键词时自动追加语音。"""
        if not self.auto_reply_voice_enabled or getattr(event, "_airi_voice_list_dispatched", False):
            return
        if self.trigger_mode == "llm" and not self.config.get("auto_reply_voice_in_llm", False):
            return
        # 动态判定：本轮对话工具已成功发过语音时才跳过，否则照常允许文本命中追加
        if getattr(event, "__airi_voice_sent_by_tool__", False):
            logger.debug("[AiriVoice-auto] 本轮对话工具已发过语音，跳过自动追加")
            delattr(event, "__airi_voice_sent_by_tool__")  # 用完即放，避免状态残留
            return

        result = event.get_result()
        if not result or not hasattr(result, "chain") or not result.chain:
            return

        text_parts = []
        has_record_already = False
        for seg in result.chain:
            if isinstance(seg, Record):
                has_record_already = True
            elif hasattr(seg, "text"):
                text_parts.append(str(getattr(seg, "text", "") or ""))
            elif isinstance(seg, str):
                text_parts.append(seg)

        text = "".join(text_parts).strip()
        if not text or has_record_already:
            return  # 已包含语音或无文本 → 不处理

        # 新增：过滤插件自己的命令回复，避免自我触发
        if "可用语音" in text or "第" in text and "页" in text or "/voice.list" in text:
            logger.debug("[AiriVoice-auto] 检测到 /voice.list 回复，跳过自动追加语音")
            return

        logger.debug(f"[AiriVoice-auto] bot 回复文本待检查: {text!r}")

        for keyword in sorted(self.voice_map.keys()):
            if keyword in text:
                path = self._choose_voice_path(keyword, event)
                if path:
                    try:
                        result.chain.append(await self._record_for_voice(path, event))
                        logger.info(
                            f"[AiriVoice-auto] 已追加语音 → 关键词: '{keyword}'  文件: {path}"
                        )
                        break  # 只追加一个，避免刷屏
                    except Exception as e:
                        logger.error(f"[AiriVoice-auto] 追加语音失败 '{keyword}': {e}")
