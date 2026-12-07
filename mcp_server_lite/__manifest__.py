# -*- coding: utf-8 -*-
{
    'name': 'Odoo MCP Server Lite',
    'version': '18.0.1.0.0',
    'category': 'Tools',
    'summary': 'Connect Claude, ChatGPT, Cursor & AI agents to your Odoo via MCP (free)',
    'description': """
Odoo MCP Server Lite - 免费版
==============================
Expose your Odoo data to AI agents through the open Model Context Protocol (MCP).
让 Claude / ChatGPT / Cursor 等 AI 客户端通过 MCP 协议直接读写你的 Odoo 数据。

Features 功能
-------------
* Streamable HTTP transport (POST /mcp), stateless, no extra services
* API key authentication, per-user access rights & record rules fully applied
* 7 tools: list_models, search_records, get_record, create_record,
  update_record, unlink_record, count_records
* Optional read-only mode
* Works with Claude Desktop / Cursor / ChatGPT and any MCP client

Setup 配置
----------
1. Install, then go to Settings > MCP Server and create an API key.
2. Point your MCP client to: <your-odoo-url>/mcp
   with header  Authorization: Bearer <your-api-key>
3. Done - your AI assistant can now query and update Odoo.

上架前 TODO
-----------
- [ ] icon + index.html + 封面
""",
    'author': 'yingdong',
    'website': 'https://github.com/cmd1234/mcp_server_lite',
    'license': 'OPL-1',
    'images': ['images/cover.png'],
    'depends': ['base'],
    'data': [
        'security/ir.model.access.csv',
        'views/mcp_api_key_views.xml',
        'views/menus.xml',
    ],
    'application': False,
    'installable': True,
}
