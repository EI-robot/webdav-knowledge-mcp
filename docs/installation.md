# 安装和验收

## 安装验证

需要 Python 3.10 或更高版本。在源码目录之外新建虚拟环境。以下命令适用于 Windows PowerShell。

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
| Linux 与 Windows 离线测试 | 运行全量 pytest，使用合成 WebDAV 和实际 MCP 子进程 | 待运行 |
| Python 分发 | 构建 wheel 和 sdist，执行 Twine 严格检查、SHA-256 核对及独立虚拟环境安装 | 待运行 |
| Docker | 构建镜像，检查非 root 运行、空运行数据目录和安装依赖 | 待运行 |
| 公开工件审查 | 核对代码来源、Apache-2.0、NOTICE、第三方许可与随包文件 | 待记录 |
| 正式 PyPI 安装 | 核对公开工件哈希，验证干净环境安装、命令入口和 MCP 工具发现 | 待发布 |

[发布流程](release.md) · [项目路线图](ROADMAP.md)
