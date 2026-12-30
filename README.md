# Draft Review MCP · 文案审核台

选中一句话，写下你想怎么改。作者收到**原句、段落位置和意见**，不用从聊天记录里找对应段落。可以连续标多处，最后由审稿人在浏览器里点 **✓ 通过** 或 **✕ 返工**。

Local draft review with exact text anchors, version history and seven MCP tools. Human decisions stay in the browser. [English quick start and tool reference](docs/reference.md).

![两条分别指向标题和跨段文字的批注，右侧可以定位原文或做整稿决定](docs/review.png)

## 一分钟体验

需要 Python 3.11 或更新版本。下载仓库后可直接试用。体验命令只使用临时目录和虚构文案。

```sh
git clone https://github.com/z1q1chen/draft-review-mcp.git
cd draft-review-mcp
python3 -m draft_review demo --open
```

1. 拖选文字，松开鼠标就出现「怎么改？」。直接开始打字，也可以点段落旁的气泡选整段。
2. 输入意见，点「保存批注」，或按 ⌘/Ctrl + Enter。保存后稿件仍在待审队列中。
3. 点高亮或右侧批注来回定位。允许跨段、相交的选区和相同词句。修改或删除自己的批注都不会改动原文。
4. 审完后按整稿作决定。下一版送达前可撤销。返工后从同一稿件名送交新版本，旧版的原句和批注仍可查看。

![拖选松开即弹出的「怎么改？」批注框](docs/comment.png)

## 正式使用

创建一个单独的本地目录。下面的命令在 macOS 或 Linux 上运行，Windows 可将 `.venv/bin/` 换成 `.venv\Scripts\`。只使用网页和 CLI 时无需安装第三方 Python 包。

```sh
mkdir -p "$HOME/draft-work"
printf '车库里只剩一辆车。\n\n司机为什么还在等？\n' > "$HOME/draft-work/v1.txt"
python3 -m draft_review submit --project "$HOME/draft-work" first "$HOME/draft-work/v1.txt"
python3 -m draft_review serve --project "$HOME/draft-work" --open
```

保持服务窗口开启。浏览器只监听本机回环地址。作者在另一个终端或通过 MCP 送稿后，点「刷新」获取最新版本。

```sh
python3 -m draft_review list --project "$HOME/draft-work" --status rework
python3 -m draft_review read --project "$HOME/draft-work" first
```

新稿可以通过 MCP 提交。使用命令行时，先写好 `v2.txt`，将下方的 `RETURNED_REVISION` 换成最新退回版的 `revision`。同名的待审版和已通过版不能被覆盖。

```sh
python3 -m draft_review submit --project "$HOME/draft-work" first "$HOME/draft-work/v2.txt" --from-revision RETURNED_REVISION
```

## 用 MCP 连接编辑助手

在仓库目录安装可选依赖。网页和 MCP 要指向**同一个目录**。网页看到的是已保存的批注，MCP 也能读取它们。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install '.[mcp]'
codex mcp add draft-review -- "$PWD/.venv/bin/draft-review-mcp" --project "$HOME/draft-work"
```

如果只允许读稿和读取反馈，在注册命令末尾加 `--read-only`。其他支持 stdio 的客户端可使用下面的配置。将路径替换为本机绝对路径。

```json
{
  "mcpServers": {
    "draft-review": {
      "command": "/absolute/path/to/draft-review-mcp/.venv/bin/draft-review-mcp",
      "args": ["--project", "/absolute/path/to/draft-work"]
    }
  }
}
```

可以这样对助手说。

> 读取 first 的最新版本和每条批注。按原句逐条改写，列出改动。只有整稿已退回时才把改好的全文作为下一版送审。

| MCP 工具 | 功能 |
|---|---|
| `list_reviews` | 按状态列出文案和版本 |
| `get_review` | 获取指定版本正文、状态和整稿意见 |
| `list_comments` | 获取原句、批注、位置和来源 |
| `submit_draft` | 提交初稿或最新退回稿的下一版 |
| `add_comment` | 按原句添加批注，重复出现时明确第几次 |
| `edit_comment` | 修改由 MCP 添加的批注 |
| `delete_comment` | 删除由 MCP 添加的批注 |

MCP 没有整稿通过、退回、撤销决定的工具，也不能修改人工批注。技术细节见 [接口说明与测试](docs/reference.md)。

## 数据和访问范围

- 本机数据存放在项目的 `.draft-review/reviews.sqlite3`。保留好这个目录。原稿以提交时的文本快照为准，修改源文件不会更改已送审的版本。
- 网页使用随机本机链接和同源提交校验。将链接视为本地访问凭据，避免转发或暴露至公网。适合个人本机与受信任的 MCP 客户端，没有多人账号或云同步。
- MCP 进程通过标准输入输出通信。接入客户端后，它可以读取该审核目录中的文案与批注。客户端可能把调用结果发给所用模型。需要分隔的稿件请放入不同工作目录。
- 仅支持 UTF-8 纯文本，Markdown 按原文显示。这里的演示和截图均为虚构内容。
