import json
import os
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# Zuverlässige RSS-Feeds (Überregional + Regional Hunsrück / Trier / RLP)
FEEDS = [
    ("Tagesschau", "https://www.tagesschau.de/infoservices/alle-meldungen-100~rss2.xml"),
    ("Heise Tech", "https://www.heise.de/rss/heise-top-atom.xml"),
    ("Deutschlandfunk", "https://news.google.com/rss/search?q=" + urllib.parse.quote(
        "site:deutschlandfunk.de"
    ) + "&hl=de&gl=DE&ceid=DE:de"),
    ("SWR Aktuell RLP", "https://news.google.com/rss/search?q=" + urllib.parse.quote(
        "site:swr.de/swraktuell/rheinland-pfalz"
    ) + "&hl=de&gl=DE&ceid=DE:de"),
    ("Regional Hunsrück & Trier", "https://news.google.com/rss/search?q=" + urllib.parse.quote(
        'Hunsrück OR "Rhein-Hunsrück" OR Simmern OR Kastellaun OR Kirchberg OR "Idar-Oberstein" OR "Bad Kreuznach" OR Mosel OR Morbach OR Sohren OR Hahn OR Trier OR "Trier-Saarburg" OR Bernkastel OR Wittlich'
    ) + "&hl=de&gl=DE&ceid=DE:de"),
]

# Bewährte, schnelle Modelle in sinnvoller Reihenfolge
PREFERRED_MODELS = [
    "models/gemini-3.5-flash-lite",
    "models/gemini-2.5-flash-lite",
    "models/gemini-3.5-flash",
    "models/gemini-2.5-flash",
    "models/gemini-3.6-flash",
    "models/gemini-3.1-flash-lite",
    "models/gemini-3.7-flash",
    "models/gemini-3.8-flash",
]

def fetch_feed(name, url, limit=16):
    items = []
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 PfefferNewsBot/1.0"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read()
        root = ET.fromstring(data)

        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            desc = (item.findtext("description") or "").strip()[:260]
            if title:
                items.append(f"[{name}] {title} | {desc} | Link: {link}")

        if not items:
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            for entry in root.findall("atom:entry", ns)[:limit]:
                title = (entry.findtext("atom:title", default="", namespaces=ns) or "").strip()
                link_el = entry.find("atom:link", ns)
                link = link_el.attrib.get("href", "") if link_el is not None else ""
                if title:
                    items.append(f"[{name}] {title} | Link: {link}")
    except Exception as e:
        print(f"Warnung bei {name}: {e}")
    return items

all_headlines = []
for name, url in FEEDS:
    all_headlines.extend(fetch_feed(name, url))

print(f"Gesammelte Schlagzeilen: {len(all_headlines)}")

prompt = f"""
Du bist die ruhige, sachliche Redaktion der Nachrichten-App "PfefferNews".
Erstelle aus den folgenden aktuellen Schlagzeilen der letzten 24 Stunden EIN kompaktes, ausgewogenes Tages-Briefing ohne Clickbait, ohne Dramatisierung und ohne doppelte Themen.

Wähle insgesamt 24 bis 28 Meldungen aus, idealerweise so verteilt:
- 6 bis 8 Meldungen für "Regional" (Hunsrück, Rhein-Hunsrück, Birkenfeld/Idar-Oberstein, Bad Kreuznach, Mosel, Trier, Rheinland-Pfalz)
- 4 bis 6 Meldungen für "Politik"
- 4 bis 5 Meldungen für "Wirtschaft"
- 4 bis 5 Meldungen für "Technik"
- 4 bis 5 Meldungen für "Wissen & Alltag"

Antworte AUSSCHLIESSLICH mit einem validen JSON-Objekt in genau diesem Format:
{{
  "datum": "{datetime.now().strftime('%d.%m.%Y')}",
  "meldungen": [
    {{
      "id": "kurze-eindeutige-id",
      "titel": "Ruhige, sachliche Überschrift",
      "zusammenfassung": "Genau 1 bis 2 kurze, neutrale Sätze ohne Wertung.",
      "thema": "Regional" | "Politik" | "Wirtschaft" | "Technik" | "Wissen & Alltag",
      "stimmung": "gut" | "neutral" | "belastend",
      "quelle": "Name der Quelle",
      "url": "Original-Link"
    }}
  ]
}}

Schlagzeilen:
{chr(10).join(all_headlines)}
"""

api_key = os.environ["GEMINI_API_KEY"]

payload = json.dumps({
    "contents": [{"parts": [{"text": prompt}]}],
    "generationConfig": {"responseMimeType": "application/json"}
}).encode("utf-8")

result = None
for model_name in PREFERRED_MODELS:
    try:
        print(f"Versuche Modell: {model_name} ...")
        api_url = f"https://generativelanguage.googleapis.com/v1beta/{model_name}:generateContent?key={api_key}"
        req = urllib.request.Request(api_url, data=payload, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        print(f"Erfolg mit: {model_name}")
        break
    except Exception as e:
        print(f"Überspringe {model_name}: {e}")

if result is None:
    raise RuntimeError("Kein Modell konnte die Anfrage rechtzeitig verarbeiten.")

text = result["candidates"][0]["content"]["parts"][0]["text"].strip()
news_data = json.loads(text)
news_data["generiert_am"] = datetime.now(timezone.utc).isoformat()

with open("heute.json", "w", encoding="utf-8") as f:
    json.dump(news_data, f, ensure_ascii=False, indent=2)

print(f"Fertig! {len(news_data.get('meldungen', []))} Meldungen in heute.json gespeichert.")
