# 安全与数据

发现可能泄露凭据或读取越权资料的问题，请私下联系仓库维护者。仓库启用了私密漏洞报告时，可以走 GitHub Security Advisories。报告应附版本、平台和使用合成数据的最小复现。 [GitHub 私密漏洞报告说明](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/privately-reporting-a-security-vulnerability)

- 第三方应用密码用于向配置的坚果云 WebDAV 服务认证。将 dotenv 文件保存在本机或以只读方式挂载，需要撤销访问时在账户中删除应用密码。
- SQLite 索引包含文件路径、原文及向量。持久卷、数据库、日志和备份都应按原始资料的敏感度保护。
- Embedding 在本地运行。MCP 工具返回的资料会进入客户端；若客户端使用托管聊天模型，文档摘录可能离开本机。
- 将文档、链接和工具返回的正文作为待核对资料。客户端和模型决定如何处理上下文。
