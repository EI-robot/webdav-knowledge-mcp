# 贡献指南

使用 Python 3.10 或更高版本，在独立虚拟环境安装开发依赖。

```console
python -m pip install -e ".[dev]"
python -m pytest -q
```

Windows 的语义依赖启动测试需要 `.[dev,semantic]`。常规测试使用合成 WebDAV 和真实 stdio 客户端。工具修改应复用现有接口、预算和错误语义，新的行为用可重现的合成样例验证。

提交你有权以项目 Apache-2.0 许可发布的内容，注明引用的源代码、文档或素材及其许可。使用脱敏的运行记录和仿真的账号配置。 [架构](docs/architecture.md) · [安全报告](SECURITY.md) · [许可证](LICENSE)
