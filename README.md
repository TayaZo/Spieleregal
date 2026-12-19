# Hendriks Spieleregal

Die Brettspielsammlung als Web-App: durchsuchen, filtern, Spieleabend planen.
Sie lässt sich auf dem Handy oder Tablet zum Startbildschirm hinzufügen und funktioniert danach auch offline.

## Neue Spiele eintragen

**Automatisch (empfohlen):** Trag das Spiel ganz normal in deiner BGG-Sammlung als „Besitze ich“ ein.
Jede Nacht gleicht GitHub die Sammlung ab und ergänzt neue Spiele samt Cover, Spielerzahl, Bewertung und Komplexität.
Verkaufte Spiele, die du auf BGG entfernst, verschwinden ebenfalls. Erweiterungen werden ihrem Grundspiel zugeordnet.

- **Ausgabe/Sprache:** Wähle auf BGG beim Sammlungseintrag die passende *Version* (z. B. „German edition, Feuerland“).
  Ohne Version wird der öffentliche Kommentar übernommen.
- **Titel:** Mit gewählter Version erscheint meist der deutsche Titel, sonst der BGG-Titel.
- **Beschreibung:** Neue Spiele bekommen zunächst die gekürzte englische BGG-Beschreibung.
- **Sofort statt nachts:** Reiter *Actions* → *BGG-Abgleich* → *Run workflow*.

**Von Hand:** In `data/games.json` lassen sich Titel, Beschreibung (`desc`, dazu `"descLang": "de"`), Mechanik-Satz (`mechText`),
Ausgabe (`edition`) und Tags direkt auf github.com bearbeiten (Stift-Symbol). Diese Änderungen überschreibt der Abgleich nie.

## Einmalige Einrichtung

1. *Settings → Pages → Source:* **GitHub Actions**.
2. *Settings → Secrets and variables → Actions → New repository secret:* Name `BGG_TOKEN`, Wert = dein BGG-Zugangsschlüssel
   (beantragen unter https://boardgamegeek.com/applications). Ohne Schlüssel läuft alles außer dem automatischen Abgleich.

## Aufbau

- `index.html` – die App (Seite, Filter, Spieleabend-Modus)
- `data/games.json` – alle Spieldaten
- `covers/` – Cover (werden automatisch geladen)
- `sw.js`, `manifest.webmanifest`, `icons/` – Installierbarkeit und Offline-Betrieb
- `scripts/update_bgg.py`, `.github/workflows/bgg-abgleich.yml` – nächtlicher BGG-Abgleich und Veröffentlichung

Spieldaten, Cover und Bewertungen stammen von [BoardGameGeek](https://boardgamegeek.com).
