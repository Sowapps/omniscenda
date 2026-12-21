# V1 local agent reads

Run the MCP server with Python 3 on the same host as a V1 instance. Use the application directory with its existing PHP console dependencies and give the client an explicit instance path.

```sh
python3 -B bin/v1_mcp.py --home /absolute/path/to/instance
```

In the client's stdio configuration, use the Python interpreter as the command and pass the server script and instance path as arguments. Use an absolute script path if the client's working directory differs from the application directory.

The server inherits `OS_READER_MODE`. Unset it or use `public` for anonymous reading. For a restricted instance set the same mode as the V1 reader and give the client the path of a console-compatible key file issued to the intended reader.

```sh
OS_READER_MODE=restricted python3 -B bin/v1_mcp.py \
  --home /absolute/path/to/instance --key-file /absolute/path/to/reader.key
```

The V1 console reads and validates the file. The key stays out of process arguments and MCP messages. In restricted mode the console checks the operation and domain for the authenticated reader on each call. Successful reads use the same visible projection, including citation and quotation rules. The console retains its usual audit behavior for restricted reads.

| MCP tool | V1 command | Example arguments |
| --- | --- | --- |
| `knowledge_search` | R01 · `knowledge:search` | `{"q":"cinq disques","lang":"fr","limit":10}` |
| `knowledge_show` | R02 · `knowledge:show` | `{"id":"selma","maxDepth":1}` |
| `citation_show` | R03 · `citation:show` | `{"id":"selma:2:s1"}` |

Use the snapshot from search and a `citationId` from the subject response to follow the same selection. Use the cursor from search with the same search parameters. See [V1 reader and reuse](reader.md) for the reading contract.

## Transport

The server accepts MCP version `2025-06-18` over standard input and output. Send one UTF-8 JSON-RPC 2.0 message per line. Send `initialize`, read the selected protocol version, then send `notifications/initialized` before using `tools/list` or `tools/call`. Tool discovery supplies an argument schema for each command. A successful tool call returns the console's JSON in a text content block. A console failure returns a safe text diagnostic with `isError` set. Malformed requests and unknown methods return JSON-RPC errors.

The server handles one request at a time. Each input frame is limited to 16 KiB including its newline. An oversized or unterminated frame ends the session. Tool arguments are limited to 4 KiB and the console response to 4 MiB. A console call times out after 30 seconds. Close standard input to end the session.

## Local replay

From the application directory, run the end-to-end replay with the existing V1 dependencies.

```sh
python3 -B tests/v1-mcp.py
```

The replay creates a disposable synthetic catalogue. It exercises negotiation and discovery, checks the three results against the console, and verifies anonymous access, denial without a key in restricted mode, access with a private key file, rejection of invalid key files and exit at EOF.

For a `knowledge_search` result carrying `pageOnly: true`, use the supplied wiki URL, including its locale and anchor. A generated year can be a page without a corresponding subject record. Follow the subject and citation operations only for results that identify such a record. Retain the snapshot while paging.
