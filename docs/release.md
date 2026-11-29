# 发布流程

WebDAV Knowledge MCP 使用 `EI-robot/webdav-knowledge-mcp` 的 `master` 和 Apache-2.0。Python 分发名和 MCP 命令均为 `webdav-knowledge-mcp`。

1. 核对 `pyproject.toml` 的版本、变更记录和包内许可。运行该提交的 GitHub Actions CI。
2. 从通过的 CI 下载 wheel、sdist 和 `SHA256SUMS`。核对提交、分发名、版本、许可和包内文件。
3. 给该 CI 提交加 `v<版本>` 标签，在 GitHub Release 上传这批工件和校验值。
4. 首次发布在正式 PyPI 的账户级 Publishing 页面创建 Pending Trusted Publisher，填写项目 `webdav-knowledge-mcp`、Owner `EI-robot`、Repository `webdav-knowledge-mcp`、Workflow `publish.yml` 和 Environment `pypi`。[PyPI 配置说明](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
5. 在该标签启动 `publish.yml`，传入成功的 `master` CI 运行编号。工作流会核对标签、来源提交和工件校验值。
6. 从正式 PyPI 在干净环境安装。核对两个分发的 SHA-256，并记录依赖、命令和 MCP 工具发现结果。

[变更记录](../CHANGELOG.md) · [许可和发布边界](open_source.md) · [验收记录](installation.md)

本地预检需要 Python 3.11+ 及 `build`、`twine`。

```console
python -m build
python -m twine check --strict dist/*.whl dist/*.tar.gz
python scripts/verify_dists.py
```
