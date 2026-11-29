# WebDAV Knowledge MCP

面向 WebDAV 文档库的只读 MCP 服务。让 MCP 客户端浏览和搜索文档，读取 Markdown 与有文本层的 PDF，并用带文件路径和行号或页码的原文证据回答问题。

已在坚果云 WebDAV 上测试。只需你自己的 WebDAV 账号和应用密码。[坚果云 WebDAV 配置说明](https://help.jianguoyun.com/?p=2064)

## 安装

需要 Python 3.10 或更高版本。以下命令适用于 Windows PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "webdav-knowledge-mcp==1.0.0"
```

需要语义检索和带引用的问答时，安装语义扩展并下载本地模型。

```powershell
.\.venv\Scripts\python.exe -m pip install "webdav-knowledge-mcp[semantic]==1.0.0"
.\.venv\Scripts\python.exe -m webdav_knowledge_mcp.embedding
```

[源码安装、macOS/Linux 和 Docker](docs/usage.md) · [PyPI 首发验收](docs/installation.md)

## 配置客户端

创建本地 `.env` 文件。使用坚果云时，密码填写为第三方应用密码。

```dotenv
NUTSTORE_URL=https://dav.jianguoyun.com/dav/
NUTSTORE_USERNAME=you@example.com
NUTSTORE_PASSWORD=your-app-password
```

在客户端添加 stdio MCP 服务器。将两个路径替换为本机的实际绝对路径。

```json
{
  "mcpServers": {
    "webdav-knowledge": {
      "command": "C:\\path\\to\\.venv\\Scripts\\webdav-knowledge-mcp.exe",
      "env": {
        "NUTSTORE_ENV_FILE": "C:\\path\\to\\.env"
      }
    }
  }
}
```

在 macOS 或 Linux 上将可执行文件路径指向虚拟环境的 `.venv/bin/webdav-knowledge-mcp`。先运行 `webdav-knowledge-smoke --registration-only` 检查 MCP 启动和工具注册，再调用 `check_connection` 检查 WebDAV 登录。

## 查找文档与引用

| 任务 | 工具 |
| --- | --- |
| 浏览目录和按文件名查找 | `list_directory`、`search_file` |
| 读取文本、Markdown 结构或 PDF 指定页 | `read_file`、`read_markdown`、`read_pdf` |
| 查正文或维护 SQLite 索引 | `search_content`、`sync_index`、`index_status`、`search_index` |
| 基于已索引的文档做语义检索和带引用的问答 | `sync_embeddings`、`search_semantic`、`retrieve_rag_context`、`finalize_rag_answer` |

对同一个目录运行 `sync_index` 和 `sync_embeddings` 后，客户端可检索证据，再提交摘录。服务端复核原文并返回文件路径、文本行号或 PDF 物理页码。证据不足时会返回 `insufficient_evidence`。扫描版 PDF 需先做 OCR。[完整工具示例](docs/usage.md#用原文证据回答)

## 数据与许可

WebDAV 访问为只读。索引包含正文，保存在本机 SQLite。向量在本地生成，使用托管模型的客户端可能把返回的片段发送给模型服务。WebDAV 路径范围由账户授权和配置的 URL 决定。[数据说明与安全报告](SECURITY.md)

本项目由 Neville 独立开发，按 Apache-2.0 发行。坚果云名称用于说明兼容性。[LICENSE](LICENSE) · [NOTICE](NOTICE) · [第三方许可说明](docs/open_source.md)

## 参与开发

`src/webdav_knowledge_mcp/` 包含 MCP 入口、WebDAV 适配、文档解析和检索逻辑。`tests/` 使用本地 WebDAV 夹具和实际 MCP 子进程进行测试。

[架构](docs/architecture.md) · [贡献指南](CONTRIBUTING.md) · [验收记录](docs/installation.md) · [ROADMAP](docs/ROADMAP.md)
