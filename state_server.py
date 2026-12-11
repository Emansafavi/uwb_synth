import json
import math
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Lock, Thread

STALE_AFTER_S = 1.0
_latest = {}
_lock = Lock()

PAGE = b"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>UWB ranges</title>
<style>
body { max-width: 42rem; margin: 3rem auto; padding: 0 1rem; font: 1rem system-ui; }
table { width: 100%; border-collapse: collapse; }
th, td { padding: .8rem; border-bottom: 1px solid #ccc; text-align: left; }
td { font-variant-numeric: tabular-nums; }
.stale { color: #885500; }
</style>
<h1>UWB ranges</h1>
<p id="status">Connecting...</p>
<table>
  <thead><tr><th>Anchor</th><th>Tag 0</th><th>Tag 1</th></tr></thead>
  <tbody>
    <tr><th scope="row">A (USB)</th><td id="anchor_a-0"></td><td id="anchor_a-1"></td></tr>
    <tr><th scope="row">B (Pi)</th><td id="anchor_b-0"></td><td id="anchor_b-1"></td></tr>
    <tr><th scope="row">C (Pi)</th><td id="anchor_c-0"></td><td id="anchor_c-1"></td></tr>
  </tbody>
</table>
<script>
const statusLabel = document.getElementById("status");
const cells = document.querySelectorAll("td[id]");

async function refresh() {
  try {
    const response = await fetch("/api/state", { cache: "no-store" });
    if (!response.ok) throw new Error(response.status);
    const { ranges } = await response.json();
    let fresh = 0;

    for (const cell of cells) {
      const reading = ranges[cell.id];
      cell.classList.toggle("stale", Boolean(reading && reading.stale));
      if (!reading) {
        cell.textContent = "Waiting";
      } else {
        const distance = reading.distance_m.toFixed(3) + " m";
        cell.textContent = reading.stale ? distance + " (stale)" : distance;
        if (!reading.stale) fresh += 1;
      }
    }

    statusLabel.textContent = fresh + " of " + cells.length + " ranges live";
  } catch {
    statusLabel.textContent = "Receiver disconnected";
  } finally {
    setTimeout(refresh, 250);
  }
}
refresh();
</script>
"""


def update_range(anchor, tag, seq, raw_mm, distance_m):
    if not math.isfinite(distance_m) or distance_m < 0:
        return

    with _lock:
        _latest[f"{anchor}-{tag}"] = {
            "anchor": anchor,
            "tag": tag,
            "seq": seq,
            "raw_mm": raw_mm,
            "distance_m": distance_m,
            "received_at": time.monotonic(),
        }


def snapshot():
    with _lock:
        now = time.monotonic()
        ranges = {}
        for key, reading in _latest.items():
            item = reading.copy()
            age = now - item.pop("received_at")
            item["age_s"] = round(age, 3)
            item["stale"] = age >= STALE_AFTER_S
            ranges[key] = item
    return {"ranges": ranges}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/":
            data, mime = PAGE, "text/html; charset=utf-8"
        elif self.path == "/api/state":
            data = json.dumps(snapshot()).encode("utf-8")
            mime = "application/json"
        else:
            self.send_error(404)
            return

        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *_):
        pass


def start_state_server(port=8780):
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    return server
