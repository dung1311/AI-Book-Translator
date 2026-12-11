"""OpenAI-compatible chat completions stub for failure drills.

The behaviour of each request is read from the file ``/stub/mode``: ``ok`` echoes every
item prefixed with ``[vi]``, ``garbage`` replies with text before the first item line,
``notags`` drops the placeholder tags, and ``429`` answers HTTP 429 with
``Retry-After: 10``. ``GET`` lists one model, ``drill-model``.
"""

import json
import re
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ITEM = re.compile(r"^@@ (\S+)\s*$", re.M)


def mode() -> str:
    with open("/stub/mode") as f:
        return f.read().strip()


def items(user: str) -> list[tuple[str, str]]:
    body = user.split("Items to translate:", 1)[-1]
    marks = list(ITEM.finditer(body))
    out = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(body)
        out.append((m.group(1), body[m.end() : end].strip()))
    return out


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, payload, headers=None):
        data = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send(200, {"object": "list", "data": [{"id": "drill-model", "object": "model"}]})

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers["content-length"])))
        user = req["messages"][-1]["content"]
        found = items(user)
        m = mode()
        print(time.strftime("%H:%M:%S"), m, len(found), "items", flush=True)
        if m == "429":
            return self.send(
                429,
                {"error": {"message": "Rate limit reached", "type": "rate_limit"}},
                {"retry-after": "10"},
            )
        if m == "garbage":
            text = "Sure! Here is the translation you asked for:\n" + "\n".join(t for _, t in found)
        elif m == "notags":
            text = "\n".join(
                f"@@ {i}\n{re.sub(r'</?[a-z]+[0-9]+/?>', '', t)} (vi)" for i, t in found
            )
        else:
            text = "\n".join(f"@@ {i}\n[vi] {t}" for i, t in found)
        self.send(
            200,
            {
                "id": "x",
                "object": "chat.completion",
                "model": req["model"],
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": text},
                    }
                ],
                "usage": {"prompt_tokens": len(user) // 4, "completion_tokens": len(text) // 4},
            },
        )


ThreadingHTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
