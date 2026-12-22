"""Run synthetic clinic handoffs through the authenticated Orgo Work APIs."""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
from pathlib import Path
import secrets
import sqlite3
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / "clinique.json").read_text(encoding="utf-8"))
ORG = DATA["organization"]
ADMIN = "admin@clinique.example.test"
TERMINAL = {"COMPLETED", "CANCELLED", "FAILED"}


def clock():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class Failure(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def base_url(url, *, kor=False):
    parsed = urlsplit(url)
    local = parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username or parsed.password
            or parsed.query or parsed.fragment or (not local and (not kor or parsed.scheme != "https"))
            or parsed.path.rstrip("/") != ("" if kor else "/api/v3")):
        raise ValueError("Utilisez une URL Orgo locale /api/v3 ou une URL de base Kor HTTPS.")
    return url.rstrip("/")


def request(base, method, path, *, token=None, body=None, key=None, revision=None, context=None):
    headers = {"Accept": "application/json", **(context or {})}
    if token:
        headers["Authorization"] = "Bearer " + token
    if key:
        headers["Idempotency-Key"] = hashlib.sha256(key.encode()).hexdigest()
    if revision is not None:
        headers["If-Match"] = str(revision)
    payload = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        payload = json.dumps(body).encode("utf-8")
    opener = build_opener(ProxyHandler({}), NoRedirect())
    try:
        with opener.open(Request(base + path, payload, headers, method=method), timeout=8) as response:
            raw = response.read()
    except HTTPError as exc:
        raise Failure(exc.code, f"{method} {path} · HTTP {exc.code}") from None
    except (URLError, TimeoutError):
        raise Failure(503, f"{method} {path} · service indisponible") from None
    result = json.loads(raw) if raw else {}
    if isinstance(result, dict) and result.get("ok") is True:
        return result["data"]
    return result


def write_secret(path, data):
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)


class Clinic:
    def __init__(self, base, directory, admin_password):
        self.base = base_url(base)
        directory.mkdir(parents=True, exist_ok=True)
        self.accounts_path = directory / "comptes-demo.json"
        if not self.accounts_path.exists():
            write_secret(self.accounts_path, {alias: {"email": f"{alias}@clinique.example.test",
                "password": secrets.token_urlsafe(24)} for alias in DATA["employees"]})
        self.accounts = json.loads(self.accounts_path.read_text(encoding="utf-8"))
        self.admin_password = admin_password
        self.admin_session = None
        self.db = sqlite3.connect(directory / "clinique.sqlite3")
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS employee (alias TEXT PRIMARY KEY, user_id TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS episode (id TEXT PRIMARY KEY, scenario TEXT NOT NULL,
                case_id TEXT, result TEXT, chaperone TEXT);
            CREATE TABLE IF NOT EXISTS step (episode TEXT NOT NULL, stage TEXT NOT NULL, task TEXT UNIQUE,
                owner TEXT NOT NULL, intent TEXT, applied INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (episode, stage));
        """)

    def sign_in(self, email, password):
        session = request(self.base, "POST", "/auth/login",
                          body={"organization": ORG, "email": email, "password": password})
        return session["token"], session["context"]["actorUserId"]

    def admin(self, method, path, **kwargs):
        for attempt in range(2):
            if not self.admin_session:
                self.admin_session = self.sign_in(ADMIN, self.admin_password)[0]
            try:
                return request(self.base, method, path, token=self.admin_session, **kwargs)
            except Failure as exc:
                if exc.status != 401 or attempt:
                    raise
                self.admin_session = None

    def seed(self):
        roles = {row["code"]: row for row in self.admin("GET", "/roles")}
        for alias, person in DATA["employees"].items():
            role_code = "clinique-" + alias
            role = roles.get(role_code)
            if role is None:
                role = self.admin("POST", "/roles", key=f"{ORG}/role/{alias}",
                                  body={"code": role_code, "display_name": person["name"], "permissions": ["work:read"]})
            elif {entry["permission"]["code"] for entry in role["role_permissions"]} != {"work:read"}:
                raise RuntimeError(f"Le rôle {role_code} a des permissions inattendues.")
            account = self.admin("POST", "/users", key=f"{ORG}/user/{alias}",
                                 body={**self.accounts[alias], "display_name": person["name"]})
            self.admin("PUT", f'/users/{account["id"]}/roles', key=f"{ORG}/grant/{alias}",
                       body={"role_ids": [role["id"]]})
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO employee VALUES (?,?)", (alias, account["id"]))

    def register_world(self, raw):
        parsed = urlsplit(raw)
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1" or parsed.path.rstrip("/") != "/api" or any(
                (parsed.username, parsed.password, parsed.query, parsed.fragment)):
            raise ValueError("Le contrôle Worlds de cette simulation doit être local.")
        base = raw.rstrip("/")
        me = self.admin("GET", "/auth/me")
        if "*" not in me["permissions"]:
            raise Failure(403, "Le compte d’installation doit administrer l’organisation clinique.")
        context = {"X-Orgo-Organization-Id": me["organizationId"], "X-Orgo-User-Id": me["actorUserId"],
                   "X-Orgo-Permissions": ",".join(me["permissions"])}
        path = "/control/worlds"
        entries = request(base, "GET", path, context=context)
        world = next((item for item in entries if item["key"] == ORG), None)
        if world is None:
            world = request(base, "POST", path, context=context,
                            body={"key": ORG, "title": DATA["title"], "visibility": "private",
                                  "description": "Clinique fictive · simulation de collaboration"})
        if world["status"] != "active" or world["title"] != DATA["title"]:
            raise Failure(409, "Un World différent ou archivé utilise la même clé.")
        path += "/" + ORG
        config = {"pack": "orgo.world.pack.v1", "version": "1.0.0",
                  "source_ref": f"urn:orgo:world:{ORG}", "synthetic": True,
                  "scenario_refs": list(DATA["scenarios"])}
        revisions = request(base, "GET", path + "/releases", context=context)
        release = next((entry for entry in revisions if entry.get("config") == config and entry["status"] != "archived"), None)
        if release is None:
            release = request(base, "POST", path + "/releases", context=context,
                              body={"label": "Clinique 1.0.0", "config": config})
        if release["status"] != "current":
            request(base, "POST", path + f'/releases/{release["id"]}/promote', context=context, body={})
        members = {member["user_id"]: member for member in request(base, "GET", path + "/memberships", context=context)}
        for employee in self.db.execute("SELECT user_id FROM employee"):
            user_id = employee["user_id"]
            existing = members.get(user_id)
            if existing and existing.get("is_active") and existing["role"] == "member":
                continue
            request(base, "PUT", path + f"/memberships/{user_id}", context=context,
                    body={"role": "member", "is_active": True})
        print(f"World actif · {DATA['title']} · r{release['release_number']}", flush=True)

    def identity(self, user_id):
        row = self.db.execute("SELECT alias FROM employee WHERE user_id=?", (user_id,)).fetchone()
        return row["alias"] if row else None

    def start(self, code):
        identifier = secrets.token_hex(6)
        with self.db:
            self.db.execute("INSERT INTO episode(id,scenario) VALUES (?,?)", (identifier, code))
        self.advance(identifier)
        return identifier

    def test_option(self, scenario):
        if "inventory" not in scenario:
            return None
        original = DATA["inventory"][scenario["inventory"]]
        if original["available"]:
            return original
        backup = DATA["inventory"].get(scenario.get("fallback"))
        return backup if backup and backup["available"] else None

    def assign(self, skill, stage, encounter_with_woman, chaperone):
        candidates = [alias for alias, employee in DATA["employees"].items() if skill in employee["skills"]]
        if stage == "consultation":
            candidates.sort(key=lambda alias: not DATA["employees"][alias].get("companion_for_women", False))
        for alias in candidates:
            restricted = DATA["employees"][alias].get("companion_for_women")
            if not (encounter_with_woman and restricted) or chaperone == "present":
                return alias
        raise RuntimeError(f"Aucun intervenant admissible pour {skill}.")

    def advance(self, identifier):
        episode = self.db.execute("SELECT * FROM episode WHERE id=?", (identifier,)).fetchone()
        scenario = DATA["scenarios"][episode["scenario"]]
        case_id = episode["case_id"]
        if not case_id:
            case = self.admin("POST", "/cases", key=f"{ORG}/{identifier}/case",
                              body={"title": f'{scenario["title"]} · {identifier}', "label": "2.11",
                                    "metadata": {"synthetic": True, "clinic_episode": identifier}})
            case_id = case["case_id"]
            with self.db:
                self.db.execute("UPDATE episode SET case_id=? WHERE id=?", (case_id, identifier))
        test = self.test_option(scenario)
        stages = {row["stage"]: row for row in self.db.execute("SELECT * FROM step WHERE episode=?", (identifier,))}
        for stage, skill, title in scenario["steps"]:
            if stage in stages:
                task = self.admin("GET", "/tasks/" + stages[stage]["task"])
                if task["status"] != "COMPLETED":
                    return
                continue
            if stage in {"autorisation", "examen", "résultat"} and test is None:
                return
            if stage == "revue" and "inventory" in scenario and not episode["result"]:
                return
            alias = self.assign(skill, stage, scenario.get("encounter_with_woman"), episode["chaperone"])
            worker = self.db.execute("SELECT user_id FROM employee WHERE alias=?", (alias,)).fetchone()
            suffix = "relève" if stage == "consultation" and "consultation-retirée" in stages else "première"
            detail = "Exercice fictif de collaboration."
            if stage in {"autorisation", "examen", "résultat"}:
                detail = f'{test["label"]} · délai fictif {test["minutes"]} min.'
            elif stage == "consultation" and alias == "medecin-restreint":
                detail = "Confirmez la présence de la personne accompagnatrice."
            task = self.admin("POST", "/tasks", key=f"{ORG}/{identifier}/{stage}/{suffix}",
                              body={"title": title, "description": detail, "label": "2.11", "category": "request",
                                    "type": "clinic_demo", "case_id": case_id, "visibility": "RESTRICTED",
                                    "owner_user_id": worker["user_id"],
                                    "metadata": {"synthetic": True, "clinic_episode": identifier, "clinic_stage": stage}})
            with self.db:
                self.db.execute("INSERT OR IGNORE INTO step(episode,stage,task,owner) VALUES (?,?,?,?)",
                                (identifier, stage, task["task_id"], alias))
            return

    def actions(self, row, status):
        if row["stage"] == "présence":
            return {"present": "Confirmer ma présence", "unavailable": "Indiquer mon indisponibilité"}
        if row["stage"] == "consultation" and row["owner"] == "medecin-restreint":
            step = ({"accompanied": "Terminer avec accompagnement"} if status == "IN_PROGRESS"
                    else {"start-accompanied": "Confirmer la présence et commencer"})
            return {**step, "handover": "Demander la relève"}
        if row["stage"] == "résultat":
            return {"result": "Transmettre le résultat fictif"}
        return {"complete": "Marquer terminé"}

    def finish(self, alias, token, identifier, action):
        row = self.db.execute("SELECT * FROM step WHERE task=? AND owner=?", (identifier, alias)).fetchone()
        if not row:
            raise Failure(404, "Cette tâche ne figure pas dans votre file.")
        if row["intent"] is not None and row["intent"] != action:
            raise Failure(409, "Cette tâche a déjà reçu une autre confirmation.")
        task = request(self.base, "GET", "/tasks/" + identifier, token=token)
        if row["intent"] is None and action not in self.actions(row, task["status"]):
            raise Failure(409, "Cette action ne convient pas à la tâche.")
        if action == "start-accompanied":
            state = self.db.execute("SELECT chaperone FROM episode WHERE id=?", (row["episode"],)).fetchone()
            if state["chaperone"] != "present" or task["status"] != "PENDING":
                raise Failure(409, "La consultation exige un accompagnateur confirmé.")
            self.transition(task, "IN_PROGRESS", alias)
            return
        with self.db:
            self.db.execute("UPDATE step SET intent=? WHERE task=?", (action, identifier))
        if not row["applied"]:
            self.apply_intent(row, action)
        self.advance(row["episode"])

    def apply_intent(self, row, action):
        task = self.admin("GET", "/tasks/" + row["task"])
        episode = self.db.execute("SELECT * FROM episode WHERE id=?", (row["episode"],)).fetchone()
        if action == "accompanied" and episode["chaperone"] != "present":
            raise Failure(409, "La présence de l’accompagnateur doit être confirmée.")
        if action == "handover":
            if task["status"] == "IN_PROGRESS":
                task = self.transition(task, "ON_HOLD", row["owner"])
            if task["status"] != "CANCELLED":
                self.transition(task, "CANCELLED", row["owner"])
            with self.db:
                self.db.execute("UPDATE step SET stage='consultation-retirée', applied=1 WHERE task=?", (row["task"],))
                self.db.execute("UPDATE episode SET chaperone='unavailable' WHERE id=?", (row["episode"],))
            return
        if task["status"] == "PENDING":
            task = self.transition(task, "IN_PROGRESS", row["owner"])
        if task["status"] != "COMPLETED":
            self.transition(task, "COMPLETED", row["owner"])
        scenario = DATA["scenarios"][episode["scenario"]]
        with self.db:
            self.db.execute("UPDATE step SET applied=1 WHERE task=?", (row["task"],))
            if row["stage"] == "présence":
                self.db.execute("UPDATE episode SET chaperone=? WHERE id=?", (action, row["episode"]))
            elif action == "result" or (row["stage"] == "examen" and scenario["inventory"] == "clinique"):
                self.db.execute("UPDATE episode SET result='résultat fictif reçu' WHERE id=?", (row["episode"],))

    def transition(self, task, status, alias):
        return self.admin("PATCH", f'/tasks/{task["task_id"]}/status',
                          key=f'{ORG}/{task["task_id"]}/{task["revision"]}/{status}',
                          body={"status": status, "revision": task["revision"],
                                "reason": f"Confirmation dans la simulation par {alias}"})

    def reconcile(self):
        for row in self.db.execute("SELECT * FROM step WHERE intent IS NOT NULL AND applied=0 ORDER BY rowid").fetchall():
            self.apply_intent(row, row["intent"])
        for row in self.db.execute("SELECT id FROM episode").fetchall():
            self.advance(row["id"])

    def inbox(self, alias, token):
        found = []
        for row in self.db.execute("SELECT * FROM step WHERE owner=? ORDER BY rowid DESC", (alias,)):
            try:
                task = request(self.base, "GET", "/tasks/" + row["task"], token=token)
            except Failure as exc:
                if exc.status not in {403, 404}:
                    raise
                continue
            if task["status"] not in TERMINAL:
                found.append((row, task))
        return found


class KorPublisher:
    def __init__(self, clinic, file):
        self.clinic = clinic
        self.file = file
        self.sent = {}

    def publish(self):
        settings = json.loads(self.file.read_text(encoding="utf-8-sig"))
        base = base_url(settings["base_url"], kor=True)
        bindings = settings["subjects"]
        if not set(bindings) <= DATA["employees"].keys():
            raise ValueError("Les liaisons Kor doivent désigner des comptes de la clinique.")
        if len({entry["subject_ref"] for entry in bindings.values()}) != len(bindings):
            raise ValueError("Chaque intervenant doit avoir son propre sujet Kor.")
        errors = []
        for alias, entry in bindings.items():
            try:
                self.publish_one(base, alias, entry)
            except Failure as exc:
                errors.append(f"{alias} · {exc}")
        if errors:
            raise RuntimeError(" ; ".join(errors))

    def publish_one(self, base, alias, entry):
        subject = entry["subject_ref"]
        token = os.environ.get(entry["token_env"])
        if not token:
            raise ValueError(f"Jeton Kor absent pour {alias}.")
        staff = self.clinic.db.execute("SELECT user_id FROM employee WHERE alias=?", (alias,)).fetchone()
        items = []
        for row in self.clinic.db.execute("SELECT * FROM step WHERE owner=? ORDER BY rowid DESC", (alias,)):
            task = self.clinic.admin("GET", "/tasks/" + row["task"])
            if task["owner_user_id"] != staff["user_id"] or task["status"] in TERMINAL:
                continue
            items.append({"item_ref": f'urn:orgo:task:{row["task"]}', "title": task["title"],
                          "meta": "Simulation · Clinique des Érables", "revision": task["revision"]})
        identifier = f"{ORG}.{alias}"
        key = (base, subject, identifier)
        fingerprint = hashlib.sha256(json.dumps(items, sort_keys=True).encode()).hexdigest()
        if self.sent.get(key) == fingerprint:
            return
        route = "/v1/mobile/surfaces/" + quote(identifier)
        try:
            existing = request(base, "GET", route, token=token)
        except Failure as exc:
            if exc.status != 404:
                raise
            revision = 0
        else:
            stored = existing.get("surface", existing)
            if stored["audience"]["subject_ref"] != subject:
                raise Failure(403, "Le sujet Kor ne correspond pas à la file.")
            revision = existing.get("revision", stored.get("revision"))
            if not isinstance(revision, int):
                raise Failure(409, "Révision Kor absente.")
        timestamp = clock()
        visible_items = items[:40]
        surface = {
            "surface_specversion": "kor.surface/1.2", "surface_id": identifier,
            "revision": revision + 1, "updated_at": timestamp,
            "freshness": {"policy": "informational", "observed_at": timestamp},
            "owner": {"system": "orgo", "surface_ref": f"urn:orgo:clinic:inbox:{alias}"},
            "audience": {"subject_ref": subject, "locale": "fr-CA"},
            "world": {"world_ref": f"urn:orgo:world:{ORG}", "title": DATA["title"]},
            "navigation": {"destination_ref": f"urn:orgo:clinic:inbox:{alias}",
                           "label": "Tâches clinique", "order": 1, "primary": False},
            "presentation": {"title": "Mes tâches · " + DATA["title"],
                             "body": f"{len(items)} tâche(s) de simulation en attente."},
            "items": visible_items, "created_at": timestamp,
            "blocks": [{"block_id": "work", "kind": "list", "data": {
                "items": visible_items, "empty_text": "Aucune tâche en attente.",
            }}],
        }
        request(base, "PUT", route, token=token, body=surface, revision=revision)
        self.sent[key] = fingerprint


def esc(value):
    return html.escape(str(value), quote=True)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def same_host(self):
        expected = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == expected

    def respond(self, page, status=200, cookie=None):
        content = f"""<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{DATA["title"]}</title>
<style>
body{{font:17px/1.5 system-ui;margin:0;background:#edf5f2;color:#15352f}}
header{{background:#103b38;color:white;padding:1rem 1.4rem;font-weight:bold}}
main{{max-width:42rem;margin:0 auto;padding:1rem}}
section,article{{background:#fff;border:1px solid #cadaD4;border-radius:12px;padding:1rem;margin:0 0 .8rem}}
h1,h2,h3{{line-height:1.18;margin:.2rem 0 .65rem}}
button,input{{font:inherit;min-height:44px;border-radius:8px;border:1px solid #9ab7ad}}
input{{width:100%;box-sizing:border-box;padding:.35rem .55rem;margin-bottom:.55rem}}
button{{background:#125448;color:#fff;padding:.4rem .75rem;margin:0 .3rem .4rem 0;cursor:pointer}}
a{{color:#125448}} small{{display:block}}
header a{{color:inherit}}
</style><header><a href="http://127.0.0.1:47653/" target="_blank" rel="noopener noreferrer" aria-label="Ouvrir Wormhole" title="Ouvrir Wormhole">kOA</a> · {DATA["title"]} · Simulation</header><main>{page}</main></html>"""
        raw = content.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(raw)

    def get_session(self):
        jar = SimpleCookie(self.headers.get("Cookie", ""))
        session_id = jar["clinic_session"].value if "clinic_session" in jar else ""
        session = self.server.sessions.get(session_id)
        if session and session[2] > time.monotonic():
            return session_id, session
        self.server.sessions.pop(session_id, None)
        return session_id, None

    def render(self, session, message=""):
        note = f'<p role="status">{esc(message)}</p>' if message else ""
        if not session:
            return f"""{note}<section><h1>Ouvrir ma file de tâches</h1><form action="/login" method="post">
<label>Courriel Orgo<input name="email" required type="email" autocomplete="username"></label>
<label>Mot de passe<input name="password" required type="password" autocomplete="current-password"></label>
<button>Connexion</button></form></section>"""
        alias, token, _expiry, csrf = session
        hidden = f'<input type="hidden" name="csrf" value="{esc(csrf)}">'
        if alias == "admin":
            items = "".join(f'<button name="scenario" value="{code}">{esc(item["title"])}</button>'
                            for code, item in DATA["scenarios"].items())
            inventory = "".join(f'<li>{esc(item["label"])} · '
                                f'{str(item["minutes"]) + " min" if item["available"] else "indisponible"}</li>'
                                for item in DATA["inventory"].values())
            panel = f'<section><h1>Lancer un scénario</h1><form action="/start" method="post">{hidden}{items}</form></section>'
            panel += f'<section><h2>Examens simulés</h2><ul>{inventory}</ul></section>'
            panel += self.render_episodes()
        else:
            panel = f'<h1>Mes tâches</h1><p>{esc(DATA["employees"][alias]["name"])}</p>'
            rows = self.server.clinic.inbox(alias, token)
            if not rows:
                panel += '<section>Aucune tâche en attente.</section>'
            for row, task in rows:
                buttons = "".join(f'<button name="action" value="{action}">{esc(label)}</button>'
                                  for action, label in self.server.clinic.actions(row, task["status"]).items())
                panel += f"""<article><small>Épisode {esc(row["episode"])}</small><h2>{esc(task["title"])}</h2>
<p>{esc(task["description"])}</p><form method="post" action="/finish">{hidden}
<input type="hidden" name="task" value="{esc(row["task"])}">{buttons}</form></article>"""
        return f'{note}{panel}<p><a href="/">Actualiser la file</a></p><form action="/logout" method="post">{hidden}<button>Déconnexion</button></form>'

    def render_episodes(self):
        clinic = self.server.clinic
        rows = clinic.db.execute("SELECT * FROM episode ORDER BY rowid DESC LIMIT 15").fetchall()
        cards = []
        for row in rows:
            active = clinic.db.execute("SELECT * FROM step WHERE episode=? ORDER BY rowid DESC LIMIT 1",
                                       (row["id"],)).fetchone()
            detail = "Demande en attente"
            if active:
                task = clinic.admin("GET", "/tasks/" + active["task"])
                label = {"PENDING": "À faire", "IN_PROGRESS": "En cours", "COMPLETED": "Terminé",
                         "CANCELLED": "Annulé", "ON_HOLD": "En attente"}
                detail = f'{task["title"]} · {DATA["employees"][active["owner"]]["name"]} · {label.get(task["status"], task["status"])}'
            result = row["result"]
            if not result and row["scenario"] == "CL-S02" and active and active["stage"] == "résultat":
                result = "Tâche hospitalière terminée, résultat attendu."
            cards.append(f'<article><small>Épisode {esc(row["id"])}</small><h3>{esc(DATA["scenarios"][row["scenario"]]["title"])}</h3>'
                         f'<p>{esc(detail)}</p>' + (f'<p>{esc(result)}</p>' if result else "") + '</article>')
        return '<h2>Épisodes récents</h2>' + ''.join(cards) if cards else ""

    def do_GET(self):
        if not self.same_host() or self.path != "/":
            self.respond("<p>Page introuvable.</p>", 404)
            return
        _, session = self.get_session()
        try:
            self.respond(self.render(session, getattr(self.server, "notice", "")))
        except Failure as exc:
            self.respond(self.render(None, str(exc)), exc.status)

    def do_POST(self):
        origin = self.headers.get("Origin")
        if not self.same_host() or (origin and origin != f"http://127.0.0.1:{self.server.server_port}"):
            self.respond("<p>Origine interdite.</p>", 403)
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size < 8192:
                raise Failure(400, "Formulaire invalide.")
            data = {k: v[0] for k, v in parse_qs(self.rfile.read(size).decode()).items()}
            session_id, session = self.get_session()
            if self.path == "/login":
                token, user_id = self.server.clinic.sign_in(data.get("email", ""), data.get("password", ""))
                alias = "admin" if data.get("email", "").lower() == ADMIN else self.server.clinic.identity(user_id)
                if not alias:
                    raise Failure(403, "Ce compte ne fait pas partie de la clinique.")
                self.server.sessions.pop(session_id, None)
                session_id = secrets.token_urlsafe(32)
                session = (alias, token, time.monotonic() + 3600, secrets.token_urlsafe(24))
                self.server.sessions[session_id] = session
                self.respond(self.render(session), cookie=f"clinic_session={session_id}; HttpOnly; SameSite=Strict; Path=/")
                return
            if not session or not secrets.compare_digest(session[3], data.get("csrf", "")):
                raise Failure(403, "Rouvrez votre session.")
            alias, token, _, _ = session
            if self.path == "/logout":
                self.server.sessions.pop(session_id, None)
                self.respond(self.render(None), cookie="clinic_session=; Max-Age=0; HttpOnly; SameSite=Strict; Path=/")
                return
            if self.path == "/start" and alias == "admin" and data.get("scenario") in DATA["scenarios"]:
                identifier = self.server.clinic.start(data["scenario"])
                message = f"Épisode {identifier} lancé. La première tâche est à l’accueil."
            elif self.path == "/finish" and alias != "admin":
                self.server.clinic.finish(alias, token, data.get("task", ""), data.get("action"))
                message = "Action enregistrée dans Orgo."
            else:
                raise Failure(404, "Action indisponible.")
            self.respond(self.render(session, message))
        except Failure as exc:
            self.respond(f'<p>{esc(exc)}</p><a href="/">Retour à la file</a>', exc.status)
        except (KeyError, ValueError):
            self.respond('<p>Formulaire invalide.</p><a href="/">Retour</a>', 400)


class ClinicServer(HTTPServer):
    def __init__(self, port, clinic, publisher):
        super().__init__(("127.0.0.1", port), Handler)
        self.clinic = clinic
        self.publisher = publisher
        self.timeout = 1
        self.sessions = {}
        self.next_refresh = 0
        self.notice = ""

    def service_actions(self):
        now = time.monotonic()
        if now < self.next_refresh:
            return
        self.next_refresh = now + 5
        self.sessions = {key: session for key, session in self.sessions.items() if session[2] > now}
        try:
            self.clinic.reconcile()
            if self.publisher:
                self.publisher.publish()
            self.notice = ""
        except (Failure, RuntimeError, KeyError, ValueError) as exc:
            notice = f"Synchronisation en attente · {exc}"
            if self.notice != notice:
                print(notice, flush=True)
            self.notice = notice


def main():
    parser = argparse.ArgumentParser(description="Simulation locale de la Clinique des Érables.")
    parser.add_argument("--orgo", default="http://127.0.0.1:21211/api/v3")
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--port", type=int, default=21212)
    parser.add_argument("--kor-bindings", type=Path)
    parser.add_argument("--worlds", help="API Worlds de développement sur 127.0.0.1")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--seed-only", action="store_true")
    mode.add_argument("--skip-seed", action="store_true")
    args = parser.parse_args()
    password = os.environ.get("CLINIQUE_ADMIN_PASSWORD")
    if not password:
        parser.error("CLINIQUE_ADMIN_PASSWORD est requis.")
    clinic = Clinic(args.orgo, args.directory, password)
    if not args.skip_seed:
        clinic.seed()
        if args.worlds:
            clinic.register_world(args.worlds)
    print(f"Comptes de démonstration · {clinic.accounts_path}", flush=True)
    if not args.seed_only:
        publisher = KorPublisher(clinic, args.kor_bindings) if args.kor_bindings else None
        print(f"Clinique · http://127.0.0.1:{args.port}/", flush=True)
        with ClinicServer(args.port, clinic, publisher) as server:
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
