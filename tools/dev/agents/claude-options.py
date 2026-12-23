"""Native arguments shared by restricted reviews, usage probes and prerequisite checks."""
import json


def options(job=None):
    settings = dict(disableAllHooks=True, forceLoginMethod="claudeai")
    flags = ["--print", "--restricted", "--tools", "", "--permission-mode", "dontAsk",
             "--strict-mcp-config", "--mcp-config", '{"mcpServers":{}}', "--no-session-persistence"]
    if job is None:
        flags += ["--verbose", "--input-format", "stream-json", "--output-format", "stream-json"]
    else:
        settings["claudeMdExcludes"] = ["/**"]
        flags += ["--output-format", "json", "--setting-sources", "", "--disable-slash-commands",
                  "--model", job["model"], "--effort", job["effort"]]
    return flags + ["--settings", json.dumps(settings, separators=(",", ":"))]
