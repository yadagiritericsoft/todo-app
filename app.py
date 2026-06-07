#!/usr/bin/env python3
"""A simple Todo app backed by SQLite, using only the Python standard library."""

import json
import sqlite3
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DB_PATH = Path(__file__).parent / "todos.db"
HOST = "127.0.0.1"
PORT = 8000


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS todos (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                title     TEXT NOT NULL,
                done      INTEGER NOT NULL DEFAULT 0,
                created   TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )


def query(sql, params=(), fetch=False):
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        cur = conn.execute(sql, params)
        if fetch:
            return [dict(r) for r in cur.fetchall()]
        return cur.lastrowid


INDEX_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Todo App</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, system-ui, sans-serif; max-width: 540px;
         margin: 40px auto; padding: 0 16px; background: #f7f7f8; color: #1a1a1a; }
  h1 { font-weight: 700; }
  form { display: flex; gap: 8px; margin-bottom: 20px; }
  input[type=text] { flex: 1; padding: 12px; border: 1px solid #ccc;
                     border-radius: 8px; font-size: 15px; }
  button { padding: 12px 18px; border: 0; border-radius: 8px; background: #2563eb;
           color: #fff; font-size: 15px; cursor: pointer; }
  button:hover { background: #1d4ed8; }
  ul { list-style: none; padding: 0; }
  li { display: flex; align-items: center; gap: 12px; background: #fff;
       padding: 12px 14px; border-radius: 8px; margin-bottom: 8px;
       box-shadow: 0 1px 2px rgba(0,0,0,.06); }
  li.done span { text-decoration: line-through; color: #9ca3af; }
  li span { flex: 1; }
  .del { background: transparent; color: #ef4444; font-size: 18px; padding: 4px 8px; }
  .del:hover { background: #fee2e2; }
  input[type=checkbox] { width: 20px; height: 20px; cursor: pointer; }
  .empty { color: #9ca3af; text-align: center; padding: 24px; }
</style>
</head>
<body>
<h1>📝 Todo</h1>
<form id="addForm">
  <input type="text" id="title" placeholder="What needs doing?" autocomplete="off" required>
  <button type="submit">Add</button>
</form>
<ul id="list"></ul>

<script>
async function api(method, path, body) {
  const opts = { method, headers: { "Content-Type": "application/json" } };
  if (body) opts.body = JSON.stringify(body);
  const res = await fetch(path, opts);
  return res.status === 204 ? null : res.json();
}

function render(todos) {
  const list = document.getElementById("list");
  list.innerHTML = "";
  if (!todos.length) {
    list.innerHTML = '<li class="empty">Nothing here yet — add a task above.</li>';
    return;
  }
  for (const t of todos) {
    const li = document.createElement("li");
    if (t.done) li.classList.add("done");
    li.innerHTML = `
      <input type="checkbox" ${t.done ? "checked" : ""}>
      <span></span>
      <button class="del" title="Delete">&times;</button>`;
    li.querySelector("span").textContent = t.title;
    li.querySelector("input").onchange = async () => {
      await api("PATCH", "/api/todos/" + t.id, { done: t.done ? 0 : 1 });
      load();
    };
    li.querySelector(".del").onclick = async () => {
      await api("DELETE", "/api/todos/" + t.id);
      load();
    };
    list.appendChild(li);
  }
}

async function load() {
  render(await api("GET", "/api/todos"));
}

document.getElementById("addForm").onsubmit = async (e) => {
  e.preventDefault();
  const input = document.getElementById("title");
  const title = input.value.trim();
  if (!title) return;
  await api("POST", "/api/todos", { title });
  input.value = "";
  load();
};

load();
</script>
</body>
</html>"""


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, payload=None):
        self.send_response(status)
        if payload is None:
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        body = json.dumps(payload).encode()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if not length:
            return {}
        return json.loads(self.rfile.read(length).decode() or "{}")

    def do_GET(self):
        if self.path == "/" or self.path == "/index.html":
            body = INDEX_HTML.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/todos":
            todos = query("SELECT * FROM todos ORDER BY done, id DESC", fetch=True)
            self._send(200, todos)
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/api/todos":
            data = self._read_json()
            title = (data.get("title") or "").strip()
            if not title:
                return self._send(400, {"error": "title required"})
            new_id = query("INSERT INTO todos (title) VALUES (?)", (title,))
            self._send(201, {"id": new_id, "title": title, "done": 0})
        else:
            self._send(404, {"error": "not found"})

    def do_PATCH(self):
        if self.path.startswith("/api/todos/"):
            todo_id = self.path.rsplit("/", 1)[-1]
            data = self._read_json()
            query("UPDATE todos SET done = ? WHERE id = ?",
                  (1 if data.get("done") else 0, todo_id))
            self._send(204)
        else:
            self._send(404, {"error": "not found"})

    def do_DELETE(self):
        if self.path.startswith("/api/todos/"):
            todo_id = self.path.rsplit("/", 1)[-1]
            query("DELETE FROM todos WHERE id = ?", (todo_id,))
            self._send(204)
        else:
            self._send(404, {"error": "not found"})

    def log_message(self, *args):
        pass  # quiet logging


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Todo app running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
