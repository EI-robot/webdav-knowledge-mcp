# 开源许可与发布边界

项目源码使用 Apache-2.0。能够授权的原创代码可按该许可分发，分发时附上许可文本和适用归属声明。版权归属仍取决于代码来源和作者的授权。含雇主、客户、共同作者或第三方代码时，需要先核对相应权利。GitHub 仓库权限和 PyPI 上传权限分别核验。 [Apache-2.0 条文](https://www.apache.org/licenses/LICENSE-2.0.html)

| 范围 | 发布处理 |
| --- | --- |
| 原创源码、合成测试资料 | 保留 `LICENSE`、`NOTICE`。第三方代码的许可与归属单独核对。公开仓库能读到代码的事实本身不授予复制或再许可权 |
| Python 依赖 | wheel 和 sdist 声明依赖，pip 分别安装依赖工件，依赖作者原有许可继续有效。`NOTICE` 列出直接运行依赖及可选推理库 |
| Docker 镜像 | 镜像含 Python、Debian 软件包和传递依赖。公开分发镜像前按镜像摘要核对这些包的许可、归属和适用源代码义务。CI 构建的镜像用于验收 |
| Embedding | BAAI 模型及 Qdrant ONNX 版公开标注 MIT。权重在模型准备阶段单独获取，存入本机或挂载卷 |
| 商标与坚果云条款 | 用产品名说明兼容性，使用用户授权的 WebDAV 和第三方应用密码，遵守服务使用规则及请求配额。避免官方背书表述和品牌图样 |
| 个人资料 | 核对将公开的包、样例、日志和 Git 历史，排除凭据、真实文件、索引和私人路径。使用托管模型前按资料性质确认可共享范围 |

本项目文档中的第三方依赖说明基于构建环境的包元数据，依赖升级后应核对实际版本随附的许可。 [BAAI 模型卡](https://huggingface.co/BAAI/bge-small-zh-v1.5) · [Qdrant ONNX 模型卡](https://huggingface.co/Qdrant/bge-small-zh-v1.5) · [坚果云服务条款](https://help.jianguoyun.com/?page_id=490) · [WebDAV 授权与频率说明](https://help.jianguoyun.com/?p=2064)

PyPI 工件能被公众下载。公开 GitHub 仓库会额外公开其历史和协作记录，应单独检查和决定公开范围。 [PyPI 分发说明](https://docs.pypi.org/publishing/troubleshooting/#can-i-publish-private-packages-to-pypi)

公开发行包含本项目有权授权的源码、合成测试资料和使用文档。测试 PDF 在测试运行时生成。发布前检查代码来源、工件清单和许可文件，并复核包内是否包含私有数据。[安装和验收](https://github.com/EI-robot/webdav-knowledge-mcp/blob/master/docs/installation.md)
