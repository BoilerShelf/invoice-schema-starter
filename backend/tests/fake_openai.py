"""A small local server that answers like OpenAI, so the real libraries raise their real errors."""

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeOpenAI:
    """Change `content`, `refusal`, `finish_reason`, `status` or `delay` to choose the reply."""

    def __init__(self) -> None:
        self.content = ""
        self.refusal: str | None = None
        self.finish_reason = "stop"
        self.status = 200
        self.delay = 0.0
        self.requests: list[dict] = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args) -> None:
                pass

            def do_POST(self) -> None:
                request = json.loads(self.rfile.read(int(self.headers["content-length"])))
                fake.requests.append(request)
                time.sleep(fake.delay)
                reply = json.dumps(fake._reply(request)).encode()
                self.send_response(fake.status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(reply)))
                self.send_header("x-should-retry", "false")
                self.end_headers()
                self.wfile.write(reply)

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}/v1"
        threading.Thread(target=self._server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()

    def _reply(self, request: dict) -> dict:
        if self.status != 200:
            return {"error": {"message": "provider secret detail", "type": "x", "code": "x"}}
        message: dict = {"role": "assistant", "content": self.content}
        if self.refusal:
            message = {"role": "assistant", "content": None, "refusal": self.refusal}
        elif "tools" in request:  # LlamaIndex asks for a tool call, not a JSON reply
            function = {"name": request["tools"][0]["function"]["name"], "arguments": self.content}
            call = {"id": "call_1", "type": "function", "function": function}
            message = {"role": "assistant", "content": None, "tool_calls": [call]}
        return {
            "id": "chatcmpl-1",
            "object": "chat.completion",
            "created": 0,
            "model": request["model"],
            "choices": [{"index": 0, "finish_reason": self.finish_reason, "message": message}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
        }
