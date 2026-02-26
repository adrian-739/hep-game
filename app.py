#!/usr/bin/env python3
import json
import sqlite3
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DB_PATH = Path("hep_game.db")
STATIC_DIR = Path("static")


def now_iso() -> str:
    return datetime.utcnow().isoformat(timespec="seconds") + "Z"


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    cur.executescript(
        """
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS cases (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            specialty TEXT NOT NULL,
            difficulty TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'draft',
            learning_objectives TEXT NOT NULL,
            source TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS case_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            version INTEGER NOT NULL,
            status TEXT NOT NULL,
            notes TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );

        CREATE TABLE IF NOT EXISTS history_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            prompt TEXT NOT NULL,
            response TEXT NOT NULL,
            clue_tag TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );

        CREATE TABLE IF NOT EXISTS exam_findings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            finding TEXT NOT NULL,
            severity TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );

        CREATE TABLE IF NOT EXISTS diagnoses (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            diagnosis TEXT NOT NULL,
            is_primary INTEGER NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );

        CREATE TABLE IF NOT EXISTS scoring_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            criterion TEXT NOT NULL,
            points INTEGER NOT NULL,
            reason TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );

        CREATE TABLE IF NOT EXISTS case_tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            tag TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );

        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            case_id INTEGER NOT NULL,
            reviewer TEXT NOT NULL,
            decision TEXT NOT NULL,
            comment TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );

        CREATE TABLE IF NOT EXISTS telemetry_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            learner_id TEXT NOT NULL,
            case_id INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            detail TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(case_id) REFERENCES cases(id)
        );
        """
    )
    conn.commit()
    conn.close()


def seed_db() -> None:
    conn = get_conn()
    cur = conn.cursor()
    existing = cur.execute("SELECT COUNT(*) AS c FROM cases").fetchone()["c"]
    if existing:
        conn.close()
        return

    cases = [
        (
            "Acute chest pain in middle-aged smoker",
            "Cardiology",
            "medium",
            "published",
            "Differentiate ACS vs non-cardiac pain; early safety checks",
            "Curated de-identified teaching case",
            now_iso(),
        ),
        (
            "Progressive jaundice and weight loss",
            "Hepatology",
            "hard",
            "published",
            "Recognize red flags and stepwise workup",
            "Curated de-identified teaching case",
            now_iso(),
        ),
    ]
    cur.executemany(
        """INSERT INTO cases(title, specialty, difficulty, status, learning_objectives, source, created_at)
           VALUES(?,?,?,?,?,?,?)""",
        cases,
    )

    for case_id in (1, 2):
        cur.execute(
            "INSERT INTO case_versions(case_id, version, status, notes, created_at) VALUES(?,?,?,?,?)",
            (case_id, 1, "published", "Initial reviewed version", now_iso()),
        )

    cur.executemany(
        "INSERT INTO history_items(case_id, prompt, response, clue_tag) VALUES(?,?,?,?)",
        [
            (1, "Pain onset?", "Started 45 minutes ago while climbing stairs.", "red_flag"),
            (1, "Radiation?", "Radiates to left arm.", "key_clue"),
            (2, "Duration?", "Jaundice for 3 weeks.", "timeline"),
            (2, "Associated symptoms?", "Unintentional 7kg weight loss.", "red_flag"),
        ],
    )

    cur.executemany(
        "INSERT INTO exam_findings(case_id, finding, severity) VALUES(?,?,?)",
        [
            (1, "Diaphoretic appearance", "high"),
            (1, "BP 160/90", "moderate"),
            (2, "Scleral icterus", "high"),
            (2, "Palpable gallbladder", "high"),
        ],
    )

    cur.executemany(
        "INSERT INTO diagnoses(case_id, diagnosis, is_primary) VALUES(?,?,?)",
        [
            (1, "NSTEMI", 1),
            (1, "GERD", 0),
            (2, "Obstructive jaundice due to pancreatic head mass", 1),
            (2, "Viral hepatitis", 0),
        ],
    )

    cur.executemany(
        "INSERT INTO scoring_rules(case_id, criterion, points, reason) VALUES(?,?,?,?)",
        [
            (1, "Early ECG requested", 30, "Time-critical ACS recognition"),
            (1, "Aspirin initiated", 20, "Guideline-concordant initial treatment"),
            (1, "Unsafe discharge plan", -40, "Major safety violation"),
            (2, "Ordered LFT + bilirubin", 20, "Appropriate first-line workup"),
            (2, "Requested urgent imaging", 30, "Accelerates critical diagnosis"),
        ],
    )

    cur.executemany(
        "INSERT INTO case_tags(case_id, tag) VALUES(?,?)",
        [
            (1, "chest_pain"),
            (1, "emergency"),
            (1, "cardiology"),
            (2, "jaundice"),
            (2, "oncology"),
            (2, "hepatology"),
        ],
    )

    conn.commit()
    conn.close()


def rows_to_dict(rows):
    return [dict(r) for r in rows]


class Handler(BaseHTTPRequestHandler):
    def _json(self, payload, code=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        return json.loads(raw.decode("utf-8"))

    def _serve_static(self, path: str):
        if path == "/":
            path = "/index.html"
        file_path = (STATIC_DIR / path.lstrip("/")).resolve()
        if not str(file_path).startswith(str(STATIC_DIR.resolve())) or not file_path.exists():
            self.send_error(404, "Not Found")
            return
        content = file_path.read_bytes()
        ctype = "text/html" if file_path.suffix == ".html" else "text/plain"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path.startswith("/api/cases"):
            conn = get_conn()
            cur = conn.cursor()
            if path == "/api/cases":
                status = qs.get("status", ["published"])[0]
                rows = cur.execute(
                    "SELECT id,title,specialty,difficulty,status FROM cases WHERE status=? ORDER BY id",
                    (status,),
                ).fetchall()
                conn.close()
                return self._json(rows_to_dict(rows))

            try:
                case_id = int(path.split("/")[-1])
            except ValueError:
                conn.close()
                return self._json({"error": "Invalid case id"}, 400)

            case = cur.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
            if not case:
                conn.close()
                return self._json({"error": "Case not found"}, 404)
            payload = dict(case)
            payload["history_items"] = rows_to_dict(cur.execute("SELECT prompt,response,clue_tag FROM history_items WHERE case_id=?", (case_id,)).fetchall())
            payload["exam_findings"] = rows_to_dict(cur.execute("SELECT finding,severity FROM exam_findings WHERE case_id=?", (case_id,)).fetchall())
            payload["diagnoses"] = rows_to_dict(cur.execute("SELECT diagnosis,is_primary FROM diagnoses WHERE case_id=?", (case_id,)).fetchall())
            conn.close()
            return self._json(payload)

        if path.startswith("/api/similar/"):
            case_id = int(path.split("/")[-1])
            conn = get_conn()
            cur = conn.cursor()
            tags = [r["tag"] for r in cur.execute("SELECT tag FROM case_tags WHERE case_id=?", (case_id,)).fetchall()]
            if not tags:
                conn.close()
                return self._json([])
            placeholders = ",".join(["?"] * len(tags))
            rows = cur.execute(
                f"""
                SELECT c.id, c.title, COUNT(*) AS overlap
                FROM case_tags ct
                JOIN cases c ON c.id = ct.case_id
                WHERE ct.tag IN ({placeholders}) AND c.id != ?
                GROUP BY c.id, c.title
                ORDER BY overlap DESC, c.id
                """,
                (*tags, case_id),
            ).fetchall()
            conn.close()
            return self._json(rows_to_dict(rows))

        if path.startswith("/api/recommendations/"):
            learner_id = path.split("/")[-1]
            conn = get_conn()
            cur = conn.cursor()
            weak_area = cur.execute(
                """
                SELECT detail AS tag, COUNT(*) AS misses
                FROM telemetry_events
                WHERE learner_id=? AND event_type='missed_clue'
                GROUP BY detail
                ORDER BY misses DESC
                LIMIT 1
                """,
                (learner_id,),
            ).fetchone()
            if not weak_area:
                conn.close()
                return self._json({"learner_id": learner_id, "recommended": []})
            rows = cur.execute(
                """
                SELECT c.id, c.title, c.specialty
                FROM case_tags ct JOIN cases c ON c.id=ct.case_id
                WHERE ct.tag=? AND c.status='published'
                """,
                (weak_area["tag"],),
            ).fetchall()
            conn.close()
            return self._json({"learner_id": learner_id, "focus_tag": weak_area["tag"], "recommended": rows_to_dict(rows)})

        if path.startswith("/api/explain-score/"):
            case_id = int(path.split("/")[-1])
            actions = set(qs.get("action", []))
            conn = get_conn()
            cur = conn.cursor()
            rules = rows_to_dict(cur.execute("SELECT criterion, points, reason FROM scoring_rules WHERE case_id=?", (case_id,)).fetchall())
            conn.close()
            total = 0
            explain = []
            for r in rules:
                token = r["criterion"].lower().replace(" ", "_")
                applied = token in actions
                if applied:
                    total += r["points"]
                explain.append({**r, "action_token": token, "applied": applied})
            return self._json({"case_id": case_id, "score": total, "explanation": explain})

        if path.startswith("/api/fhir/case/"):
            case_id = int(path.split("/")[-1])
            conn = get_conn()
            cur = conn.cursor()
            case = cur.execute("SELECT * FROM cases WHERE id=?", (case_id,)).fetchone()
            conn.close()
            if not case:
                return self._json({"error": "Case not found"}, 404)
            bundle = {
                "resourceType": "Bundle",
                "type": "collection",
                "entry": [
                    {
                        "resource": {
                            "resourceType": "Patient",
                            "id": f"case-{case_id}-patient",
                            "extension": [{"url": "http://example.org/caseTitle", "valueString": case["title"]}],
                        }
                    },
                    {
                        "resource": {
                            "resourceType": "Condition",
                            "id": f"case-{case_id}-condition",
                            "code": {"text": case["specialty"]},
                            "severity": {"text": case["difficulty"]},
                        }
                    },
                ],
            }
            return self._json(bundle)

        return self._serve_static(path)

    def do_POST(self):
        path = urlparse(self.path).path
        data = self._read_json()
        conn = get_conn()
        cur = conn.cursor()

        if path == "/api/reviews":
            cur.execute(
                "INSERT INTO reviews(case_id, reviewer, decision, comment, created_at) VALUES(?,?,?,?,?)",
                (data["case_id"], data["reviewer"], data["decision"], data.get("comment", ""), now_iso()),
            )
            if data["decision"] == "approve":
                cur.execute("UPDATE cases SET status='published' WHERE id=?", (data["case_id"],))
            conn.commit()
            conn.close()
            return self._json({"ok": True}, 201)

        if path == "/api/telemetry":
            cur.execute(
                "INSERT INTO telemetry_events(learner_id, case_id, event_type, detail, created_at) VALUES(?,?,?,?,?)",
                (data["learner_id"], data["case_id"], data["event_type"], data.get("detail", ""), now_iso()),
            )
            conn.commit()
            conn.close()
            return self._json({"ok": True}, 201)

        conn.close()
        return self._json({"error": "Not found"}, HTTPStatus.NOT_FOUND)


def run() -> None:
    init_db()
    seed_db()
    server = ThreadingHTTPServer(("0.0.0.0", 8000), Handler)
    print("HEP Game server running on http://0.0.0.0:8000")
    server.serve_forever()


if __name__ == "__main__":
    run()
