"""Optional Fusion client for 127.0.0.1 only. Default operation reads status."""

import argparse
import http.client
import json
from pathlib import Path


class Fusion:
    def __init__(self, port):
        if not 1 <= port <= 65535:
            raise ValueError("Expected the port of an explicitly enabled loopback MCP server")
        self.port = port
        self.seq = 0
        self.headers = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        init = self.rpc(
            "initialize",
            dict(
                protocolVersion="2025-06-18",
                capabilities={},
                clientInfo=dict(name="fdm-local", version="1.0"),
            ),
        )
        self.headers["MCP-Protocol-Version"] = init["protocolVersion"]
        self.rpc("notifications/initialized", {}, notify=True)
        self.tools = set()
        r = self.rpc("tools/list", {})
        while True:
            self.tools.update(t["name"] for t in r["tools"])
            if not r.get("nextCursor"):
                break
            r = self.rpc("tools/list", dict(cursor=r["nextCursor"]))

    def rpc(self, method, params, notify=False):
        self.seq += 1
        body = dict(jsonrpc="2.0", method=method, params=params)
        if not notify:
            body["id"] = self.seq
        conn = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=90 if method == "tools/call" else 5
        )
        try:
            conn.request("POST", "/mcp", json.dumps(body), self.headers)
            response = conn.getresponse()
            if response.status not in (200, 202, 204):
                raise RuntimeError(f"HTTP {response.status} in {method}")
            if response.getheader("Mcp-Session-Id"):
                self.headers["Mcp-Session-Id"] = response.getheader("Mcp-Session-Id")
            if notify:
                return
            if "text/event-stream" in response.getheader("Content-Type", ""):
                for line in response:
                    if line.startswith(b"data:"):
                        reply = json.loads(line[5:])
                        if reply.get("id") == self.seq:
                            break
                else:
                    raise RuntimeError("Stream ended without a response")
            else:
                reply = json.load(response)
            if reply.get("id") != self.seq or "error" in reply:
                raise RuntimeError(reply.get("error", "Unexpected response"))
            return reply["result"]
        finally:
            conn.close()

    def call(self, name, **args):
        if name not in self.tools:
            raise ValueError("Unavailable MCP tool " + name)
        result = self.rpc("tools/call", dict(name=name, arguments=args))
        raw = next((v["text"] for v in result.get("content", []) if v["type"] == "text"), "")
        if result.get("isError"):
            raise RuntimeError(raw[:2000])
        answer = result.get("structuredContent") or json.loads(raw)
        if answer.get("success") is False or answer.get("error"):
            raise RuntimeError(str(answer)[:2000])
        return answer

    def status(self):
        read = "fusion_mcp_read"
        info = self.call(read, queryType="licensing")
        command = self.call(read, queryType="activeCommand")
        docs = self.call(read, queryType="document", operation="open").get("results", [])
        active = [d for d in docs if d.get("isActive")]
        doc = active[0] if len(active) == 1 else {}
        return dict(
            license=info.get("licenseTypeSummary"),
            education=info.get("summary", {}).get("isStudent"),
            active=doc.get("name"),
            modified=doc.get("isModified"),
            unique_name=bool(doc) and sum(d.get("name") == doc.get("name") for d in docs) == 1,
            command=command.get("commandId"),
            idle=command.get("isDefaultCommand") is True,
            scripts="fusion_mcp_execute" in self.tools,
        )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, required=True)
    p.add_argument("--script", type=Path, help="Reviewed local Fusion Python script")
    p.add_argument("--document", dest="documento", help="Exact active document name")
    p.add_argument("--edit", dest="editar", action="store_true", help="Allow edits in this operation")
    a = p.parse_args()
    if bool(a.script) != bool(a.documento) or a.editar and not a.script:
        p.error("Provide --script and --document together")
    client = Fusion(a.port)
    status = client.status()
    print(json.dumps(status, ensure_ascii=False))
    if not a.script:
        return
    if a.documento != status["active"] or not status["unique_name"]:
        raise ValueError("Script withheld. Active document mismatch or ambiguous name.")
    if a.editar and not status["idle"]:
        raise ValueError("Script withheld. Another command is running in Fusion.")
    src = a.script.read_text(encoding="utf-8-sig")
    compile(src, str(a.script), "exec")
    response = client.call(
        "fusion_mcp_execute",
        featureType="script",
        object=dict(language="python", readOnly=not a.editar, script=src),
    )
    print(response["message"])


if __name__ == "__main__":
    try:
        main()
    except ConnectionRefusedError:
        raise SystemExit("Check Fusion, its local MCP server and the configured port.")
    except (TimeoutError, http.client.HTTPException, ConnectionResetError) as exc:
        raise SystemExit(f"Uncertain result ({exc}). Inspect the model before retrying.")
