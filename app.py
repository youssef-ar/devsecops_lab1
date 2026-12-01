from flask import Flask, request, render_template_string
from flask_wtf.csrf import CSRFProtect
import os
import secrets
import sqlite3
import subprocess

app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
CSRFProtect(app)

DATABASE = os.getenv("DATABASE_PATH", os.path.join(os.path.dirname(__file__), "data", "app.db"))

# Fixed allow-list: the client picks a key, never a command line.
DIAGNOSTIC_COMMANDS = {
    "date": ["date"],
    "uptime": ["uptime"],
    "hostname": ["hostname"],
}


def init_db():
    os.makedirs(os.path.dirname(DATABASE), exist_ok=True)
    connection = sqlite3.connect(DATABASE)
    connection.execute("CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, name TEXT)")
    connection.executemany(
        "INSERT OR IGNORE INTO users (id, name) VALUES (?, ?)",
        [(1, "Alice"), (2, "Bob")],
    )
    connection.commit()
    connection.close()


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/")
def index():
    return "<h1>DevSecOps TP 2</h1><p>Use /users?name=Alice or /health.</p>"


@app.route("/health")
def health():
    return {"status": "ok"}


@app.route("/users")
def users():
    name = request.args.get("name", "")
    connection = sqlite3.connect(DATABASE)
    try:
        rows = connection.execute("SELECT id, name FROM users WHERE name = ?", (name,)).fetchall()
    finally:
        connection.close()

    # `name` is passed as a template variable, so Jinja autoescaping applies.
    template = (
        "<h2>Results for {{ name }}</h2>"
        "<ul>{% for row in rows %}<li>{{ row[1] }}</li>{% endfor %}</ul>"
    )
    return render_template_string(template, name=name, rows=rows)


@app.route("/diagnostics")
def diagnostics():
    key = request.args.get("command", "date")
    command = DIAGNOSTIC_COMMANDS.get(key)
    if command is None:
        return {"error": "unknown diagnostic", "allowed": sorted(DIAGNOSTIC_COMMANDS)}, 400
    output = subprocess.check_output(command, text=True)  # nosec B603
    return {"output": output}


# INTENTIONAL VULNERABILITIES (TP2 demo: the pipeline must fail on this PR)
@app.route("/search")
def search():
    name = request.args.get("name", "")
    connection = sqlite3.connect(DATABASE)
    rows = connection.execute("SELECT id, name FROM users WHERE name = '%s'" % name).fetchall()
    return "<h2>Results for %s</h2>%s" % (name, rows)


@app.route("/run")
def run():
    return subprocess.check_output(request.args.get("cmd", "date"), shell=True, text=True)


init_db()

if __name__ == "__main__":
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=5000, debug=False)
