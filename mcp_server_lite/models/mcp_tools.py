# -*- coding: utf-8 -*-
"""MCP 工具注册与分发：把 Odoo 数据能力包装成 MCP tools。

安全模型：所有操作以 API Key 绑定用户的身份执行，权限组、记录规则
完整生效；read_only 密钥禁止写操作。
"""
import json
import logging

from odoo.exceptions import AccessError, MissingError, UserError, ValidationError

_logger = logging.getLogger(__name__)

MAX_LIMIT = 100

# ------------------------------------------------------------------
# 工具定义（JSON Schema）
# ------------------------------------------------------------------

TOOL_DEFINITIONS = [
    {
        "name": "list_models",
        "description": (
            "List available Odoo models (data tables) with their technical "
            "name and display name. Use this first to discover what data "
            "exists (e.g. res.partner = customers, product.template = "
            "products, sale.order = sales orders)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "search": {
                    "type": "string",
                    "description": "Optional filter on model name",
                },
            },
        },
    },
    {
        "name": "search_records",
        "description": (
            "Search records in an Odoo model. Returns records with the "
            "requested fields as JSON. Example domain: "
            '[["customer_rank", ">", 0]] for customers in res.partner.'
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string", "description": "Technical model name, e.g. res.partner"},
                "domain": {
                    "type": "array",
                    "description": "Odoo search domain, e.g. [[\"name\",\"like\",\"smith\"]]. Empty = all records",
                    "default": [],
                },
                "fields": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Field names to return. Empty = a few common fields",
                    "default": [],
                },
                "limit": {"type": "integer", "description": "Max records (1-100)", "default": 10},
            },
            "required": ["model"],
        },
    },
    {
        "name": "get_record",
        "description": "Get one record by id with the requested fields.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "id": {"type": "integer"},
                "fields": {"type": "array", "items": {"type": "string"}, "default": []},
            },
            "required": ["model", "id"],
        },
    },
    {
        "name": "count_records",
        "description": "Count records matching a domain (no data returned).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "domain": {"type": "array", "default": []},
            },
            "required": ["model"],
        },
    },
    {
        "name": "create_record",
        "description": "Create a new record. Example: model=res.partner, values={\"name\": \"ACME\"}. Requires a write-enabled API key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "values": {"type": "object", "description": "Field values object"},
            },
            "required": ["model", "values"],
        },
    },
    {
        "name": "update_record",
        "description": "Update one record by id. Requires a write-enabled API key.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "id": {"type": "integer"},
                "values": {"type": "object"},
            },
            "required": ["model", "id", "values"],
        },
    },
    {
        "name": "unlink_record",
        "description": "Delete one record by id. Requires a write-enabled API key. Use with care.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "id": {"type": "integer"},
            },
            "required": ["model", "id"],
        },
    },
]

WRITE_TOOLS = {"create_record", "update_record", "unlink_record"}

DEFAULT_FIELDS_PER_MODEL = {
    "res.partner": ["name", "email", "phone", "is_company", "city"],
    "res.users": ["name", "login", "active"],
    "product.template": ["name", "list_price", "qty_available"],
    "product.product": ["name", "default_code", "list_price", "qty_available"],
    "sale.order": ["name", "partner_id", "amount_total", "state", "date_order"],
    "purchase.order": ["name", "partner_id", "amount_total", "state"],
    "account.move": ["name", "partner_id", "amount_total", "state", "move_type"],
    "stock.picking": ["name", "partner_id", "state", "scheduled_date"],
    "crm.lead": ["name", "partner_id", "expected_revenue", "stage_id"],
    "project.project": ["name", "user_id"],
}


# ------------------------------------------------------------------
# 分发器
# ------------------------------------------------------------------
class McpToolError(Exception):
    """业务层错误（转成 MCP isError 响应，而不是 500）。"""


def dispatch(env, name, arguments, read_only=False):
    """执行一个工具调用，返回可 JSON 序列化的结果对象。"""
    arguments = arguments or {}
    if name in WRITE_TOOLS and read_only:
        raise McpToolError("该 API Key 为只读模式，禁止写操作")

    if name == "list_models":
        return _tool_list_models(env, arguments.get("search"))
    if name == "search_records":
        return _tool_search_records(env, arguments)
    if name == "get_record":
        return _tool_get_record(env, arguments)
    if name == "count_records":
        return _tool_count_records(env, arguments)
    if name == "create_record":
        return _tool_create_record(env, arguments)
    if name == "update_record":
        return _tool_update_record(env, arguments)
    if name == "unlink_record":
        return _tool_unlink_record(env, arguments)
    raise McpToolError(f"未知工具: {name}")


# ------------------------------------------------------------------
# 工具实现
# ------------------------------------------------------------------
def _check_model(env, model):
    Model = env.get(model)
    if Model is None:
        raise McpToolError(f"模型不存在: {model}")
    return Model


def _read_fields(Model, records, fields):
    if fields:
        field_names = fields
    else:
        default = DEFAULT_FIELDS_PER_MODEL.get(Model._name)
        field_names = default or ["name", "display_name"]
    # 只保留模型上真实存在的字段，避免 LLM 幻觉字段导致报错
    valid = set(Model._fields)
    field_names = [f for f in field_names if f in valid] or ["display_name"]
    return records.read(field_names)


def _tool_list_models(env, search):
    domain = [("transient", "=", False)]
    if search:
        # "|" OR 前缀是域列表的一个元素，不能作为 append 的多个参数
        domain = domain + ["|", ("model", "like", search), ("name", "like", search)]
    data = env["ir.model"].sudo().search_read(
        domain, ["model", "name"], order="model", limit=200
    )
    return {"count": len(data), "models": data}


def _tool_search_records(env, arguments):
    model = arguments.get("model")
    Model = _check_model(env, model)
    domain = arguments.get("domain") or []
    fields = arguments.get("fields") or []
    limit = min(max(int(arguments.get("limit") or 10), 1), MAX_LIMIT)
    records = Model.search(domain, limit=limit)
    return {
        "model": model,
        "count": len(records),
        "records": _read_fields(Model, records, fields),
    }


def _tool_get_record(env, arguments):
    model = arguments.get("model")
    Model = _check_model(env, model)
    record_id = int(arguments.get("id"))
    try:
        record = Model.browse([record_id])
        record.check_access_rights("read")
        record.check_access_rule("read")
    except (MissingError, AccessError) as exc:
        raise McpToolError(f"记录不存在或无权访问: {model}#{record_id} ({exc})") from exc
    return {"model": model, "record": _read_fields(Model, record, arguments.get("fields") or [])[0]}


def _tool_count_records(env, arguments):
    model = arguments.get("model")
    Model = _check_model(env, model)
    count = Model.search_count(arguments.get("domain") or [])
    return {"model": model, "count": count}


def _tool_create_record(env, arguments):
    model = arguments.get("model")
    Model = _check_model(env, model)
    values = arguments.get("values") or {}
    try:
        record = Model.create(values)
    except (AccessError, ValidationError, UserError) as exc:
        raise McpToolError(f"创建失败: {exc}") from exc
    return {"id": record.id, "display_name": record.display_name}


def _tool_update_record(env, arguments):
    model = arguments.get("model")
    Model = _check_model(env, model)
    record_id = int(arguments.get("id"))
    values = arguments.get("values") or {}
    try:
        record = Model.browse(record_id)
        record.write(values)
    except (AccessError, MissingError, ValidationError, UserError) as exc:
        raise McpToolError(f"更新失败: {exc}") from exc
    return {"id": record.id, "display_name": record.display_name, "updated": True}


def _tool_unlink_record(env, arguments):
    model = arguments.get("model")
    Model = _check_model(env, model)
    record_id = int(arguments.get("id"))
    try:
        record = Model.browse(record_id)
        name = record.display_name
        record.unlink()
    except (AccessError, MissingError, UserError) as exc:
        raise McpToolError(f"删除失败: {exc}") from exc
    return {"id": record_id, "deleted": True, "display_name": name}


def tools_json():
    """工具定义序列化（给 tools/list 响应用）。"""
    return json.dumps(TOOL_DEFINITIONS, ensure_ascii=False)
