# ROADMAP

WebDAV Knowledge MCP 通过 MCP 提供 WebDAV 文档的只读访问和带证据的问答。

## 1.0.0

- [x] 浏览目录、按名称查找、读取 UTF-8 文件和 Markdown 结构。
- [x] 读取 PDF 文本层，保留物理页码。正文检索返回路径、行号或页码和命中片段。
- [x] 通过 SQLite 增量索引文档，由目录状态与内容标记决定复用、更新或清理。
- [x] 可选的本机 Embedding 与语义检索。RAG 工具核对摘录及位置，证据不足时返回相应状态。
- [x] 采用独立的 `webdav-knowledge-mcp` 名称，更新打包入口、安装示例和 README。
- [x] 在 GitHub Actions 验收 Linux、Windows、Python 分发与 Docker。
- [x] 复核发布工件的代码来源、内容、许可和校验值。
- [x] 发布公开源码及 GitHub Release，校验附件与 CI 工件一致。
- [x] 通过 Trusted Publishing 发布到正式 PyPI，核对两个分发包的 SHA-256，并从正式索引验收干净安装和 14 个 MCP 工具发现。[PyPI 1.0.0](https://pypi.org/project/webdav-knowledge-mcp/1.0.0/)

[实际验收结果](installation.md#100-首发验收)

## 后续

- 为扫描版 PDF 提供可选 OCR。
- 用跨多个 WebDAV 服务的大型文档集验证索引耗时、检索精度和资源上限。
- 补充更多 MCP 客户端的安装与兼容性记录。
