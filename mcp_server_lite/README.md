# Odoo MCP Server Lite

**Free** MCP (Model Context Protocol) server for Odoo — connect Claude, ChatGPT,
Cursor and any MCP-compatible AI client directly to your Odoo data.

完全免费的 Odoo MCP 服务端：让 AI 客户端（Claude / ChatGPT / Cursor 等）安全地读写你的 Odoo 数据。

## Why Lite 为什么做免费版

MCP 是 AI 时代的开放协议，但商店里的 Odoo MCP 模块全部收费（$88–638）。
Lite 版补上免费空缺：协议开放、代码自研、永久免费。

## Features

- **Streamable HTTP transport** — endpoint at `<your-odoo>/mcp`, stateless, no extra service
- **7 tools** — `list_models`, `search_records`, `get_record`, `count_records`,
  `create_record`, `update_record`, `unlink_record`
- **API key auth** — keys bind to an Odoo user; groups + record rules fully enforced
- **Read-only mode** — per-key switch for safe read-only integrations
- **No external service** — pure Odoo module, depends on `base` only

## Quick start

1. Install the module in Odoo 18.
2. Open menu **MCP Server → API 密钥**, create a key (bind to a user), click 生成密钥,
   copy the shown value.
3. Configure your MCP client (example for Claude Desktop / Cursor):

```json
{
  "mcpServers": {
    "odoo": {
      "url": "https://your-odoo.com/mcp",
      "headers": {
        "Authorization": "Bearer <your-api-key>"
      }
    }
  }
}
```

4. Ask your AI: "在 Odoo 里有多少个客户？" — done.

## Security model

- Keys are stored **hashed** (SHA-256) — the plaintext is shown only once at creation.
- Every request runs **as the bound Odoo user**: access rights, groups and record
  rules all apply. The AI can only see what that user can see.
- Enable **read-only mode** per key to block create/update/delete tools.

## Compatibility

- Odoo 18.0 (branch `18.0`)
- Any MCP client supporting Streamable HTTP (Claude Desktop, Cursor, ChatGPT, …)

## Author

yingdong · [Odoo Apps Store](https://apps.odoo.com/apps/modules/18.0/mcp_server_lite)
