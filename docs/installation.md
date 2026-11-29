# 安装和验收

## 安装验证

需要 Python 3.10 或更高版本。在源码目录之外新建虚拟环境。以下命令适用于 Windows PowerShell。

也可以从 [GitHub Release](https://github.com/EI-robot/webdav-knowledge-mcp/releases/tag/v1.0.0) 下载 wheel，核对 SHA-256 后用 `python -m pip install <下载的 wheel 路径>` 安装。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip --isolated install --index-url https://pypi.org/simple "webdav-knowledge-mcp==1.0.0"
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\webdav-knowledge-smoke.exe --registration-only
```

macOS 和 Linux 使用 `.venv/bin/python` 与 `.venv/bin/webdav-knowledge-smoke`。启动测试验证 MCP 握手和工具注册。要验证账户连接，在客户端设置 `NUTSTORE_ENV_FILE` 后调用 `check_connection`。[配置说明](../README.md#配置客户端)

## 1.0.0 首发验收

| 验收项 | 验收方法 | 状态 |
| --- | --- | --- |
| Linux 与 Windows 离线测试 | 运行全量 pytest，使用合成 WebDAV 和实际 MCP 子进程 | Windows 115 项通过。Ubuntu 114 项通过，跳过 1 项 Windows 专项 |
| Python 分发 | 构建 wheel 和 sdist，执行 Twine 严格检查、SHA-256 核对及独立虚拟环境安装 | 通过。安装后的 MCP 发现 14 个工具 |
| Docker | 构建镜像，检查非 root 运行、空运行数据目录和安装依赖 | 通过 |
| 公开工件审查 | 核对代码来源、Apache-2.0、NOTICE、第三方许可与随包文件 | 通过下述核对 |
| 正式 PyPI 安装 | 核对公开工件哈希，验证干净环境安装、命令入口和 MCP 工具发现 | 通过。Windows Python 3.13.13，发现 14 个工具 |

首次公开源码提交为 `e5a1a1c98f4c970ea69f0a5e3e4d7d11b8b13371`。CI 的四个作业已通过，工件来自同一次运行。
[GitHub Actions 运行 46263965362](https://github.com/EI-robot/webdav-knowledge-mcp/actions/runs/46263965362)

公开快照从本项目既有实现整理而来。逐文件比对了 14 个模块的修改，核对了包名迁移和独立的工具注册命令。对曾撞名的第三方项目的已发布源码做了连续代码行比对，比较范围内未发现大段直接复制。发布工件的 14 个实现模块与公开提交一致。

wheel 和 sdist 均含 Apache-2.0 `LICENSE` 与 `NOTICE`，依赖由 pip 分开安装。审核了归属声明、直接依赖的许可元数据和分发清单。清单未发现应用密码、私人路径、文档索引、模型权重或第三方品牌图形。[许可与发布边界](open_source.md)

| CI 工件 | SHA-256 |
| --- | --- |
| `webdav_knowledge_mcp-1.0.0-py3-none-any.whl` | `5ab5981085e96df5ede5a6ce0ffd6f83b4c84926ce0edd96228c18a9c48de258` |
| `webdav_knowledge_mcp-1.0.0.tar.gz` | `fb3ed2752acecda3bffeeedc2a1975188320f9258d37da3ac9f3c8045d56d322` |

公开 GitHub Release 已附上两个分发包和 `SHA256SUMS`。GitHub 返回的附件摘要与 CI SHA-256 一致。[GitHub Release v1.0.0](https://github.com/EI-robot/webdav-knowledge-mcp/releases/tag/v1.0.0)

在仓库外的全新 Windows Python 3.13 虚拟环境安装 CI wheel。`pip check`、安装版本和模块路径检查通过。运行 `webdav-knowledge-smoke --registration-only` 完成 MCP 握手和 14 个工具的发现。

前两次上传在交换 OIDC 凭据时返回 `invalid-publisher`，当时正式索引的 `1.0.0` 接口返回 404。确认账户的待定发布者列表为空后，维护者保存了新项目的 GitHub 待定发布者。第 3 次运行复用同一标签和 CI 工件，发布成功。[第 2 次上传日志](https://github.com/EI-robot/webdav-knowledge-mcp/actions/runs/46264303289/job/141355064170) · [成功的上传作业](https://github.com/EI-robot/webdav-knowledge-mcp/actions/runs/46264303289/job/141361693803)

2026-11-29 从正式 PyPI 读取 `1.0.0` 的两个分发文件，公开 SHA-256 均与上表的 CI 结果一致。包元数据报告 `Apache-2.0`。[PyPI 1.0.0](https://pypi.org/project/webdav-knowledge-mcp/1.0.0/)

在仓库外新建 Windows Python 3.13.13 虚拟环境，安装前只有 pip。通过 `https://pypi.org/simple` 安装 `webdav-knowledge-mcp==1.0.0`。pip 报告确认实际使用了 `files.pythonhosted.org` 的 wheel，下载 SHA-256 与 CI 一致。`pip check`、版本、虚拟环境内模块路径和命令入口检查均通过。`webdav-knowledge-smoke --registration-only` 完成 stdio 握手并发现全部 14 个 MCP 工具。该检查仅做工具发现，无需提供 WebDAV 凭据。

[发布流程](release.md) · [项目路线图](ROADMAP.md)
