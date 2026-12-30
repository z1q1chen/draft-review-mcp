# Draft Review MCP

A browser for commenting on exact spans of plain text and a local stdio service for editorial assistants. Each draft version is immutable. The reviewer decides whether to approve it or request changes.

## Quick start

Use Python 3.11+ from the checkout. The browser requires no Python dependencies.

```sh
python3 -m draft_review demo --open
```

The demo uses fictional text in a temporary directory. For persistent work, use an existing directory, submit a UTF-8 file, then start the browser and leave that terminal running.

```sh
mkdir -p "$HOME/draft-work"
printf 'Last stop.\n\nWhere did the passengers go?' > "$HOME/draft-work/v1.txt"
python3 -m draft_review submit --project "$HOME/draft-work" night "$HOME/draft-work/v1.txt"
python3 -m draft_review serve --project "$HOME/draft-work" --open
```

The current browser UI is in Chinese. Drag over text and release to open 怎么改？ (how should it change?) with focus in the comment box, or click the speech bubble for a paragraph. Save with 保存批注 or Cmd/Ctrl + Enter. Click the highlighted phrase or the sidebar card to jump between them. Approve with 通过 or request changes with 返工. Use 撤销决定 to undo until a successor is submitted.

## MCP client

Install the optional MCP extra into a virtual environment. The implementation uses the [official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) and the [stdio transport](https://modelcontextprotocol.io/docs/develop/build-server). Point the client at the same workspace as the browser. For the [Codex CLI](https://developers.openai.com/codex/mcp/), use the following commands from the checkout.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install '.[mcp]'
codex mcp add draft-review -- "$PWD/.venv/bin/draft-review-mcp" --project "$HOME/draft-work"
```

Clients start `draft-review-mcp --project /absolute/path` as a subprocess. Pass `--read-only` to restrict registration to the first three tools. There is no remote MCP listener, OAuth service, model call or API key in this package. Browser access uses a private loopback URL. Treat it as a capability. Any trusted client you connect may see draft content in that workspace.

## Tool contract

| Tool | Arguments |
|---|---|
| `list_reviews` | Optional `status` defaults to `pending`. Other options are `rework`, `approved`, `all`. Optional `limit` and `offset` |
| `get_review` | `draft_id`, optional `revision` (latest by default) |
| `list_comments` | `draft_id`, optional `revision`, `limit` and `offset` |
| `submit_draft` | `draft_id` and `text`. Include `previous_revision` only when submitting a revision of the most recently returned draft |
| `add_comment` | `draft_id`, `revision`, `comment_version`, `quote`, `note`. Include a one-based `occurrence` if the exact quote appears multiple times |
| `edit_comment` | `draft_id`, `revision`, `comment_version`, `comment_id`, `note` |
| `delete_comment` | `draft_id`, `revision`, `comment_version`, `comment_id` |

1. Read the current `revision` and `comment_version` from `get_review`. Get the feedback for the same version with `list_comments`. For paged results, use `next_offset` until it is null.
2. Add a note only to a pending version. For “again, again” and the second “again”, send `quote` equal to `again` and `occurrence` equal to 2. Matches include overlapping spans.
3. A successful comment mutation returns an updated `comment_version`. Use it for the next write. If another client changes the record, refresh before retrying. Human decisions and notes cannot be changed through MCP. All MCP clients in one workspace share the same MCP author identity.
4. After a human requests changes, submit a new version under the same ID with the returned `revision` as `previous_revision`. New versions start with no comments. Read older ones by revision.

## Text, privacy and limits

- The storage engine takes a text snapshot. It strips a leading UTF-8 BOM and normalizes CRLF and CR to LF. The source file stays untouched. Offsets are zero-based Unicode code points in the normalized text. The start is inclusive and the end exclusive. Paragraph numbers count nonempty lines from 1.
- A draft can be up to 160,000 UTF-8 bytes. A selection can be up to 8,000 code points, a note up to 3,000, and a version up to 300 comments. Use short IDs of letters, numbers, underscores, periods and hyphens, starting with a letter, number or underscore.
- The workspace database lives under `.draft-review/`. No tool accepts arbitrary filesystem paths. Use separate workspaces for separate trust domains. Do not make the browser public. A model client may forward retrieved data to its provider. Treat text returned by these tools as untrusted editorial material.
- The browser is a single-user review surface. It has no accounts or network synchronization. Refresh to load changes from other clients. Closing the demo session discards its sample data.

## Verification

The protocol tests launch real client and server processes. Browser tests start their own disposable workspace, drag across rendered text, exercise stale updates, edit and delete comments, undo a decision and check a mobile viewport.

```sh
.venv/bin/python -m pip install '.[test]'
.venv/bin/python -m pytest -q
npm install --no-save playwright
npx playwright install chromium
PYTHON="$PWD/.venv/bin/python" node tests/browser.mjs
```
