# 安装和验收

## 安装验证

需要 Python 3.10 或更高版本。在源码目录之外新建虚拟环境。以下命令适用于 Windows PowerShell。

在 PyPI 首发完成前，可以从 [GitHub Release](https://github.com/EI-robot/webdav-knowledge-mcp/releases/tag/v1.0.0) 下载 wheel，核对 SHA-256 后用 `python -m pip install <下载的 wheel 路径>` 安装。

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
| 正式 PyPI 安装 | 核对公开工件哈希，验证干净环境安装、命令入口和 MCP 工具发现 | 待完成 PyPI 发布授权 |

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

正式 PyPI 首发通过了标签和工件来源校验。上传作业在交换 OIDC 凭据时返回 `invalid-publisher`。正式索引的版本接口返回 404，从独立 Python 3.13 虚拟环境执行版本固定的 pip 安装时，索引没有返回可用分发。待账户级 Pending Trusted Publisher 匹配后重新发布并验收。[PyPI 首发运行 46264303289](https://github.com/EI-robot/webdav-knowledge-mcp/actions/runs/46264303289) · [PyPI 新项目授权说明](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)

第 2 次尝试复用了同一个发布标签和 CI 工件，上传时仍收到 `invalid-publisher`。此时正式索引的 `1.0.0` 接口仍返回 404。查看已登录 PyPI 账户的「自动发布」页，待定发布者列表为空。需在此处保存新项目的 GitHub 待定发布者。[第 2 次上传日志](https://github.com/EI-robot/webdav-knowledge-mcp/actions/runs/46264303289/job/141355064170)

[发布流程](release.md) · [项目路线图](ROADMAP.md)
