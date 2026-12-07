# -*- coding: utf-8 -*-
"""MCP API 密钥：每个密钥绑定一个 Odoo 用户，AI 客户端以该用户身份操作，
所有访问权限与记录规则完整生效。密钥只保存 SHA256 哈希，创建时明文仅展示一次。"""
import hashlib
import secrets

from odoo import api, fields, models


class McpApiKey(models.Model):
    _name = "mcp.api.key"
    _description = "MCP Server API Key"

    name = fields.Char(required=True, help="便于识别，如：Claude Desktop")
    user_id = fields.Many2one(
        "res.users", required=True, string="绑定用户", index=True,
        default=lambda self: self.env.user,
        help="AI 客户端将以该用户身份访问 Odoo（受其权限和记录规则约束）",
    )
    key_hash = fields.Char(string="密钥哈希", readonly=True)
    key_hint = fields.Char(string="密钥提示", readonly=True, help="前4位+后4位")
    plain_key_display = fields.Char(string="新生成的密钥", copy=False)
    active = fields.Boolean(default=True)
    last_used_date = fields.Datetime(readonly=True)
    read_only = fields.Boolean(
        string="只读模式",
        default=False,
        help="开启后仅允许查询类工具（搜索/读取/计数），禁止创建、修改、删除",
    )

    _sql_constraints = [
        ("key_hash_uniq", "unique(key_hash)", "每个密钥哈希必须唯一"),
    ]

    # ------------------------------------------------------------------
    @staticmethod
    def _hash(raw_key):
        return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()

    def action_generate_key(self):
        """生成新密钥：明文仅此刻返回一次（表单临时展示），库中只存哈希。"""
        self.ensure_one()
        raw = secrets.token_urlsafe(32)
        self.write(
            {
                "key_hash": self._hash(raw),
                "key_hint": raw[:4] + "..." + raw[-4:],
                "plain_key_display": raw,
            }
        )
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "message": f"新密钥已生成（仅本次显示）：{raw}",
                "type": "warning",
                "sticky": True,
            },
        }

    # ------------------------------------------------------------------
    @api.model
    def check_key(self, raw_key):
        """校验明文密钥，返回 (user_id, key_record)；失败返回 (False, None)。"""
        if not raw_key:
            return False, None
        key_hash = self._hash(raw_key.strip())
        record = self.sudo().search(
            [("key_hash", "=", key_hash), ("active", "=", True)], limit=1
        )
        if record:
            record.sudo().write({"last_used_date": fields.Datetime.now()})
            return record.user_id.id, record
        return False, None
