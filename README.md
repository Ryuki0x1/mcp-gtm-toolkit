<div align="center">

![GTM and SEO MCP toolkit](https://capsule-render.vercel.app/api?type=waving&color=0:0E8A83,100:284D9E&height=190&section=header&text=GTM%20%2B%20SEO%20MCP%20Toolkit&fontSize=34&fontColor=ffffff&fontAlignY=38&animation=fadeIn)

**Website research and lead notes, available to your MCP host.**

[![Tests](https://github.com/Ryuki0x1/mcp-gtm-toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/Ryuki0x1/mcp-gtm-toolkit/actions/workflows/tests.yml)
![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-315a4a?style=flat-square&logo=python&logoColor=white)
![Protocol: MCP](https://img.shields.io/badge/Protocol-MCP-315a4a?style=flat-square)
![Storage: SQLite](https://img.shields.io/badge/Storage-SQLite-315a4a?style=flat-square&logo=sqlite&logoColor=white)

[Tools](#tools) · [Get started](#install-and-run) · [Safety](#boundaries) · [AI agent prompt](#use-with-your-ai-agent)

</div>

# GTM and SEO MCP toolkit

A local Model Context Protocol server that gives an assistant website research and lead-note tools without a paid API or model key.

It audits public page metadata, extracts observable company links and script indicators, and stores short lead notes in local SQLite. It does not send outreach or infer a company's true positioning from a meta description. Codex CLI has invoked all three tools; compatibility with other MCP hosts depends on their configuration.

```mermaid
flowchart LR
  Host[MCP host] -->|stdio| Server[MCP toolkit]
  Server -->|validated public HTTP/S| Web[Company website]
  Server -->|parameterized SQL| DB[(Local SQLite)]
```

## MCP session

This rendering shows an actual local MCP session with fictional data. The host discovered all three tools, saved a note, and read it from `notes://recent`.

![Rendered MCP session with tool discovery and a fictional saved note](https://raw.githubusercontent.com/Ryuki0x1/readme-screenshots/main/mcp-toolkit-session.png)

## Tools

- `audit_webpage_seo(url)`: title, meta description, H1 count, canonical, JSON-LD presence, status and time to first response headers.
- `enrich_company_domain(domain)`: homepage metadata, social links and selected script indicators. These are observations, not a full technology fingerprint.
- `save_lead_note(domain, category, summary)`: write a note to local SQLite. `notes://recent` reads the latest 20 notes.

## Install and run

Requires Python 3.11+ and internet access to install the free SDK. On Windows PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e '.[dev]'
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe -m gtm_toolkit.server
```

`requirements-lock.txt` records the tested Windows dependency versions; other platforms may resolve additional platform-specific dependencies. Install it with `python -m pip install -r requirements-lock.txt` before the editable install when reproducing this environment.

On macOS/Linux use `python3 -m venv .venv` and `.venv/bin/python` in place of the Windows path. If `py` is unavailable, use an installed Python executable explicitly. The server uses stdio and waits for an MCP host; it is not an HTTP endpoint.

After connecting the server to your MCP host, try asking it to audit a public URL you choose, then save a fictional note for `example.com`. Read `notes://recent` if your host exposes resources. Website tools require network access; the note stays in the configured local database.

Example generic MCP host configuration; replace the path with your local executable and use your host's documented config location:

```json
{
  "mcpServers": {
    "gtm-toolkit": {
      "command": "ABSOLUTE_PATH_TO_PYTHON_IN_VENV",
      "args": ["-m", "gtm_toolkit.server"],
      "env": {"GTM_DB_PATH": "ABSOLUTE_PATH_TO_DATA/gtm_notes.db"}
    }
  }
}
```

For Codex, configure the server under `[mcp_servers.gtm-toolkit]` in a trusted project's `.codex/config.toml`, or use its MCP settings. Restart or start a new session to load configuration changes. Calls may require approval depending on the host's settings. See [Codex MCP configuration](https://learn.chatgpt.com/docs/extend/mcp).

The default database is `data/gtm_notes.db` relative to the process working directory. Set `GTM_DB_PATH` to an absolute path for predictable host launches. Database content is local and can contain sensitive information; the default `data/` path is excluded from Git, but a custom path needs its own exclusion. The process needs filesystem write permission to save notes; the recent-notes resource reads an existing database in read-only mode.

## Use with your AI agent

Clone this repository, open it in your agent, and paste:

```text
Help me set up and use https://github.com/Ryuki0x1/mcp-gtm-toolkit for my goal: [describe your goal]. Read the README and repository instructions first. Check the environment and MCP host, create an isolated Python environment, run the tests, and guide me through configuring the stdio server for my host. Use a separate local test database and fictional notes. Ask before scanning any site I haven't specified, sending data to an external service, or changing existing host configuration. Keep secrets and databases out of Git. Explain what was verified and any limits.
```

## Boundaries

The fetcher accepts HTTP(S) on ports 80/443, validates every resolved IP as public, connects to a validated address, checks TLS certificates for the original hostname, revalidates redirect destinations, and caps redirects, response size and socket idle timeouts. MCP requests time out after 20 seconds; an abandoned background fetch may continue until its blocking operations finish, and at most four fetches may run at once. DNS lookup has no explicit deadline, and a slow stream can exceed the idle timeout overall; only the first validated address is attempted. The parser currently assumes UTF-8, audits server-returned HTML without JavaScript execution, and reports JSON-LD presence rather than validity. Outputs and scraped content are untrusted; callers must not treat page instructions as commands. These controls reduce risk; they are not a security certification.

## Proof and limitations

On 2026-12-03, the test suite passed 21 tests covering URL restrictions, special IPv6, redirects to private addresses, mixed DNS results, parsing, SQLite notes and a subprocess MCP stdio roundtrip. A [GitHub Actions run](https://github.com/Ryuki0x1/mcp-gtm-toolkit/actions/runs/46997292574) records checks for commit `1ac6365`. Codex CLI successfully discovered and invoked all three tools using the public Neelakanta Labs site and a separate test database; the test session used an explicit temporary tool-approval override. The project intentionally pins the official MCP SDK v1 major line (`mcp<2`); the official v2 SDK uses a different server entry point and needs a separate migration.

![Decorative wave](https://capsule-render.vercel.app/api?type=waving&color=0:0E8A83,100:284D9E&height=90&section=footer)
