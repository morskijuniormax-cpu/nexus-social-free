"""Generator für originale deutsche Kurzgeschichten (ohne KI-API).

Jede Story wird aus eigenen, handgeschriebenen Bausteinen kombiniert.
Der Zufall ist über einen Seed steuerbar (Standard: Datum + Index),
damit jeder Tag neue, aber reproduzierbare Storys liefert.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

# Getrennte Listen, damit Pronomen (sie/er) in den Texten immer stimmen.
FEMALE = ["Lena", "Mira", "Hanna", "Clara", "Ida", "Paula", "Greta", "Frieda"]
MALE = ["Jonas", "Felix", "Theo", "Noah", "Emil", "Ben", "Luca", "Anton"]
CITIES = ["Hamburg", "Leipzig", "Köln", "Freiburg", "Rostock", "Kassel",
          "Regensburg", "Bremen", "Dresden", "Münster", "Lübeck", "Erfurt"]
PLACES = ["in einer alten Buchhandlung", "auf dem letzten Bahnsteig",
          "in einem verlassenen Waschsalon", "auf dem Dach eines Parkhauses",
          "in einem Café, das nachts geöffnet hat", "in der Straßenbahn Linie 4",
          "in einem Hinterhof voller Fahrräder", "am Ufer eines stillen Kanals"]
TIMES = ["kurz nach Mitternacht", "an einem verregneten Dienstag",
         "um 5:47 Uhr morgens", "an einem stillen Sonntagabend",
         "in der Nacht vor ihrem Geburtstag", "mitten im ersten Schnee"]


@dataclass
class Story:
    title: str
    genre: str
    sentences: list[str]
    hashtags: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return " ".join(self.sentences)

    @property
    def slug(self) -> str:
        s = self.title.lower()
        for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
            s = s.replace(a, b)
        return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]


def _mystery(r: random.Random) -> Story:
    n, c, p, t = r.choice(FEMALE), r.choice(CITIES), r.choice(PLACES), r.choice(TIMES)
    obj = r.choice(["einen Brief ohne Absender", "einen alten Schlüssel",
                    "eine Polaroid-Kamera", "ein Notizbuch mit ihrem Namen",
                    "eine Taschenuhr, die rückwärts läuft"])
    twist = r.choice([
        "Der Brief war in ihrer eigenen Handschrift geschrieben – datiert auf morgen.",
        "Auf dem letzten Foto im Stapel stand sie selbst, genau an dieser Stelle, genau in dieser Sekunde.",
        "Jede Seite beschrieb einen Tag ihres Lebens. Die letzte Seite war leer, bis auf ein einziges Wort: Dreh dich um.",
        "Als sie die Uhr anhielt, blieb auch der Regen draußen in der Luft stehen.",
    ])
    end = r.choice([
        "Sie drehte sich um. Da war niemand. Nur eine Tür, die vorher nicht da gewesen war.",
        "Seitdem kommt sie jede Nacht zurück. Und jede Nacht liegt dort etwas Neues.",
        "Am nächsten Morgen war alles verschwunden. Nur der Geruch von Regen blieb in ihrer Jacke.",
    ])
    title = r.choice(["Der Fund um Mitternacht", "Was niemand sehen sollte",
                      "Die Tür, die nicht da war", "Ein Brief von morgen"])
    s = [f"{n} lebt seit drei Jahren in {c}, und eigentlich passiert ihr nie etwas Seltsames.",
         f"Bis {t}.", f"Sie war {p}, als sie {obj} fand.",
         "Niemand sonst schien es zu bemerken.",
         "Sie nahm es mit nach Hause und konnte die ganze Nacht nicht schlafen.",
         twist, end]
    return Story(title, "Mystery", s, ["#mystery", "#kurzgeschichte", "#gänsehaut"])


def _motivation(r: random.Random) -> Story:
    n, c = r.choice(MALE), r.choice(CITIES)
    goal = r.choice(["einen Marathon laufen", "ein eigenes Café eröffnen",
                     "Klavier spielen lernen", "ein Buch schreiben",
                     "mit fünfzig noch einmal studieren"])
    fail = r.choice(["Alle lachten, als er davon erzählte.",
                     "Der erste Versuch scheiterte nach nur zwei Wochen.",
                     "Sein Konto war leer, und die Zweifel waren laut."])
    habit = r.choice(["jeden Tag nur zehn Minuten", "jeden Morgen eine einzige Seite",
                      "jeden Abend einen kleinen Schritt"])
    end = r.choice([
        "Nicht, weil er besonders talentiert war. Sondern weil er nicht aufgehört hat.",
        "Der größte Schritt war nicht das Ziel. Es war der Tag, an dem er angefangen hat.",
        "Und vielleicht ist heute genau der Tag, an dem du anfängst.",
    ])
    title = r.choice(["Zehn Minuten am Tag", "Der Tag, an dem er anfing",
                      "Alle haben gelacht", "Klein anfangen"])
    s = [f"{n} aus {c} wollte schon immer {goal}.", fail,
         "Jeder andere hätte an diesem Punkt aufgegeben.",
         f"Doch {n} machte etwas anderes: {habit}.",
         "Niemand sah die kleinen Fortschritte. Wochen wurden zu Monaten.",
         f"Ein Jahr später hat {n} es geschafft.", end]
    return Story(title, "Motivation", s, ["#motivation", "#mindset", "#dranbleiben"])


def _scifi(r: random.Random) -> Story:
    n = r.choice(FEMALE)
    year = r.choice([2089, 2147, 2311, 2460])
    tech = r.choice(["Erinnerungen wie Musik abspielen", "Träume in Wolken projizieren",
                     "mit ihrem jüngeren Ich telefonieren", "Gefühle als Farbe sehen"])
    rule = r.choice(["Nur eine Sache war verboten.", "Es gab nur eine Regel.",
                     "Doch es gab einen Haken."])
    twist = r.choice([
        f"{n} brach die Regel – und hörte zum ersten Mal eine Stimme, die nicht von dieser Welt war.",
        f"Als {n} es trotzdem versuchte, antwortete jemand. Jemand, der sie seit hundert Jahren gesucht hatte.",
        f"{n} tat es trotzdem. Und auf einmal war die Stadt um sie herum vollkommen still.",
    ])
    end = r.choice(["Die Stimme sagte nur: Endlich. Wir haben auf dich gewartet.",
                    "Seitdem schaut sie jede Nacht in den Himmel. Und der Himmel schaut zurück.",
                    "Am nächsten Morgen fehlte in allen Archiven ein einziger Tag."])
    title = r.choice([f"Im Jahr {year}", "Die verbotene Frequenz", "Das letzte Signal"])
    s = [f"Im Jahr {year} kann jeder Mensch {tech}.",
         "Es ist so normal geworden wie Zähneputzen.", rule,
         "Niemand durfte die Verbindung nach Mitternacht öffnen.",
         f"{n} hatte sich immer daran gehalten. Bis heute.", twist, end]
    return Story(title, "Sci-Fi", s, ["#scifi", "#zukunft", "#kurzgeschichte"])


def _alltag(r: random.Random) -> Story:
    n, c = r.choice(FEMALE), r.choice(CITIES)
    act = r.choice(["ließ jeden Tag einen Zettel an einer Parkbank liegen",
                    "bezahlte heimlich den Kaffee für den nächsten Gast",
                    "goss die Blumen auf dem Balkon gegenüber, ohne zu fragen"])
    reveal = r.choice([
        "Eines Tages lag dort ein Zettel zurück. Darauf stand: Du hast mein Jahr gerettet.",
        "Monate später stand eine fremde Frau vor ihrer Tür und weinte vor Dankbarkeit.",
        "Irgendwann machte die halbe Straße mit, ohne dass jemand wusste, wer angefangen hatte.",
    ])
    title = r.choice(["Der Zettel auf der Bank", "Eine kleine Geste",
                      "Niemand wusste, wer es war"])
    s = [f"In einer ruhigen Straße in {c} wohnt {n}.",
         "Ein ganz normaler Mensch mit einem ganz normalen Job.",
         f"Doch {n} {act}.", "Ohne Namen. Ohne etwas zu erwarten.",
         "Jahrelang passierte nichts.", reveal,
         "Manchmal verändern die kleinsten Dinge am meisten."]
    return Story(title, "Alltag", s, ["#geschichte", "#menschlichkeit", "#gutetat"])


GENRES = [_mystery, _motivation, _scifi, _alltag]


def generate_story(seed: str) -> Story:
    r = random.Random(seed)
    return r.choice(GENRES)(r)
