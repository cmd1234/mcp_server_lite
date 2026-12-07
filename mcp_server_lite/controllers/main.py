# -*- coding: utf-8 -*-
"""MCP Streamable HTTP 端点（无状态模式）。

实现 MCP 规范（2025-03-26 修订版）的必要子集：
- POST /mcp：JSON-RPC 消息入口（initialize / notifications/initialized /
  tools/list / tools/call / ping）
- GET/DELETE /mcp：无状态服务端不支持 SSE 流，返回 405（符合规范要求）

认证：Authorization: Bearer <API Key>（在设置里生成，绑定一个 Odoo 用户）。
"""
import json
import logging

from odoo import http
from odoo.http import request

from ..models.mcp_tools import dispatch, tools_json, McpToolError

_logger = logging.getLogger(__name__)

PROTOCOL_VERSION = "2025-03-26"
SERVER_INFO = {"name": "odoo-mcp-server-lite", "version": "18.0.1.0.0"}


class JsonRpcError(Exception):
    def __init__(self, code, message, req_id=None):
        self.code = code
        self.message = message
        self.req_id = req_id
        super().__init__(message)


# JSON-RPC 标准错误码
PARSE_ERROR, INVALID_REQUEST, METHOD_NOT_FOUND = -32700, -32600, -32601
INVALID_PARAMS, INTERNAL_ERROR = -32602, -32603


def _json_response(payload, status=200):
    return request.make_response(
        json.dumps(payload, ensure_ascii=False),
        headers=[
            ("Content-Type", "application/json"),
            ("Cache-Control", "no-store"),
        ],
        status=status,
    )


def _rpc_result(req_id, result):
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _rpc_error(req_id, code, message):
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


class McpController(http.Controller):

    @http.route("/mcp", type="http", auth="public", methods=["POST"], csrf=False)
    def mcp_post(self, **kwargs):
        raw = request.httprequest.get_data()
        try:
            message = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return _json_response(_rpc_error(None, PARSE_ERROR, "Invalid JSON"), 400)

        # 规范允许批量，Lite 版仅处理单条
        if isinstance(message, list):
            return _json_response(
                _rpc_error(None, INVALID_REQUEST, "Batch requests are not supported in Lite"), 400
            )
        if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
            return _json_response(_rpc_error(None, INVALID_REQUEST, "Not a JSON-RPC 2.0 message"), 400)

        method = message.get("method")
        req_id = message.get("id")
        is_notification = "id" not in message

        try:
            result = self._dispatch_method(method, message.get("params") or {})
        except JsonRpcError as exc:
            exc.req_id = req_id
            payload = _rpc_error(req_id, exc.code, exc.message)
            return _json_response(payload, 200 if not is_notification else 202)
        except McpToolError as exc:
            payload = _rpc_result(req_id, {
                "content": [{"type": "text", "text": str(exc)}],
                "isError": True,
            })
            return _json_response(payload)
        except Exception as exc:  # noqa: BLE001 任何意外都转成 JSON-RPC 错误而非 500
            _logger.exception("MCP internal error on %s", method)
            payload = _rpc_error(req_id, INTERNAL_ERROR, f"Internal error: {exc}")
            return _json_response(payload, 500 if not is_notification else 202)

        if is_notification:
            return _json_response({}, 202)
        return _json_response(_rpc_result(req_id, result))

    @http.route("/mcp", type="http", auth="public", methods=["GET", "DELETE"], csrf=False)
    def mcp_unsupported(self, **kwargs):
        return _json_response(
            _rpc_error(None, INVALID_REQUEST,
                       "Stateless server: use POST with JSON-RPC messages"),
            405,
        )

    # ------------------------------------------------------------------
    def _dispatch_method(self, method, params):
        # initialize 无需认证
        if method == "initialize":
            return {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            }
        if method == "ping":
            return {}
        if method == "notifications/initialized":
            return {}  # 通知，调用方不期待结果

        # 其余方法需要 API Key
        api_request = request.httprequest
        auth = api_request.headers.get("Authorization", "")
        raw_key = ""
        if auth.lower().startswith("bearer "):
            raw_key = auth[7:].strip()
        if not raw_key:
            raw_key = api_request.headers.get("X-Api-Key", "")
        uid, key_record = request.env["mcp.api.key"].check_key(raw_key)
        if not uid:
            raise JsonRpcError(INVALID_REQUEST, "Invalid or missing API key")

        env = request.env(user=uid)

        if method == "tools/list":
            return {"tools": json.loads(tools_json())}
        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments") or {}
            data = dispatch(env, tool_name, arguments, read_only=key_record.read_only)
            return {
                "content": [
                    {"type": "text", "text": json.dumps(data, ensure_ascii=False, default=str)}
                ],
                "isError": False,
            }
        raise JsonRpcError(METHOD_NOT_FOUND, f"Method not found: {method}")
