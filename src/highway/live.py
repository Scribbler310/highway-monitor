"""Serves the newest picture of each camera, with boxes, from memory. Nothing is written to disk."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2
import numpy as np


class LiveView:
    def __init__(self, every: float = 0.4, width: int = 854):
        self.every, self.width = every, width
        self.jpegs: dict[str, bytes] = {}
        self.last: dict[str, float] = {}

    def offer(self, camera: str, image: np.ndarray, boxes, line=None) -> None:
        now = time.monotonic()
        if now - self.last.get(camera, 0) < self.every:
            return
        self.last[camera] = now
        h, w = image.shape[:2]
        k = self.width / w
        small = cv2.resize(image, (self.width, round(h * k)), interpolation=cv2.INTER_AREA)
        if line:
            (x1, y1), (x2, y2) = line
            sh, sw = small.shape[:2]
            cv2.line(small, (int(x1 * sw), int(y1 * sh)), (int(x2 * sw), int(y2 * sh)), (255, 210, 0), 2)
        for b in (np.asarray(boxes) * k).astype(int):
            cv2.rectangle(small, (int(b[0]), int(b[1])), (int(b[2]), int(b[3])), (120, 255, 120), 1)
        ok, buf = cv2.imencode(".jpg", small[..., ::-1], [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            self.jpegs[camera] = buf.tobytes()

    def drop_stale(self, seconds: float = 10) -> None:
        """An old picture must not pass for a live one."""
        for c, t in list(self.last.items()):
            if time.monotonic() - t > seconds:
                self.jpegs.pop(c, None)

    def serve(self, port: int) -> ThreadingHTTPServer:
        view = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = view.jpegs.get(self.path.split("?")[0].removeprefix("/live/").removesuffix(".jpg"))
                self.send_response(200 if body else 404)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Type", "image/jpeg" if body else "text/plain")
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                if body:
                    self.wfile.write(body)

            def log_message(self, *_):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server
