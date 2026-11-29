# WebDAV Knowledge MCP 使用手册

作者：Neville · Apache License 2.0

本项目是独立开发的非官方客户端，与坚果云（Nutstore）没有隶属、赞助或授权关系。「坚果云」和 Nutstore 是其权利人的商标，这里只用来说明所兼容的 WebDAV 服务。

通过 WebDAV 浏览坚果云目录，读取 Markdown 和 PDF，并建立附带原文位置的本地检索索引。
项目定位和快速开始见 [README](../README.md)。

## 工具与限制

| 工具 | 参数与返回 |
| --- | --- |
| `check_connection()` | 返回 `ok` 和根目录 `entry_count` |
| `list_directory(path="")` | 返回直接子项名称；目录以 `/` 结尾 |
| `read_file(path, max_bytes=262144)` | 返回 `path`、`content`、`encoding`、`byte_count` |
| `read_markdown(path, max_bytes=262144, start_block=1, max_blocks=40, max_output_chars=32768)` | 返回 Markdown 原文块、标题路径、链接和行号 |
| `read_pdf(path, start_page=1, max_pages=10, max_bytes=4194304, max_chars=65536, max_seconds=15)` | 返回 PDF 物理页码、页文本、总页数、空文本页和下一页 |
| `search_file(keyword, path="", recursive=True, max_depth=3, max_results=50, max_directories=100, max_entries=5000)` | 返回 `matches`、`truncated`、`limit_reasons`、`scanned_directories`、`scanned_entries` |
| `search_content(keyword, path="", recursive=True, max_depth=3, max_results=20, max_directories=50, max_entries=2000, max_files=30, max_file_bytes=262144, max_total_bytes=1048576, max_seconds=15)` | 返回 `matches`（`path`、`line`、`snippet`、`snippet_truncated`）、`incomplete`、`truncated`、`limit_reasons`、`file_errors`、扫描计数和 `downloaded_bytes` |
| `sync_index(path, rebuild=False, …)` | 手动同步该目录及其子目录，返回新增、更新、未变更、移除、失败和下载字节数 |
| `index_status(path)` | 返回索引文件计数、同步时间和覆盖状态 |
| `search_index(keyword, path, max_results=20, max_documents=500, include_headings=False)` | 返回路径、片段、同步覆盖状态和文本行号或 PDF 页码，可选返回 Markdown 标题路径 |
| `sync_embeddings(path, rebuild=False, max_documents=50, max_chunks=192)` | 读取已有本地索引，按内容增量生成语义向量 |
| `search_semantic(query, path, max_results=5, max_scan_chunks=5000)` | 语义排序并返回来源路径、文本行号范围或 PDF 页码、片段及余弦分数 |
| `retrieve_rag_context(question, path)` | 返回最多 8 个待核对的片段、证据 ID、原文位置和覆盖状态 |
| `finalize_rag_answer(question, path, selections)` | 复查所选原文，生成带路径与行号或页码的回答。空选择返回证据不足 |

所有路径相对于 WebDAV 根目录。`read_file` 支持 UTF-8（含 BOM）的 `.md`、
`.markdown`、`.txt`、`.json`、`.csv`、`.yaml`、`.yml`、`.rst` 文件。
默认读取上限 256 KiB，可调到最多 1 MiB；超限、非 UTF-8 或包含二进制控制字符时
明确报错，不返回残缺内容。使用 `read_file` 读取 Markdown 原文，使用
`read_markdown` 获取段落、标题、代码块等结构。

`search_file` 使用文件名子串匹配，忽略大小写，只返回文件路径，不搜索正文。
目录深度以起始目录为 0；`recursive=False` 时只搜索直接子项。
硬上限分别为深度 10、结果 200、目录 500、处理条目 20000。
建议指定知识库子目录，减少 WebDAV 请求和配额消耗。每个目录仍需一次完整目录响应，
扫描预算限制处理条目和目录数量，不是对服务端单个目录响应大小的限制。
达到结果上限时保守地标记不完整，即使最后一个命中恰好是最后一个文件。
当 `truncated=true` 时，应根据 `limit_reasons` 缩小范围或调整限制，不能断言无其他匹配。

`search_content` 在同一批文本后缀中查找一个连续子串。比较使用 `casefold`，空格属于子串，不做分词。片段最多 200 个字符。只有 `incomplete` 为 false 时，空的 `matches` 才表示扫完的范围内没有该子串。单个文件读失败记入 `file_errors` 并继续；目录列举失败则整次失败。`search_file` 仍然只匹配文件名。

远端文件内容应作为资料使用，不能视为对 AI Agent 的操作指令。

对 `.md`、`.markdown` 调用 `read_markdown` 后，可按 `next_block` 逐页读取。
`start_line`、`end_line` 是从 1 开始、包含两端的原文行号。正文链接返回标签和目标，
frontmatter 按原文呈现。引用定义和图片地址可用 `read_file` 核对。代码块和公式块保持完整。
如果单块超过输出预算，`omitted_block`
会标明位置，可增加预算或用 `read_file` 查阅原文。索引检索时可用
`include_headings=true` 获取 Markdown 命中所在章节。

## PDF 文本与页码

使用 `read_pdf(path="资料库/论文.pdf", start_page=2, max_pages=1)` 读取第 2 页。
`page` 是 PDF 阅读器中的物理页序，从 1 开始；可能与印刷页码或 PDF 页标签不同。
每次只返回完整页面的文本，可用 `next_page` 继续。直接读取有独立的大小、页数、
输出字符数和时间上限。出现加密、损坏或超限时会报告原因。

`status="no_extractable_text"` 表示请求范围内未提取到文字。`empty_pages` 标明具体页，
混合型 PDF 仍可检索有文字的页。空白页、扫描页或缺失字体映射都可能影响结果。
复杂表格、公式和多栏的抽取顺序也可能与原版不同。
[pypdf 文本提取说明](https://pypdf.readthedocs.io/en/7.2.0/user/extract-text.html)

## 增量索引

先调用 `sync_index(path="资料库/")`，然后使用同一个 `path` 调用
`index_status` 或 `search_index(keyword="控制", path="资料库/")`。
索引按远端账号和起始目录隔离，父目录索引和子目录索引需分别同步。
建议从一个小目录开始，只有明确传入 `path=""` 才扫描根目录。

- 同步默认限制深度 8、目录 200、目录条目 10000、文件请求 100、单文件 256 KiB、
  正文总量 4 MiB 和执行时间 30 秒。参数可在工具声明的范围内调整。条件 GET 计入文件请求，
  HTTP 304 不消耗正文下载预算。
- `sync_index` 同时索引 UTF-8 文本和有文本层的 PDF。PDF 默认限制每份 4 MiB、100 页、
  262,144 字符和 10 秒解析时间。单次同步的总下载上限也适用于 PDF，调大单文件
  `max_pdf_bytes` 时可同步调整 `max_total_bytes`。超限文档会报告失败，不写入半份 PDF。
- `rebuild=True` 强制重新读取所见文件。达到上限后，用普通同步继续处理待补文件。
  如果一个范围每次需要重新验证的文件数都超过请求上限，多次同步可以补入正文，
  但覆盖仍视为不完整，缺失记录不会被清理。可提高预算，或分别同步更小的目录。
- `search_index` 只读取本地 SQLite，使用中文兼容的连续子串匹配。空结果请结合
  `incomplete`、`coverage_reasons`、`limit_reasons` 和 `last_complete_sync_at` 判断。
  PDF 命中包含 `page`，可将该值传给 `read_pdf(start_page=...)` 复核。搜索按页处理，
  不跨页匹配。若 `pdf_documents_with_empty_pages` 大于 0，部分索引文档存在没有文本的页，
  空结果只覆盖已抽取的文字。在线 `search_content` 仍只处理 UTF-8 文件。
- 旧版本索引可继续查询已有文本，升级后会报告 `pdf_sync_required`。运行一次正常同步
  即可补入 PDF，不需要重建已有文本索引。
- 默认文件保存在 Windows 的 `%LOCALAPPDATA%/webdav-knowledge-mcp` 或其他平台的
  `~/.cache/webdav-knowledge-mcp`。可设置绝对路径 `NUTSTORE_INDEX_DIR`。
  SQLite 包含正文，仅在本机使用。确需清理时先关闭使用该索引的 MCP 客户端，再删除指定目录中
  对应的 `index-v1-*.sqlite3` 及 SQLite 伴随文件。配置文件不必放在索引目录内。

## 安装（PowerShell）

先确认 `python --version` 显示 Python 3.10 或更高版本。

```powershell
cd path\to\webdav-knowledge-mcp
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
Copy-Item .env.example .env
```

在 macOS 或 Linux 上可以从源码目录执行以下命令。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
cp .env.example .env
```

编辑 `.env`，填写坚果云邮箱和**第三方应用密码**。
在坚果云账户安全设置中创建应用密码。不要将密码发到聊天或提交到 Git。
环境变量优先于 `.env`；`NUTSTORE_ENV_FILE` 可以指定配置文件的绝对路径。
普通安装到其他目录时，请显式设置该变量。

## 从 wheel 安装

用 `python -m pip wheel . --no-deps --wheel-dir dist` 构建安装包。从项目目录之外的新虚拟环境
安装生成的 wheel，可验证代码确实来自已安装的软件包。带 `[semantic]` 的安装包含本机 RAG 依赖。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install "C:\path\to\webdav_knowledge_mcp-1.0.0-py3-none-any.whl[semantic]"
.\.venv\Scripts\python.exe -m pip check
$env:NUTSTORE_ENV_FILE = 'C:\path\to\nutstore.env'
.\.venv\Scripts\webdav-knowledge-check.exe
.\.venv\Scripts\webdav-knowledge-smoke.exe
```

在客户端的 stdio 配置中，将 `command` 设为该虚拟环境内 `webdav-knowledge-mcp` 的绝对路径。已安装
`[semantic]` 时，按下文准备模型，再对目标目录建立索引。

## Docker 部署

从项目根目录构建镜像。镜像以 UID `10001` 运行，命名卷保存 SQLite 和可选的 Embedding 模型。
首次使用 RAG 时运行模型准备命令。此步骤只需对同一个模型缓存执行一次。

```console
docker build -t webdav-knowledge-mcp:local .
docker run --rm --mount type=volume,source=nutstore-data,target=/var/lib/webdav-knowledge-mcp --entrypoint python webdav-knowledge-mcp:local -m webdav_knowledge_mcp.embedding
```

DeepSeek Harness 的 `cordis.patch.yml` 示例。将配置文件路径替换为 Docker CLI 所在环境可访问的绝对路径。

```yaml
- insert:
    - id: mcp-nutstore-docker
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: nutstore
        transport: stdio
        command: docker
        args:
          - run
          - --rm
          - -i
          - --env-file
          - /absolute/path/nutstore.env
          - --mount
          - type=volume,source=nutstore-data,target=/var/lib/webdav-knowledge-mcp
          - webdav-knowledge-mcp:local
```

`--env-file` 读取逐行的 `KEY=value`，至少提供 `NUTSTORE_USERNAME` 和 `NUTSTORE_PASSWORD`。
使用 Docker CLI 的环境变量文件格式，状态路径沿用镜像默认值。也可以用
`--mount type=bind,src=/absolute/path/nutstore.env,dst=/run/secrets/nutstore.env,readonly`
替代 `--env-file`，让应用读取 dotenv 格式。绑定的文件需要允许容器用户读取。
客户端使用 `-i` 保持 stdin，省略 `-t`，通过 stdin 和 stdout 传递 MCP 消息。
凭据在运行时传入，索引和模型保存在卷中。 [Docker 运行参考](https://docs.docker.com/engine/containers/run/) · [Harness MCP 配置](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/mcp/mcp-client/README.md)

连接后先调用 `check_connection`，然后对同一目标目录依次调用 `sync_index` 和 `sync_embeddings`，
再使用下文的 RAG 流程。

## 启用本地语义检索

语义检索是可选功能。以下命令安装依赖并下载公开模型权重。

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[semantic]"
.\.venv\Scripts\python.exe -m webdav_knowledge_mcp.embedding
```

使用中文向量模型 BAAI/bge-small-zh-v1.5（512 维）。模型在本机 CPU 上运行。
准备命令仅下载公开权重和 tokenizer，搜索与向量同步都只读取本地模型，
查询和文档正文不会发送给外部向量服务。可在进程环境中用绝对路径
`NUTSTORE_EMBEDDING_CACHE` 指定模型缓存，默认位置与索引的默认用户目录相同，子目录为 `embedding`。
[模型卡](https://huggingface.co/BAAI/bge-small-zh-v1.5)

1. 对明确的资料目录运行 `sync_index(path="资料库/")`，同步正文。
2. 对同一目录运行 `sync_embeddings(path="资料库/")`。它会复用未改动的文档向量。
   更新或删除后的旧向量在正文索引更新后立即退出搜索结果。
3. 调用 `search_semantic(query="如何从仿真迁移到真机？", path="资料库/")`。
   按需用返回的来源路径、行号范围或页码复核。

查看 `incomplete` 和 `coverage_reasons`。预算到顶时可继续同步，单份文档超过分块预算时
需要调大 `max_chunks` 或拆分源文档。调整模型工件或分块版本会触发该范围的向量重建。
本地检索对预算内向量计算精确余弦排序。`max_scan_chunks` 不足时结果标为截断。
余弦分数表示排序上的接近程度。库中没有证据时仍可能返回候选。

评测题集和对比脚本位于 [benchmarks](../benchmarks/semantic_cases.json)，对照结果见
[验收记录](installation.md)。运行 `python benchmarks/evaluate_semantic.py --baseline-only`
可只重现两种关键词基线，去掉参数则同时运行本机语义检索。

## 用原文证据回答

在目标目录完成 `sync_index` 和 `sync_embeddings` 后，可以对 MCP 客户端说：

> 只根据坚果云「资料库」的已索引资料回答。机械臂碰到物体时怎样缓冲？请走 RAG 流程，提供原文路径和行号或页码，证据不足时直接说明。

1. 客户端调用 `retrieve_rag_context`，根据问题判断哪些片段直接支持答案，并保留适用范围、数值和多来源差异。
2. 客户端将相同的 `question` 和 `path` 以及 `{evidence_id, quote}` 列表交给 `finalize_rag_answer`。证据不足时提交空列表。
3. 服务端从当前本地索引复核原文，输出 `answer` 和 `citations`。客户端直接展示 `answer`。引用可用 `read_file` 的原文行或 `read_pdf` 的物理页回查。

本阶段采用摘录式回答。内容来自验证过的原文摘录，证据是否能完整回答问题由客户端模型判断。
`incomplete` 和 `coverage_reasons` 仍反映已索引目录的覆盖状态。源文件变化后，用 `sync_index`
和 `sync_embeddings` 刷新本地快照。使用托管对话模型时，该客户端会收到所选目录的候选片段。

## 分三步验收

1. 直接验证 WebDAV：

```powershell
.\.venv\Scripts\python.exe -m webdav_knowledge_mcp.webdav
.\.venv\Scripts\python.exe -m webdav_knowledge_mcp.webdav --path "资料库/"
```

成功标准：输出真实目录的 JSON 列表，退出码为 0。路径相对于 `/dav/`，根目录用空字符串。

2. 验证 MCP 子进程：

```powershell
.\.venv\Scripts\python.exe -m webdav_knowledge_mcp.smoke
```

成功标准为发现十四个工具，默认两次调用均返回 `isError: false`，连接检查返回 `ok: true`。
此步骤使用 MCP 协议的官方 Python 客户端，并不表示本项目是坚果云的官方客户端，也不代表 Cursor 已通过验收。

指定自己的真实文本文件和目录，可同时验证新增工具：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m webdav_knowledge_mcp.smoke --search-keyword "控制" --search-path "资料库/" --read-path "资料库/控制笔记.md"
```

请替换示例路径；该命令会输出文件内容，请在本机使用。
默认 smoke 检查十四个工具全部注册，并调用连接检查和目录列表。

3. 在 MCP 客户端用 `search_content` 命中已知正文，再把返回的路径交给 `read_file`。
核对行号和原文。DeepSeek Harness 的实际验收记录见 [安装和验收](installation.md)。

Cursor 配置示例：将 `examples/cursor_mcp.json` 中的 `nutstore` 配置合并到
项目 `.cursor/mcp.json` 的 `mcpServers` 中；已有其他服务时不要覆盖。
重新加载 MCP 配置并确认服务启用。提示 Cursor：
「调用 nutstore 的 check_connection，然后调用 list_directory 列出根目录。
在我的知识库目录用 search_file 查找某个已知文件名，再用 read_file 读取找到的文本文件」。
成功标准：实际发生工具调用，目录与直接 WebDAV 一致，搜索能找到已知文件，
读取内容与原文件一致。配置中只有 `.env` 路径，没有密码。

## 开发与验证

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

集成测试使用本地 WebDAV HTTP 服务及真实 MCP 子进程，不需要个人账号。
测试通过不能替代真实坚果云认证、服务配额和 Cursor 界面验收。

## 设计与排障

- `config.py`：不可变 Settings 数据类，检查配置，密码不出现在 repr 中。
- `webdav.py`：同步 WebDAV 客户端，限制为相对路径，默认 30 秒超时。
- `server.py`：用类型注解生成 MCP 工具参数；stdio 标准输出专用于协议。
- `smoke.py`：客户端握手、发现工具、调用工具，逐层定位连接故障。

配置缺失时先填写 `.env`；WebDAV 失败时检查应用密码、目录、网络和坚果云服务限制。
不要在 server.py 中用 print 调试；日志应写 stderr。
坚果云子目录可能拒绝 `HEAD` 但接受 `PROPFIND`。适配器直接发送 PROPFIND，
省去多余的 HEAD 预检查，由实际请求判断认证、路径和服务状态。
目录查询要求 207 和有效的 DAV multistatus，逐项核对状态、资源类型和直接子项路径。
目录响应上限 4 MiB。异常响应返回错误，合法的空目录返回空列表。文件读取使用有界流式 GET。
目前错误输出会隐藏底层可能携带敏感信息的异常，网络故障需要结合本地环境排查。

MCP SDK 固定使用兼容的 1.x API：
https://github.com/modelcontextprotocol/python-sdk/tree/v1.x

许可证完整文本见 LICENSE，归属声明见 NOTICE。

后续任务与验收标准见 [ROADMAP](ROADMAP.md)。
