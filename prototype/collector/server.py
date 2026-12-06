#!/usr/bin/env python3
"""Mobile SOP timing collection; Python 3.10+, SQLite, no external packages."""
import argparse
from contextlib import contextmanager
import csv
import hashlib
import hmac
import io
import json
import math
import os
from pathlib import Path
import secrets
import sqlite3
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
FIELDS = {"duration_min": "单次总用时", "labor_min": "人工占用时间", "equipment_min": "设备占用时间"}
COLLECT_FIELDS = ("labor_min", "equipment_min")
CSV_FIELDS = {"duration_min": "duration_min_单次经过时间", "labor_min": "人工占用_min", "equipment_min": "设备占用_min"}
EDITABLE = set(COLLECT_FIELDS) | {"quantity", "unit_label", "conditions", "notes"}


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


class Store:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        self.db = self.folder / "collector.sqlite3"
        self.config_file = self.folder / "access.json"
        if not self.config_file.exists():
            password, salt = secrets.token_urlsafe(15), secrets.token_hex(16)
            config = {"worker_key": secrets.token_urlsafe(24), "session_secret": secrets.token_hex(32),
                      "salt": salt, "admin_hash": self.password_hash(password, salt)}
            self.config_file.write_text(json.dumps(config), encoding="utf-8")
            os.chmod(self.config_file, 0o600)
            access = self.folder / "admin-password.txt"
            access.write_text(password + "\n", encoding="utf-8")
            os.chmod(access, 0o600)
        self.config = json.loads(self.config_file.read_text(encoding="utf-8"))
        with self.connect() as con:
            con.executescript("""
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS units (
                    id INTEGER PRIMARY KEY, object_id INTEGER NOT NULL, method_id INTEGER NOT NULL,
                    object_name TEXT NOT NULL, method_name TEXT NOT NULL, unit_label TEXT NOT NULL,
                    conditions TEXT NOT NULL, quantity REAL, duration_min REAL, labor_min REAL,
                    equipment_min REAL, notes TEXT NOT NULL DEFAULT '', revision INTEGER NOT NULL DEFAULT 0,
                    raw_json TEXT NOT NULL, updated_at REAL, updated_by TEXT);
                CREATE TABLE IF NOT EXISTS leases (
                    unit_id INTEGER NOT NULL, field TEXT NOT NULL, client TEXT NOT NULL, expires REAL NOT NULL,
                    PRIMARY KEY(unit_id, field));
                CREATE TABLE IF NOT EXISTS audit (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, unit_id INTEGER NOT NULL,
                    field TEXT NOT NULL, old_value TEXT, new_value TEXT, actor TEXT NOT NULL,
                    at REAL NOT NULL, origin TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS audit_unit ON audit(unit_id, id);
                CREATE TABLE IF NOT EXISTS metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            """)

    @staticmethod
    def password_hash(password, salt):
        return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 180000).hex()

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.db, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def seed(self, units_csv):
        with open(units_csv, encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.DictReader(stream))
        with self.connect() as con:
            for row in rows:
                labor = self.number(row.get(CSV_FIELDS['labor_min']))
                equipment = self.number(row.get(CSV_FIELDS['equipment_min']))
                con.execute("""INSERT OR IGNORE INTO units
                    (id,object_id,method_id,object_name,method_name,unit_label,conditions,quantity,
                     duration_min,labor_min,equipment_min,raw_json) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (int(row["unitID"]), int(row["objectID"]), int(row["methodID"]), row["具体对象"],
                     row["操作方法"], row["标准单位定义_草案"], row["操作条件与规格_待核定"],
                     self.number(row.get("每单位处理量_待确定")),
                     self.derived_duration(labor, equipment), labor, equipment, json.dumps(row, ensure_ascii=False)))
        self.migrate_duration_rule()

    @staticmethod
    def derived_duration(labor, equipment):
        return max(labor, equipment) if labor is not None and equipment is not None else None

    def migrate_duration_rule(self):
        with self.connect() as con:
            con.execute('BEGIN IMMEDIATE')
            if con.execute("SELECT 1 FROM metadata WHERE key='paired_max_v2'").fetchone():
                return
            for row in con.execute('SELECT * FROM units').fetchall():
                derived = self.derived_duration(row['labor_min'], row['equipment_min'])
                if row['duration_min'] != derived:
                    con.execute('INSERT INTO audit(unit_id,field,old_value,new_value,actor,at,origin) VALUES (?,?,?,?,?,?,?)',
                                (row['id'], 'duration_min', json.dumps(row['duration_min']), json.dumps(derived), '系统：总用时改为max规则', time.time(), 'migration'))
                    con.execute('UPDATE units SET duration_min=?,revision=revision+1,updated_at=?,updated_by=? WHERE id=?',
                                (derived, time.time(), '系统迁移', row['id']))
            con.execute('DELETE FROM leases')
            con.execute("INSERT INTO metadata VALUES ('paired_max_v2','1')")

    @staticmethod
    def number(value):
        if value is None or value == "":
            return None
        if isinstance(value, bool):
            raise Problem(400, "请填写有效数字")
        try:
            result = float(value)
        except (ValueError, TypeError):
            raise Problem(400, "请填写有效数字")
        if not math.isfinite(result) or not 0 <= result <= 5256000:
            raise Problem(400, "数值应在 0 到 5,256,000 之间")
        return result

    @staticmethod
    def public(row):
        data = dict(row)
        data["source"] = json.loads(data.pop("raw_json"))
        return data

    def stats(self):
        with self.connect() as con:
            row = con.execute("SELECT COUNT(*) total, COUNT(labor_min) labor_min, COUNT(equipment_min) equipment_min, COALESCE(SUM(labor_min IS NOT NULL AND equipment_min IS NOT NULL),0) completed FROM units").fetchone()
        counts = dict(row)
        return {"protocol": 2, "units": counts["total"], "total": counts["total"], "answered": counts['completed'],
                "remaining": counts["total"] - counts['completed'], "total_fields": counts['total'] * 2,
                "answered_fields": sum(counts[f] for f in COLLECT_FIELDS),
                "fields": {f: {"label": FIELDS[f], "answered": counts[f], "total": counts["total"]} for f in COLLECT_FIELDS}}

    def next_question(self, client, excluded):
        now = time.time()
        excluded = set(str(x) for x in excluded[:5000])
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM leases WHERE expires < ?", (now,))
            own = con.execute("SELECT unit_id,field FROM leases WHERE client=? AND field='pair' ORDER BY expires DESC", (client,)).fetchall()
            for lease in own:
                row = con.execute("SELECT * FROM units WHERE id=?", (lease["unit_id"],)).fetchone()
                if any(row[f] is None for f in COLLECT_FIELDS) and str(row['id']) not in excluded:
                    con.execute("UPDATE leases SET expires=? WHERE unit_id=? AND field='pair'", (now + 900, row["id"]))
                    return {"question": {"unit": self.public(row)}, "state": "question"}
            con.execute("DELETE FROM leases WHERE client=?", (client,))
            rows = con.execute("SELECT * FROM units WHERE labor_min IS NULL OR equipment_min IS NULL ORDER BY id").fetchall()
            leased = {x["unit_id"] for x in con.execute("SELECT unit_id FROM leases")}
            deferred = 0
            for row in rows:
                if str(row['id']) in excluded:
                    deferred += 1
                    continue
                if row['id'] in leased:
                    continue
                con.execute("INSERT INTO leases VALUES (?,'pair',?,?)", (row["id"], client, now + 900))
                return {"question": {"unit": self.public(row)}, "state": "question"}
            return {"question": None, "state": "complete" if not rows else "deferred" if deferred else "busy", "deferred": deferred}

    def change(self, unit_id, values, actor, origin, revision, client=None):
        if not values or any(k not in EDITABLE for k in values):
            raise Problem(400, "提交字段不正确")
        clean = {}
        for field, value in values.items():
            if field in FIELDS or field == "quantity":
                clean[field] = self.number(value)
            elif not isinstance(value, str) or len(value) > 20000:
                raise Problem(400, "文字内容过长或格式错误")
            else:
                clean[field] = value.strip()
        if origin == "worker" and (set(clean) != set(COLLECT_FIELDS) or any(clean[f] is None for f in COLLECT_FIELDS)):
            raise Problem(400, "请在同一页填写人工占用和设备占用两项时长")
        with self.connect() as con:
            con.execute("BEGIN IMMEDIATE")
            row = con.execute("SELECT * FROM units WHERE id=?", (unit_id,)).fetchone()
            if not row:
                raise Problem(404, "未找到该 unitID")
            if revision != row["revision"]:
                raise Problem(409, "这条记录刚被更新，请刷新后查看最新内容")
            if origin == "worker":
                if all(row[f] is not None for f in COLLECT_FIELDS):
                    raise Problem(409, "这项操作已有人填写，已保留对方结果")
                lease = con.execute("SELECT * FROM leases WHERE unit_id=? AND field='pair'", (unit_id,)).fetchone()
                if not lease or lease['client'] != client or lease['expires'] < time.time():
                    raise Problem(409, "本题领取已过期，请重新获取题目")
                if any(row[f] is not None and row[f] != clean[f] for f in COLLECT_FIELDS):
                    raise Problem(409, "已有时长发生变化，请刷新后补填；已保存值由管理员修改")
            if origin == "admin" and any(k in clean and clean[k] != row[k] for k in ("quantity", "unit_label", "conditions")):
                # A new measurement scope cannot silently inherit the previous duration.
                clean.update({field: None for field in COLLECT_FIELDS})
            clean['duration_min'] = self.derived_duration(clean.get('labor_min', row['labor_min']), clean.get('equipment_min', row['equipment_min']))
            clean = {field: value for field, value in clean.items() if value != row[field]}
            if not clean:
                return self.public(row)
            for field, value in clean.items():
                con.execute("INSERT INTO audit(unit_id,field,old_value,new_value,actor,at,origin) VALUES (?,?,?,?,?,?,?)",
                            (unit_id, field, json.dumps(row[field], ensure_ascii=False), json.dumps(value, ensure_ascii=False), actor, time.time(), 'calculated' if field == 'duration_min' else origin))
                con.execute(f"UPDATE units SET {field}=? WHERE id=?", (value, unit_id))
            con.execute("DELETE FROM leases WHERE unit_id=?", (unit_id,))
            con.execute("UPDATE units SET revision=revision+1,updated_at=?,updated_by=? WHERE id=?", (time.time(), actor, unit_id))
            return self.public(con.execute("SELECT * FROM units WHERE id=?", (unit_id,)).fetchone())

    def detail(self, unit_id):
        with self.connect() as con:
            row = con.execute("SELECT * FROM units WHERE id=?", (unit_id,)).fetchone()
            if not row:
                raise Problem(404, "未找到该 unitID")
            history = [dict(x) for x in con.execute("SELECT * FROM audit WHERE unit_id=? ORDER BY id DESC LIMIT 100", (unit_id,))]
        return {"unit": self.public(row), "history": history}

    def search(self, query, status, page):
        where, args = [], []
        if query:
            kind, separator, value = query.partition(":")
            if separator and kind in {"unit", "object", "method", "task"}:
                if not value.isdecimal():
                    raise Problem(400, "ID应为数字，例如 unit:12")
                if kind == "task":
                    where.append("instr(';' || json_extract(raw_json, '$.来源taskID') || ';', ';' || ? || ';') > 0")
                else:
                    column = {"unit": "id", "object": "object_id", "method": "method_id"}[kind]
                    where.append(f"{column}=?")
                args.append(value)
            elif query.isdecimal():
                where.append("(id=? OR object_id=? OR method_id=?)")
                args.extend([query] * 3)
            else:
                where.append("(object_name LIKE ? OR method_name LIKE ? OR raw_json LIKE ?)")
                args.extend(["%" + query + "%"] * 3)
        if status == "missing":
            where.append("(labor_min IS NULL OR equipment_min IS NULL)")
        elif status == "complete":
            where.append("(labor_min IS NOT NULL AND equipment_min IS NOT NULL)")
        clause = " WHERE " + " AND ".join(where) if where else ""
        with self.connect() as con:
            total = con.execute("SELECT COUNT(*) FROM units" + clause, args).fetchone()[0]
            rows = con.execute("SELECT * FROM units" + clause + " ORDER BY id LIMIT 25 OFFSET ?", args + [(page - 1) * 25]).fetchall()
        return {"rows": [self.public(r) for r in rows], "total": total, "page": page, "pages": max(1, math.ceil(total / 25))}

    def export(self):
        with self.connect() as con:
            rows = con.execute("SELECT * FROM units ORDER BY id").fetchall()
        output = io.StringIO(newline="")
        headers = list(json.loads(rows[0]["raw_json"])) if rows else ["unitID"]
        extras = ["采集备注", "采集更新时间", "采集修改人", "数据版本", "采集完整性", "总用时计算规则"]
        writer = csv.DictWriter(output, fieldnames=headers + extras)
        writer.writeheader()
        for row in rows:
            data = json.loads(row["raw_json"])
            for field, header in CSV_FIELDS.items():
                data[header] = "" if row[field] is None else row[field]
            data["标准单位定义_草案"] = row["unit_label"]
            data["每单位处理量_待确定"] = "" if row["quantity"] is None else row["quantity"]
            data["操作条件与规格_待核定"] = row["conditions"]
            data.update({"采集备注": row["notes"], "采集更新时间": row["updated_at"] or "", "采集修改人": row["updated_by"] or "", "数据版本": row["revision"],
                         "采集完整性": "人工与设备已填写，总用时自动计算；单位和条件仍须审核" if all(row[f] is not None for f in COLLECT_FIELDS) else "时长待补齐",
                         "总用时计算规则": "max(人工占用_min,设备占用_min)"})
            # Preserve user-entered text as text in spreadsheet applications.
            for key, value in data.items():
                if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                    data[key] = "'" + value
            writer.writerow(data)
        return ("\ufeff" + output.getvalue()).encode("utf-8")

    def admin_token(self):
        payload = str(int(time.time()) + 43200)
        return payload + "." + hmac.new(self.config["session_secret"].encode(), payload.encode(), hashlib.sha256).hexdigest()

    def is_admin(self, token):
        try:
            expiry, signature = token.split(".")
            expected = hmac.new(self.config["session_secret"].encode(), expiry.encode(), hashlib.sha256).hexdigest()
            return int(expiry) > time.time() and hmac.compare_digest(signature, expected)
        except (ValueError, TypeError):
            return False


class Handler(BaseHTTPRequestHandler):
    server_version = "SOPCollector"

    def log_message(self, fmt, *args):
        # Never log URL query strings (invitation links contain an access key).
        print(time.strftime("%Y-%m-%d %H:%M:%S"), self.command, urlsplit(self.path).path, flush=True)

    @property
    def store(self):
        return self.server.store

    def send(self, status, payload, content_type="application/json; charset=utf-8", extra=None):
        body = json.dumps(payload, ensure_ascii=False).encode() if isinstance(payload, (dict, list)) else payload
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if extra:
            for key, value in extra.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 <= length <= 65536:
                raise Problem(413, "提交内容过大")
            data = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except (ValueError, json.JSONDecodeError):
            raise Problem(400, "提交内容格式错误")

    def require_worker(self):
        if not hmac.compare_digest(self.headers.get("X-Access-Key", ""), self.store.config["worker_key"]):
            raise Problem(401, "请使用包含访问码的邀请链接打开页面")

    def require_admin(self):
        if not self.store.is_admin(self.headers.get("Authorization", "").removeprefix("Bearer ")):
            raise Problem(401, "请先登录管理员面板")

    def dispatch(self):
        route = urlsplit(self.path)
        query = parse_qs(route.query)
        if self.command == "GET" and route.path == "/health":
            return self.send(200, {"ok": True})
        static = {"/": "index.html", "/admin": "admin.html", "/app.js": "app.js", "/admin.js": "admin.js", "/common.js": "common.js", "/style.css": "style.css"}
        if self.command == "GET" and route.path in static:
            filename = static[route.path]
            content_type = "text/html; charset=utf-8" if filename.endswith(".html") else "text/css; charset=utf-8" if filename.endswith(".css") else "text/javascript; charset=utf-8"
            return self.send(200, (ROOT / "static" / filename).read_bytes(), content_type)
        if not route.path.startswith("/api/"):
            raise Problem(404, "页面不存在")
        self.require_worker()
        data = self.body() if self.command in {"POST", "PATCH"} else {}
        if route.path == "/api/login" and self.command == "POST":
            remote = self.client_address[0]
            with self.server.attempt_lock:
                attempts = [x for x in self.server.attempts.get(remote, []) if x > time.time() - 300]
                if len(attempts) >= 10:
                    raise Problem(429, "尝试次数较多，请稍后再试")
                password = data.get("password", "")
                if not isinstance(password, str) or len(password) > 200:
                    raise Problem(400, "密码格式错误")
                if not hmac.compare_digest(self.store.password_hash(password, self.store.config["salt"]), self.store.config["admin_hash"]):
                    self.server.attempts[remote] = attempts + [time.time()]
                    raise Problem(401, "管理员密码不正确")
                self.server.attempts.pop(remote, None)
            return self.send(200, {"token": self.store.admin_token()})
        if route.path == "/api/stats" and self.command == "GET":
            return self.send(200, self.store.stats())
        if route.path == "/api/next" and self.command == "POST":
            client = data.get("client", "")
            excluded = data.get("excluded", [])
            if not isinstance(client, str) or not 8 <= len(client) <= 100 or not isinstance(excluded, list):
                raise Problem(400, "设备标识格式错误")
            result = self.store.next_question(client, excluded)
            result["stats"] = self.store.stats()
            return self.send(200, result)
        if route.path == "/api/answer" and self.command == "POST":
            client, actor = data.get("client"), data.get("actor", "匿名工人")
            if 'field' in data:
                raise Problem(426, '填写方式已更新，请刷新页面；人工和设备时长现在同页填写，总用时自动计算')
            if not isinstance(actor, str) or len(actor) > 80 or not isinstance(client, str):
                raise Problem(400, "填写信息格式错误")
            unit = self.store.change(int(data["unitID"]), {f: data.get(f) for f in COLLECT_FIELDS}, actor or "匿名工人", "worker", int(data["revision"]), client)
            return self.send(200, {"unit": unit, "stats": self.store.stats()})
        if route.path.startswith("/api/admin/"):
            self.require_admin()
            if route.path == "/api/admin/units" and self.command == "GET":
                return self.send(200, self.store.search(query.get("q", [""])[0][:200], query.get("status", [""])[0], max(1, int(query.get("page", [1])[0]))))
            if route.path == "/api/admin/export" and self.command == "GET":
                return self.send(200, self.store.export(), "text/csv; charset=utf-8", {"Content-Disposition": 'attachment; filename="sop-timing-collected.csv"'})
            if route.path.startswith("/api/admin/unit/"):
                unit_id = int(route.path.rsplit("/", 1)[-1])
                if self.command == "GET":
                    return self.send(200, self.store.detail(unit_id))
                if self.command == "PATCH":
                    unit = self.store.change(unit_id, data.get("values", {}), "管理员", "admin", int(data["revision"]))
                    return self.send(200, {"unit": unit})
        raise Problem(404, "接口不存在")

    def handle_request(self):
        try:
            self.dispatch()
        except Problem as exc:
            self.send(exc.status, {"error": exc.message})
        except (ValueError, KeyError, TypeError):
            self.send(400, {"error": "请求参数不完整或格式错误"})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            print("request error:", type(exc).__name__, flush=True)
            self.send(500, {"error": "保存暂时失败，请重试；当前填写不会自动清空"})

    do_GET = handle_request
    do_POST = handle_request
    do_PATCH = handle_request


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8792)
    parser.add_argument("--data-dir", default=str(ROOT / "data"))
    parser.add_argument("--seed", default=str(ROOT / "seed" / "units.csv"))
    parser.add_argument("--init-only", action="store_true")
    args = parser.parse_args()
    os.umask(0o077)
    store = Store(args.data_dir)
    if Path(args.seed).exists():
        store.seed(args.seed)
    if args.init_only:
        print(json.dumps(store.stats()))
        return
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True
    server.store, server.attempts, server.attempt_lock = store, {}, threading.Lock()
    print(f"SOP collector listening on {args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
