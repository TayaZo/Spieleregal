#!/usr/bin/env python3
"""Gleicht data/games.json mit der BGG-Sammlung ab und lädt fehlende Cover.

Aufruf:
  python scripts/update_bgg.py            # Sammlung abgleichen (braucht BGG_TOKEN) + Cover
  python scripts/update_bgg.py --covers   # nur fehlende Cover laden (kein Token nötig)

Was von Hand in games.json geändert wurde (Titel, Beschreibung, Ausgabe, Tags),
wird bei bestehenden Spielen nie überschrieben. Aktualisiert werden nur
BGG-Bewertung und Komplexität; neue Spiele werden ergänzt, verkaufte entfernt.
"""
import datetime, html, io, json, os, re, sys, time, urllib.request, urllib.error
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mechanics_de import MECH_DE, SKIP as MECH_SKIP

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data", "games.json")
COVERS = os.path.join(ROOT, "covers")
USER = os.environ.get("BGG_USER", "HendrikWilhelm")
TOKEN = os.environ.get("BGG_TOKEN", "").strip()
API = "https://boardgamegeek.com/xmlapi2/"
REMOVE_AFTER = 3  # so viele Abgleiche in Folge muss ein Spiel fehlen, bevor es entfernt wird

CAT = {"Abstract Strategy":"Abstrakt","Action / Dexterity":"Geschicklichkeit","Adventure":"Abenteuer","Age of Reason":"Aufklärung",
 "American West":"Wilder Westen","Ancient":"Antike","Animals":"Tiere","Arabian":"Orient","Bluffing":"Bluff","Card Game":"Kartenspiel",
 "Children's Game":"Kinderspiel","City Building":"Städtebau","Civilization":"Zivilisation","Collectible Components":"LCG",
 "Comic Book / Strip":"Comic","Deduction":"Deduktion","Dice":"Würfel","Economic":"Wirtschaft","Educational":"Lernspiel",
 "Environmental":"Natur & Umwelt","Exploration":"Erkundung","Fantasy":"Fantasy","Farming":"Landwirtschaft","Fighting":"Kampf",
 "Horror":"Horror","Humor":"Humor","Industry / Manufacturing":"Industrie","Math":"Rechnen","Mature / Adult":"Ab 18","Maze":"Labyrinth",
 "Medical":"Medizin","Medieval":"Mittelalter","Memory":"Gedächtnis","Miniatures":"Miniaturen","Murder / Mystery":"Krimi",
 "Mythology":"Mythologie","Nautical":"Seefahrt","Negotiation":"Verhandeln","Number":"Zahlen","Party Game":"Partyspiel",
 "Political":"Politik","Post-Napoleonic":"19. Jahrhundert","Prehistoric":"Urzeit","Puzzle":"Puzzle","Racing":"Rennen",
 "Real-time":"Echtzeit","Renaissance":"Renaissance","Science Fiction":"Science-Fiction","Spies / Secret Agents":"Agenten",
 "Space Exploration":"Weltraum","Sports":"Sport","Territory Building":"Gebietsaufbau","Travel":"Reisen","Trivia":"Quiz",
 "Wargame":"Kriegsspiel","Word Game":"Wortspiel","Zombies":"Zombies","Pirates":"Piraten","Trains":"Eisenbahn","Transportation":"Transport",
 "Space":"Weltraum","Spies":"Agenten","Novel-based":"Romanvorlage","Movies / TV / Radio theme":"Film & TV","Video Game Theme":"Videospiel",
 "Music":"Musik","Religious":"Religion","Mafia":"Mafia","Napoleonic":"Napoleonisch","World War II":"2. Weltkrieg","Video Game Theme":"Videospiel"}
LANG = {"English":"Englisch","German":"Deutsch","French":"Französisch","Spanish":"Spanisch","Italian":"Italienisch","Dutch":"Niederländisch",
        "Polish":"Polnisch","Multilingual":"mehrsprachig","Language Independent":"sprachneutral","No necessary in-game text":"sprachneutral"}


def get(url, tries=8):
    req = urllib.request.Request(url, headers={"User-Agent": "spieleregal-sync", **({"Authorization": "Bearer " + TOKEN} if TOKEN else {})})
    for i in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
                if r.status == 202:  # BGG bereitet die Antwort noch vor
                    time.sleep(5 + 3 * i); continue
                return body
        except urllib.error.HTTPError as e:
            if e.code in (202, 429, 500, 502, 503):
                time.sleep(5 + 5 * i); continue
            raise
    raise RuntimeError("BGG antwortet nicht: " + url)


def collection(subtype):
    q = f"collection?username={USER}&own=1&version=1&subtype={subtype}"
    if subtype == "boardgame":
        q += "&excludesubtype=boardgameexpansion"
    root = ET.fromstring(get(API + q))
    if root.tag != "items":
        raise RuntimeError("Unerwartete Antwort von BGG: " + ET.tostring(root)[:300].decode("utf-8", "replace"))
    out = {}
    for it in root.findall("item"):
        oid = int(it.get("objectid"))
        name = (it.findtext("name") or "").strip()
        ed = ""
        v = it.find("version/item")
        if v is not None:
            langs = [LANG.get(l.get("value"), l.get("value")) for l in v.findall("link[@type='language']")]
            pubs = [p.get("value") for p in v.findall("link[@type='boardgamepublisher']")]
            ed = ", ".join(dict.fromkeys(langs)) + (f" ({pubs[0]})" if pubs else "")
        comment = (it.findtext("comment") or "").strip()
        out.setdefault(oid, {"name": name, "edition": ed or comment, "copies": 0})
        out[oid]["copies"] += 1
    return out


def things(ids):
    res = {}
    ids = list(ids)
    for i in range(0, len(ids), 20):
        root = ET.fromstring(get(API + "thing?stats=1&id=" + ",".join(map(str, ids[i:i + 20]))))
        for it in root.findall("item"):
            res[int(it.get("id"))] = it
        time.sleep(2)
    return res


def val(it, path, cast=float, default=0):
    e = it.find(path)
    try:
        return cast(e.get("value")) if e is not None else default
    except (TypeError, ValueError):
        return default


def best_players(it):
    ps = it.find("poll-summary[@name='suggested_numplayers']/result[@name='bestwith']")
    if ps is None:
        return ""
    nums = re.findall(r"\d+(?:\s*[–-]\s*\d+)?\+?", ps.get("value", ""))
    return ",".join(n.replace(" ", "").replace("–", "-") for n in nums)


def short_desc(raw):
    t = html.unescape(html.unescape(raw or "")).replace("\n", " ")
    t = re.sub(r"\s+", " ", t).strip()
    sents = re.split(r"(?<=[.!?])\s+", t)
    out = ""
    for s in sents:
        if len(out) + len(s) > 330 and out:
            break
        out += (" " if out else "") + s
    return out[:400]


def new_game(oid, it, coll, today):
    names = it.findall("name")
    primary = next((n.get("value") for n in names if n.get("type") == "primary"), "")
    cats = [l.get("value") for l in it.findall("link[@type='boardgamecategory']")]
    mechs = [l.get("value") for l in it.findall("link[@type='boardgamemechanic']")]
    tags = (["semi-kooperativ"] if "Semi-Cooperative Game" in mechs else []) + (["Teams"] if "Team-Based Game" in mechs else [])
    tags += [CAT.get(c, c) for c in cats[:3]]
    ed = coll["edition"]
    if coll["copies"] > 1:
        ed = f"{coll['copies']} Exemplare" + (": " + ed if ed else "")
    return {
        "id": oid, "title": coll["name"] or primary, "bgg": primary, "year": val(it, "yearpublished", int),
        "players": [val(it, "minplayers", int), val(it, "maxplayers", int)],
        "time": [val(it, "minplaytime", int), val(it, "maxplaytime", int)], "age": val(it, "minage", int),
        "rating": round(val(it, "statistics/ratings/average"), 2), "weight": round(val(it, "statistics/ratings/averageweight"), 2),
        "best": best_players(it), "coop": "Cooperative Game" in mechs, "tags": tags,
        "mechanics": list(dict.fromkeys(MECH_DE.get(m, m) for m in mechs if m not in MECH_SKIP and m != "Cooperative Game")),
        "mechText": "",
        "desc": short_desc(it.findtext("description")), "descLang": "en", "edition": ed,
        "expansions": [], "image": (it.findtext("image") or "").strip(), "added": today,
    }


def sync(data):
    today = datetime.date.today().isoformat()
    games = {g["id"]: g for g in data["games"]}
    base = collection("boardgame")
    time.sleep(3)
    exps = collection("boardgameexpansion")
    if len(base) < 0.5 * len(games):
        raise SystemExit(f"Nur {len(base)} Spiele von BGG erhalten (bisher {len(games)}) – breche zur Sicherheit ab.")

    changed = False
    # Nicht mehr in der Sammlung: erst nach mehreren Abgleichen in Folge löschen,
    # damit eine unvollständige BGG-Antwort keine Spiele (samt Beschreibungen) entfernt.
    removed = []
    for gid in list(games):
        g = games[gid]
        if gid in base:
            if g.pop("missing", None) is not None:
                changed = True
            continue
        g["missing"] = g.get("missing", 0) + 1; changed = True
        if g["missing"] >= REMOVE_AFTER:
            removed.append(g["title"]); del games[gid]

    new_ids = [i for i in base if i not in games]
    # Bewertungen der bestehenden Spiele auffrischen + neue Spiele holen
    info = things(list(base) + [e for e in exps])
    for gid in new_ids:
        if gid in info:
            games[gid] = new_game(gid, info[gid], base[gid], today); changed = True
    for gid, g in games.items():
        it = info.get(gid)
        if it is None:
            continue
        r = round(val(it, "statistics/ratings/average"), 2); w = round(val(it, "statistics/ratings/averageweight"), 2)
        if r and abs(r - g.get("rating", 0)) >= 0.05:
            g["rating"] = r; changed = True
        if w and abs(w - g.get("weight", 0)) >= 0.05:
            g["weight"] = w; changed = True

    # Erweiterungen dem Grundspiel zuordnen – nur neue, bestehende Zuordnungen bleiben unangetastet
    known = {x["id"] for g in games.values() for x in g.get("expansions", [])}
    for eid, e in exps.items():
        if eid in known:
            continue
        it = info.get(eid)
        parents = [int(l.get("id")) for l in it.findall("link[@type='boardgameexpansion'][@inbound='true']")] if it is not None else []
        parent = next((p for p in parents if p in games), None)
        if parent is None:
            continue
        games[parent].setdefault("expansions", []).append({"id": eid, "title": e["name"]})
        known.add(eid); changed = True
    if exps:  # leere Antwort nicht als „alle verkauft“ werten
        for g in games.values():
            before = len(g.get("expansions", []))
            g["expansions"] = [x for x in g.get("expansions", []) if x["id"] in exps]
            changed |= len(g["expansions"]) != before

    data["games"] = list(games.values())
    print(f"Neu: {len(new_ids)}  Entfernt: {len(removed)} {removed}  Vorgemerkt: {[g['title'] for g in games.values() if g.get('missing')]}")
    return changed


def fetch_covers(data):
    from PIL import Image
    os.makedirs(COVERS, exist_ok=True)
    n = 0
    for g in data["games"]:
        path = os.path.join(COVERS, f"{g['id']}.jpg")
        if os.path.exists(path) or not g.get("image"):
            continue
        try:
            im = Image.open(io.BytesIO(get(g["image"]))).convert("RGB")
            im.thumbnail((480, 480), Image.LANCZOS)
            im.save(path, "JPEG", quality=82, optimize=True, progressive=True)
            n += 1
        except Exception as ex:  # einzelnes Cover darf scheitern
            print("Cover fehlgeschlagen:", g["title"], ex)
        time.sleep(0.3)
    print(f"{n} Cover geladen")
    return n > 0


def main():
    data = json.load(open(DATA, encoding="utf-8"))
    changed = False
    if "--covers" not in sys.argv:
        if not TOKEN:
            print("Kein BGG_TOKEN gesetzt – überspringe Sammlungs-Abgleich.")
        else:
            changed = sync(data)
    if changed:
        data["updated"] = datetime.date.today().isoformat()
        data["games"].sort(key=lambda g: g["title"].lower())
        with open(DATA, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
            f.write("\n")
    fetch_covers(data)


if __name__ == "__main__":
    main()
