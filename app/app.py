"""Simple Notes web application (Flask + MySQL) used for the CI/CD assignment."""
import os
import time

import pymysql
from flask import Flask, jsonify, redirect, render_template, request, url_for

app = Flask(__name__)

DB_CONFIG = {
    "host": os.environ.get("DB_HOST", "localhost"),
    "port": int(os.environ.get("DB_PORT", "3306")),
    "user": os.environ.get("DB_USER", "notes"),
    "password": os.environ.get("DB_PASSWORD", "notespass"),
    "database": os.environ.get("DB_NAME", "notesdb"),
    "cursorclass": pymysql.cursors.DictCursor,
    "autocommit": True,
}


def get_connection():
    """Open a new connection to the MySQL database container."""
    return pymysql.connect(**DB_CONFIG)


def init_db(retries=30, delay=2):
    """Create the notes table, retrying while the DB container starts up."""
    for attempt in range(1, retries + 1):
        try:
            conn = get_connection()
            with conn.cursor() as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS notes (
                        id INT AUTO_INCREMENT PRIMARY KEY,
                        content VARCHAR(255) NOT NULL,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                    """
                )
            conn.close()
            print("Database ready.", flush=True)
            return
        except pymysql.MySQLError as exc:
            print(f"DB not ready (attempt {attempt}/{retries}): {exc}", flush=True)
            time.sleep(delay)
    raise RuntimeError("Could not connect to the database.")


@app.route("/")
def index():
    conn = get_connection()
    with conn.cursor() as cur:
        cur.execute("SELECT id, content, created_at FROM notes ORDER BY id DESC")
        notes = cur.fetchall()
    conn.close()
    return render_template("index.html", notes=notes)


@app.route("/add", methods=["POST"])
def add_note():
    content = request.form.get("content", "").strip()
    if content:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("INSERT INTO notes (content) VALUES (%s)", (content,))
        conn.close()
    return redirect(url_for("index"))


@app.route("/health")
def health():
    """Health check that also proves the app can talk to the database."""
    try:
        conn = get_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1")
        conn.close()
        return jsonify(status="ok", database="connected")
    except pymysql.MySQLError as exc:
        return jsonify(status="error", database=str(exc)), 500


if os.environ.get("SKIP_DB_INIT") != "1":
    init_db()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)
