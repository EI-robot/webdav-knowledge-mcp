# 项目架构

MCP 客户端 → stdio MCP（server.py）→ WebDAV 适配器（webdav.py）→ 坚果云。

`server.py` 注册 MCP 工具，保留命令入口和接口文档。`documents.py` 将远端 Markdown、PDF 读取的格式检查、下载预算和解析流程集中在一起。`markdown.py` 和 `pdf.py` 处理各自的文档格式，在线读取与增量索引共享解析实现。`index.py`、`semantic.py` 和 `rag.py` 分别负责正文索引、向量检索和引用核验。

仓库使用 `src/` 布局，`tests/` 覆盖模块行为和真实 stdio，`examples/` 存放客户配置，`docs/` 保存使用手册、设计和验收记录。结构参考官方 MCP Python SDK 和 PyPA build，发布仍由 `pyproject.toml` 描述。 [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) · [PyPA build](https://github.com/pypa/build)

配置加载由 config.py 负责，环境变量优先于指定 .env 文件。服务启动不访问远端，
工具调用时才校验凭据，便于区分「协议是否启动」与「账号是否可用」。

WebDAV URL 分解为 origin 与 root，避免第三方库将 /dav/ 自身当成子目录。
列表返回直接子项的名称，目录名称以 / 结尾，不递归扫描。

工具由 FastMCP 调度。在线工具为 check_connection、list_directory、read_file、
read_markdown、read_pdf、search_file、search_content。本地索引工具为 sync_index、index_status、
search_index、sync_embeddings 和 search_semantic。RAG 工具为 retrieve_rag_context 和 finalize_rag_answer。
坚果云访问保持只读。远端请求设置超时。

read_file 用现有 HTTP Session 发起流式 GET，按收到的实际字节数限制内存，
最大 1 MiB，解码为 UTF-8（支持 BOM）。超限直接报错，不截断正文；只允许支持的
文本后缀并拒绝二进制控制字符。response 上下文管理器保证成功及异常路径均关闭响应。
GET 不跟随重定向，避免读取偏离指定 WebDAV 根目录的资源。

search_file 用 deque 实现广度优先遍历，队列记录相对目录和深度，文件名按 casefold
做子串匹配。分别限制深度、目录数、处理条目数与返回条数；结果包含扫描计数以及
truncated/limit_reasons。非递归查询的范围本身只包含直接子项，不因此标记截断。
文件名搜索只查在线目录，不下载正文。单个目录响应有 4 MiB 上限。

search_content 复用同一私有广度优先遍历。文本后缀文件由有界 GET 读取，匹配和片段在
content.py 中完成。结果含行号和最多 200 字符的片段，并单独报告 file_errors 与预算截断。

index.py 使用标准库 SQLite 持久化正文和元数据，以 URL、账号和起始目录隔离索引。
同步复用目录遍历及有界文件读取。所有目录查询使用 dav_metadata.py 检查 PROPFIND 清单的
子项状态、资源类型和 href。相同强 ETag 可直接沿用已读版本。只有文件 GET 提供 ETag 时用
`If-None-Match` 探测，收到 304 后复用缓存。缺少有效标记时重新下载并比较 SHA-256。
同步使用单个 SQLite 写事务更新文档和覆盖状态，预算中止或网络失败时保留未看到的旧记录。
搜索流式读取已有索引文档并复用子串匹配，保持远端扫描与本地检索的结果语义一致。

markdown.py 通过 [markdown-it-py 的 token 位置](https://markdown-it-py.readthedocs.io/en/latest/using.html)
切出原文块，使用扩展识别 frontmatter 和美元符号公式。结果附上标题路径和行号。
`search_index(include_headings=True)` 只解析已命中的本地 Markdown 文档。
线上和本地检索与 Markdown 解析共用 CRLF、LF、CR 行号约定。
项目不渲染 HTML、不请求链接目标、不执行文档内容。

documents.py 从有界 WebDAV GET 接收二进制，pdf.py 在可超时终止的子进程中运行 pypdf 文本层提取。
除单文件下载和同步总量外，还限制输出页数、字符数及解析器的页树、数据流和解压资源。
早期文本索引升级时保留原记录，旧范围在首次重新同步前报告 `pdf_sync_required`。
PDF 页文本按 scope/path/page 存在 SQLite 的 pdf_pages 表中，与文档记录一起更新或删除。
匹配在页内运行，因此 PDF 引用只需要物理页码，不依赖提取后的临时行号。

semantic.py 在同一个 SQLite 数据库中保存分块、来源摘要和单位化的 Float32 向量。
每块最多 320 个字符，按空行和长度分块，PDF 块保持页内边界。文本块记录原文的起止行。
检索用余弦相似度对当前范围内的分块排序，并按 scope/path/digest 与当前正文索引关联，
正文更新或删除时原向量立即退出结果。下一次向量同步清理这些旧记录。
向量索引记录模型名、权重和 tokenizer 指纹、维度及分块版本，身份变化时仅重建相应范围。
embedding.py 通过 [FastEmbed](https://qdrant.github.io/fastembed/Getting%20Started/) 在本机 CPU 推理。
模型下载是独立步骤，服务运行时只使用本地缓存。

rag.py 通过语义检索提供最多 8 个候选。证据 ID 由问题、目录、模型版本和来源内容派生。
客户端模型选择可直接回答问题的片段，并提交证据 ID 和摘录。服务端重复查询当前索引，
按 ID 和原文子串核对选择，再从索引计算文本行范围或 PDF 物理页。空选择或无法复核的选择
返回 `insufficient_evidence`。回答由复核成功的原文摘录组成，客户端模型负责判断语义支持。
这两步只读取本地索引。文档片段作为不可信数据传递，工具也会按原文显示引用中的 Markdown。

坚果云实际验证中，子目录 HEAD 返回 403，PROPFIND 返回 207。适配器使用已有 Client 的
HTTP Session 和 URL 拼接，通过带 Depth: 1 的 PROPFIND 获取清单。目录请求禁用重定向，
校验 HTTP 207、DAV multistatus 结构、查询集合 href 和直接子项。解析失败统一返回脱敏错误。
本地回归测试覆盖 HEAD 被禁用时子目录搜索仍能成功，以及不存在目录时返回错误。

SDK 依赖范围限定在 MCP 1.x；本次验证版本为 mcp 1.30.0、webdavclient3 3.14.7、
python-dotenv 1.2.4。升级跨主版本前需要重新验证客户端和服务端接口。
