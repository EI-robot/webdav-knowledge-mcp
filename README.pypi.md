# WebDAV Knowledge MCP

A read-only MCP server for WebDAV document collections. Browse files, read Markdown and text-layer PDFs, maintain a local SQLite index, and retrieve evidence with file paths and text lines or PDF pages.

This independent project by Neville is licensed under Apache-2.0. It has been tested with Nutstore WebDAV using user-supplied application passwords. Nutstore identifies the compatible service.

## Installation

Use Python 3.10 or newer in a virtual environment.

```console
python -m pip install "webdav-knowledge-mcp==1.0.0"
```

Create a local dotenv file with your WebDAV server address and credentials.

```dotenv
NUTSTORE_URL=https://dav.jianguoyun.com/dav/
NUTSTORE_USERNAME=you@example.com
NUTSTORE_PASSWORD=your-app-password
```

Configure your MCP client to launch `webdav-knowledge-mcp` over stdio. Set `NUTSTORE_ENV_FILE` to the dotenv file's absolute path. Run `webdav-knowledge-smoke --registration-only` to check startup and tool discovery. Call `check_connection` in the client to verify the WebDAV configuration.

## Semantic search and answers

```console
python -m pip install "webdav-knowledge-mcp[semantic]==1.0.0"
python -m webdav_knowledge_mcp.embedding
```

The preparation command downloads a public model for local CPU inference. Run `sync_index` and `sync_embeddings` for the same directory. The client selects excerpts returned by `retrieve_rag_context`; `finalize_rag_answer` verifies each excerpt against the local index. Insufficient evidence yields an explicit status. Scanned PDF pages need OCR before indexing.

The SQLite index stores document text locally. Hosted client models may receive excerpts when they are included in the client's context.

[Usage guide](https://github.com/EI-robot/webdav-knowledge-mcp/blob/master/docs/usage.md) · [Security](https://github.com/EI-robot/webdav-knowledge-mcp/blob/master/SECURITY.md) · [License](https://github.com/EI-robot/webdav-knowledge-mcp/blob/master/LICENSE)
