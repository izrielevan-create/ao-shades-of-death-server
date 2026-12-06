#!/usr/bin/env python3
"""Ao: Shades of Death - local DEV account/character service.

Writes REAL characters into the Canary database (`players` + `player_storage`)
under one local test account, so the client's character creator saves real
characters before the game login protocol is wired.

DEV ONLY:
  * binds to 127.0.0.1 and refuses any non-loopback client
  * no player authentication; one fixed local test account (AO_DEV_ACCOUNT)
  * replace with a real login/account server before anything is public

Config comes from environment variables or a git-ignored `local.env` next to
this file (see local.env.example). Needs: python3, PyMySQL.

Endpoints (JSON):
  GET  /api/health
  GET  /api/characters          -> {"account": ..., "characters": [...]}
  POST /api/characters          -> create; body {name, race, class, body, skin, hair, beard, colors:{head,main,trim,detail}}
"""
import json
import os
import re
import secrets
import hashlib
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pymysql

HERE = os.path.dirname(os.path.abspath(__file__))

# ---- Ao <-> Canary mapping (documented in README) ----
CLASSES = {  # Ao class -> Canary vocation id (temporary mapping)
    "wizard": 2,     # Druid
    "sorceress": 1,  # Sorcerer
    "strider": 4,    # Knight
    "warden": 3,     # Paladin
}
VOCATION_TO_CLASS = {v: k for k, v in CLASSES.items()}
RACES = {"human": 1, "elf": 2, "darkelf": 3}
RACE_NAMES = {v: k for k, v in RACES.items()}
BODY = {"feminine": 0, "masculine": 1}  # players.sex (Canary: 0 female, 1 male)
LOOKTYPE = {0: 136, 1: 128}             # placeholder outfit ids until Ao outfits exist
HAIR_COUNT, BEARD_COUNT, SKIN_COUNT = 6, 4, 6
PALETTE_MAX = 132                       # outfit colour index range used by the protocol

# player_storage keys for Ao creator choices (also listed in data-ao/lib/core/storages.lua)
STORAGE = {"race": 30001000, "hair": 30001001, "beard": 30001002, "skin": 30001003}

START = {"town_id": 1, "posx": 1005, "posy": 1005, "posz": 7}  # stub world temple
NAME_RE = re.compile(r"^[A-Za-z]+( [A-Za-z]+)*$")
RESERVED = {"god", "gm", "cm", "admin", "administrator", "tutor", "support", "staff", "lord death"}
MAX_CHARACTERS = 10


def load_env():
    path = os.path.join(HERE, "local.env")
    if os.path.exists(path):
        for line in open(path):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def cfg(key, default=None):
    return os.environ.get(key, default)


def db():
    return pymysql.connect(
        host=cfg("AO_DB_HOST", "127.0.0.1"), port=int(cfg("AO_DB_PORT", "3306")),
        user=cfg("AO_DB_USER", "ao"), password=cfg("AO_DB_PASS", ""),
        database=cfg("AO_DB_NAME", "ao"), charset="utf8mb4", autocommit=False,
        cursorclass=pymysql.cursors.DictCursor)


def ensure_account(cur):
    name = cfg("AO_DEV_ACCOUNT", "aodev")
    cur.execute("SELECT id FROM accounts WHERE name=%s", (name,))
    row = cur.fetchone()
    if row:
        return row["id"], name
    # Unusable random password hash: nobody can log in with this account via the game protocol.
    unusable = hashlib.sha1(secrets.token_bytes(32)).hexdigest()
    cur.execute("INSERT INTO accounts (name, password, email, type, creation) VALUES (%s,%s,%s,1,%s)",
                (name, unusable, "", int(time.time())))
    return cur.lastrowid, name


def validate_name(raw):
    name = (raw or "").strip()
    if not 3 <= len(name) <= 20:
        return None, "Name must be 3 to 20 characters."
    if not NAME_RE.match(name):
        return None, "Letters and single spaces only."
    if name.lower() in RESERVED:
        return None, "That name is reserved."
    # Title-case each word: "dark lord" -> "Dark Lord"
    return " ".join(w[:1].upper() + w[1:].lower() for w in name.split(" ")), None


def clamp_int(v, lo, hi, default):
    try:
        v = int(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def list_characters(cur, account_id):
    cur.execute("SELECT id, name, level, vocation, sex, lookhead, lookbody, looklegs, lookfeet "
                "FROM players WHERE account_id=%s AND deletion=0 ORDER BY id", (account_id,))
    players = cur.fetchall()
    out = []
    for p in players:
        cur.execute("SELECT `key`, value FROM player_storage WHERE player_id=%s AND `key` IN (%s,%s,%s,%s)",
                    (p["id"], *STORAGE.values()))
        st = {r["key"]: r["value"] for r in cur.fetchall()}
        out.append({
            "id": p["id"], "name": p["name"], "level": p["level"],
            "class": VOCATION_TO_CLASS.get(p["vocation"], "unknown"),
            "race": RACE_NAMES.get(st.get(STORAGE["race"]), "unknown"),
            "body": "masculine" if p["sex"] == 1 else "feminine",
            "hair": st.get(STORAGE["hair"], 0), "beard": st.get(STORAGE["beard"], 0),
            "skin": st.get(STORAGE["skin"], 0),
            "colors": {"head": p["lookhead"], "main": p["lookbody"], "trim": p["looklegs"], "detail": p["lookfeet"]},
        })
    return out


def create_character(cur, account_id, body):
    name, err = validate_name(body.get("name"))
    if err:
        return None, err
    cls = str(body.get("class", "")).lower()
    race = str(body.get("race", "")).lower().replace(" ", "").replace("_", "")
    if cls not in CLASSES:
        return None, "Pick a class."
    if race not in RACES:
        return None, "Pick a race."
    sex = BODY.get(str(body.get("body", "masculine")).lower(), 1)
    colors = body.get("colors") or {}
    look = [clamp_int(colors.get(k), 0, PALETTE_MAX, 0) for k in ("head", "main", "trim", "detail")]
    hair = clamp_int(body.get("hair"), 0, HAIR_COUNT - 1, 0)
    beard = clamp_int(body.get("beard"), 0, BEARD_COUNT - 1, 0)
    skin = clamp_int(body.get("skin"), 0, SKIN_COUNT - 1, 0)

    cur.execute("SELECT COUNT(*) AS n FROM players WHERE account_id=%s AND deletion=0", (account_id,))
    if cur.fetchone()["n"] >= MAX_CHARACTERS:
        return None, "Character limit reached."
    cur.execute("SELECT id FROM players WHERE name=%s", (name,))
    if cur.fetchone():
        return None, "That name is taken."
    try:
        cur.execute(
            "INSERT INTO players (name, group_id, account_id, level, vocation, health, healthmax, experience,"
            " lookhead, lookbody, looklegs, lookfeet, looktype, mana, manamax, town_id, posx, posy, posz,"
            " conditions, cap, sex) VALUES (%s,1,%s,1,%s,150,150,0,%s,%s,%s,%s,%s,0,0,%s,%s,%s,%s,%s,400,%s)",
            (name, account_id, CLASSES[cls], *look, LOOKTYPE[sex], START["town_id"], START["posx"],
             START["posy"], START["posz"], b"", sex))
    except pymysql.err.IntegrityError:
        return None, "That name is taken."
    pid = cur.lastrowid
    for key, val in ((STORAGE["race"], RACES[race]), (STORAGE["hair"], hair),
                     (STORAGE["beard"], beard), (STORAGE["skin"], skin)):
        cur.execute("INSERT INTO player_storage (player_id, `key`, value) VALUES (%s,%s,%s)", (pid, key, val))
    return {"id": pid, "name": name}, None


class Handler(BaseHTTPRequestHandler):
    server_version = "AoDevAccountService/0.1"
    protocol_version = "HTTP/1.1"  # the OTClient HTTP parser expects HTTP/1.1 status lines

    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Connection", "close")
        self.close_connection = True
        self.end_headers()
        self.wfile.write(data)

    def _local_only(self):
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            self._send(403, {"error": "local only"})
            return False
        return True

    def log_message(self, fmt, *args):
        print("[ao-account] " + fmt % args, flush=True)

    def do_GET(self):
        if not self._local_only():
            return
        if self.path == "/api/health":
            return self._send(200, {"ok": True})
        if self.path == "/api/characters":
            conn = db()
            try:
                with conn.cursor() as cur:
                    account_id, account = ensure_account(cur)
                    chars = list_characters(cur, account_id)
                conn.commit()
            finally:
                conn.close()
            return self._send(200, {"account": account, "characters": chars})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if not self._local_only():
            return
        if self.path != "/api/characters":
            return self._send(404, {"error": "not found"})
        try:
            length = min(int(self.headers.get("Content-Length", "0")), 8192)
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, json.JSONDecodeError):
            return self._send(400, {"error": "Bad request."})
        conn = db()
        try:
            with conn.cursor() as cur:
                account_id, _ = ensure_account(cur)
                created, err = create_character(cur, account_id, body)
                if err:
                    conn.rollback()
                    return self._send(200, {"ok": False, "error": err})
            conn.commit()
        except Exception as exc:  # report, never crash the service
            conn.rollback()
            print("[ao-account] error:", exc, flush=True)
            return self._send(500, {"ok": False, "error": "Server error."})
        finally:
            conn.close()
        self._send(200, {"ok": True, "character": created})


def main():
    load_env()
    port = int(cfg("AO_SERVICE_PORT", "8099"))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"[ao-account] listening on http://127.0.0.1:{port} (dev only)", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
