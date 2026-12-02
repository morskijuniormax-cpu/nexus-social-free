"""Generator für originale deutsche Storys (60–90 Sekunden), ohne KI-API.

Aufbau jeder Story (dramaturgisch):
  hook      – starker erster Satz, der sofort neugierig macht
  aufbau    – Figur, Ort, Ausgangslage
  spannung  – Spannungsaufbau in mehreren Schritten
  wendung   – überraschende Wendung
  abschluss – passendes Ende + kurzer Schlussgedanke

Alle Texte sind eigene, handgeschriebene Bausteine. Jeder Plot hat mehrere
Varianten pro Abschnitt; dazu kommen wechselnde Namen, Orte und Details.
Der Zufall ist über einen Seed steuerbar (Datum + Index) und damit reproduzierbar.
"""
from __future__ import annotations

import random
import re
from dataclasses import dataclass, field

FEMALE = ["Lena", "Mira", "Hanna", "Clara", "Ida", "Paula", "Greta", "Frieda",
          "Nele", "Lotte", "Romy", "Elif"]
MALE = ["Jonas", "Felix", "Theo", "Noah", "Emil", "Ben", "Luca", "Anton",
        "Karl", "Milan", "Oskar", "Jakob"]
CITIES = ["Hamburg", "Leipzig", "Köln", "Freiburg", "Rostock", "Kassel", "Regensburg",
          "Bremen", "Dresden", "Münster", "Lübeck", "Erfurt", "Konstanz", "Görlitz"]
TIMES = ["An einem verregneten Dienstag", "Kurz nach Mitternacht", "An einem stillen Sonntagabend",
         "Mitten im ersten Schnee", "In der Nacht vor ihrem Geburtstag", "Um 5:47 Uhr morgens"]
JOBS_M = ["Busfahrer", "Uhrmacher", "Lehrer", "Bäcker", "Archivar", "Nachtwächter"]
JOBS_F = ["Krankenschwester", "Bibliothekarin", "Floristin", "Postbotin", "Tierpflegerin"]
GOALS = ["einen Marathon laufen", "Klavier spielen lernen", "ein Buch schreiben",
         "ein eigenes Café eröffnen", "noch einmal studieren"]
DREAMS = ["Illustratorin werden", "als Fotografin arbeiten", "ein eigenes Modelabel gründen",
          "Bücher für Kinder schreiben"]
YEARS = ["2089", "2147", "2311", "2460"]
AGES = ["vierzig", "zweiundfünfzig", "dreiundsechzig"]

SECTIONS = ["hook", "aufbau", "spannung", "wendung", "abschluss"]


@dataclass
class Story:
    title: str
    genre: str
    sections: list[tuple[str, list[str]]]
    hashtags: list[str] = field(default_factory=list)

    @classmethod
    def from_sentences(cls, title: str, genre: str, sentences: list[str], hashtags=None) -> "Story":
        """Für Storys ohne Abschnitte (z. B. die Kurzfassung): automatisch aufteilen."""
        n = len(sentences)
        cut = [0, 1, max(2, n // 3), max(3, 2 * n // 3), max(4, n - 1), n]
        secs = [(SECTIONS[i], sentences[cut[i]:cut[i + 1]]) for i in range(5)]
        return cls(title, genre, [s for s in secs if s[1]], list(hashtags or []))

    @property
    def sentences(self) -> list[str]:
        return [s for _, part in self.sections for s in part]

    @property
    def text(self) -> str:
        return " ".join(self.sentences)

    @property
    def words(self) -> int:
        return len(self.text.split())

    @property
    def slug(self) -> str:
        s = self.title.lower()
        for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
            s = s.replace(a, b)
        return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ0-9„])", text.strip())
    return [p.strip() for p in parts if p.strip()]


# --------------------------------------------------------------------------
# Plots. Jeder Plot: gender, titles, hooks[], aufbau[], spannung[], aufloesung[]
# "aufloesung" = (wendung, abschluss) als zusammengehöriges Paar, damit
# das Ende immer logisch zur Wendung passt.
# Platzhalter: {n} Name, {city}, {time}, {job}, {goal}, {dream}, {year}, {age}
# --------------------------------------------------------------------------
PLOTS: list[dict] = [
    # ---------------------------------------------------------------- MYSTERY
    dict(genre="Mystery", gender="f", tags=["#mystery", "#kurzgeschichte", "#gänsehaut"],
         titles=["Ein Brief von morgen", "Der graue Umschlag", "Die eigene Handschrift"],
         hooks=["Was würdest du tun, wenn du einen Brief bekommst, den du selbst geschrieben hast? Das Problem ist nur: Du schreibst ihn erst morgen.",
                "Dieser Brief hätte nicht existieren dürfen. Denn er war auf den Tag nach heute datiert."],
         aufbau=["{n} wohnt seit drei Jahren in {city}, in einer Altbauwohnung mit knarrenden Dielen und einem Briefkasten, der fast immer leer ist. {time} lag dort plötzlich ein grauer Umschlag. Kein Absender, keine Briefmarke. Nur ihr Name, geschrieben in ihrer eigenen Handschrift."],
         spannung=["Zuerst lachte sie. Bestimmt ein Scherz von ihrer Schwester. Doch dann las sie die erste Zeile: Geh morgen nicht über die Brücke. Darunter standen Dinge, die niemand wissen konnte. Der Name ihres ersten Hundes. Das Versteck unter der losen Fliese im Bad. Und ganz unten ein Datum. Morgen.",
                   "Mit zitternden Fingern öffnete sie den Umschlag. Darin lag eine Liste. Sieben Dinge, die morgen passieren würden. Um acht Uhr fällt der Strom aus. Um zehn fragt ein Fremder nach dir. Um zwölf ruft jemand an, den du seit Jahren vermisst. Sie legte den Brief weg und versuchte zu schlafen. Um acht Uhr am nächsten Morgen ging das Licht aus."],
         aufloesung=[("Den ganzen Tag hielt sie sich an jede Zeile. Und alles traf ein, Wort für Wort. Am Abend las sie den Brief ein letztes Mal. Erst jetzt bemerkte sie den winzigen Satz am Rand: Morgen schreibst du mich ab. Damit du mich gestern bekommst.",
                      "{n} hat den Brief bis heute aufbewahrt, in einer Kiste unter ihrem Bett. Sie hat ihn nie abgeschrieben. Und trotzdem liegt jedes Jahr am selben Tag ein neuer Umschlag im Briefkasten."),
                     ("Am Abend klingelte es an der Tür. Draußen stand niemand. Nur ein zweiter Umschlag lag auf der Fußmatte. Diesmal war die Handschrift älter, zittriger, als hätte sie jemand nach vielen Jahren geschrieben. Darauf stand: An mich selbst. Lies mich erst, wenn du alles verstanden hast.",
                      "Seitdem prüft {n} jeden Morgen zweimal den Briefkasten. Meistens ist er leer. Den zweiten Umschlag hat sie bis heute nicht geöffnet. Denn sie hat das Gefühl, dass sie noch längst nicht alles verstanden hat.")],
         closings=["Manche Fragen sollte man besser nicht beantworten.", "Und was hättest du getan?"]),
    dict(genre="Mystery", gender="m", tags=["#mystery", "#rätsel", "#kurzgeschichte"],
         titles=["Die grüne Tür", "Die Tür im Treppenhaus", "Siebzehn Stufen"],
         hooks=["In dem Haus, in dem {n} wohnt, gibt es eine Tür, die es gestern noch nicht gab.",
                "Siebzehn Jahre lang ist {n} jeden Tag dieselbe Treppe hinaufgestiegen. Gestern hat er eine Tür entdeckt, die nie dort war."],
         aufbau=["{n} arbeitet als {job} in {city} und ist ein Mensch, der Ordnung liebt. Er zählt Stufen, er zählt Schritte, er merkt sich jede Kleinigkeit. Deshalb fiel es ihm sofort auf. Im dritten Stock, zwischen Wohnung sieben und Wohnung acht, war plötzlich eine schmale, grüne Tür."],
         spannung=["Kein Namensschild. Keine Klingel. Nur ein altes Schlüsselloch aus Messing. Er fragte die Nachbarn, doch niemand wusste etwas. Nur die alte Frau aus Wohnung acht sah ihn lange an. Dann flüsterte sie: Ist sie wieder da? Sie schloss ihre Tür und drehte den Schlüssel zweimal um.",
                   "In dieser Nacht lag er lange wach. Um drei Uhr hörte er Schritte im Treppenhaus. Langsame, schwere Schritte, die genau vor der grünen Tür stehen blieben. Dann ein leises Klopfen. Dreimal. Genau so, wie er selbst immer an Türen klopft."],
         aufloesung=[("Am nächsten Morgen lag ein Schlüssel vor seiner Wohnung. Er passte. Hinter der Tür war ein Zimmer, das exakt aussah wie seine eigene Wohnung. Nur auf dem Tisch stand ein Foto, das er nicht kannte. Darauf war er selbst. Als alter Mann. Und er lächelte.",
                      "Als er sich umdrehte, war die Tür verschwunden. An ihrer Stelle nur eine glatte, weiße Wand. {n} zählt seitdem noch genauer als früher. Denn er will wissen, an welchem Tag die Tür zurückkommt."),
                     ("Er nahm all seinen Mut zusammen und öffnete die Tür einen Spalt. Dahinter lag kein Zimmer. Dahinter lag dasselbe Treppenhaus, mit denselben Stufen und denselben Briefkästen. Und dort stand ein Mann, der genauso aussah wie er. Der Mann legte den Finger auf die Lippen und flüsterte: Du bist zu früh.",
                      "Die Tür ist seitdem nicht wieder aufgetaucht. Aber manchmal, wenn {n} spät nach Hause kommt, steht im Treppenhaus ein Paar Schuhe. Seine Größe. Noch nass vom Regen. Obwohl es seit Tagen nicht geregnet hat.")],
         closings=["Manche Türen öffnet man besser nicht.", "Und was hättest du getan?"]),
    # ----------------------------------------------------------------- SCI-FI
    dict(genre="Sci-Fi", gender="f", tags=["#scifi", "#zukunft", "#kurzgeschichte"],
         titles=["Die Erinnerungsbörse", "Verkauft", "Ein Sommertag zu verkaufen"],
         hooks=["Im Jahr {year} kann man Erinnerungen verkaufen. {n} hat ihre schönste für drei Monatsmieten hergegeben.",
                "Stell dir vor, du wachst auf und hast einen ganzen Tag deines Lebens vergessen. Für {n} war das im Jahr {year} ganz normal. Sie hatte ihn verkauft."],
         aufbau=["In {city} gibt es an jeder Ecke kleine, weiße Läden. Man setzt einen Helm auf, denkt an einen schönen Moment, und zwei Minuten später ist er weg. Dafür ist das Konto voll. {n} hatte Schulden. Und sie dachte, eine einzige Erinnerung würde ihr schon nicht fehlen."],
         spannung=["Sie wählte einen Sommertag am Meer. Ihr Vater, ein roter Drachen, der Geruch von Salz. Danach fühlte sie sich leer, aber frei. Wochen vergingen. Dann bemerkte sie etwas Seltsames. Fremde Menschen auf der Straße summten ein Lied. Genau das Lied, das ihr Vater an diesem Tag gesungen hatte.",
                   "Nach dem Verkauf spürte sie zuerst gar nichts. Doch dann begannen die Träume. Jede Nacht derselbe Strand, dieselbe Stimme, die nach ihr rief. Sie ging zurück in den Laden und wollte die Erinnerung zurückkaufen. Die Verkäuferin schüttelte nur den Kopf. Diese Erinnerung sei bereits zehntausend Mal weiterverkauft worden."],
         aufloesung=[("Ihre Erinnerung war ein Bestseller geworden. Millionen Menschen erlebten jeden Abend ihren Sommertag. Ihren Vater. Ihr Lachen. Plötzlich verstand {n}, warum ihr so viele Fremde zulächelten. Sie alle kannten sie. Nur sie selbst kannte sich nicht mehr.",
                      "{n} hat nie wieder eine Erinnerung verkauft. Stattdessen sammelt sie jetzt neue. Kleine, unscheinbare Momente, die niemand kaufen würde. Denn genau die sind am meisten wert."),
                     ("Dann fand sie heraus, wer die Erinnerung als Erstes gekauft hatte. Der Name im Register war ihr eigener. Datiert auf zwanzig Jahre in der Zukunft. Irgendwann würde sie alles dafür geben, diesen einen Tag noch einmal zu erleben.",
                      "Seitdem schreibt {n} jeden Abend einen Moment in ein Notizbuch aus Papier. Altmodisch, sagen die anderen. Aber Papier kann man nicht verkaufen. Und manche Dinge gehören nur dir.")],
         closings=["Welche Erinnerung würdest du niemals hergeben?", "Vielleicht ist die Zukunft näher, als wir denken."]),
    dict(genre="Sci-Fi", gender="m", tags=["#scifi", "#weltall", "#kurzgeschichte"],
         titles=["Das Signal", "3:12 Uhr", "Antwort aus dem All"],
         hooks=["Seit vierzig Jahren lauschen wir ins All. Heute Nacht hat jemand geantwortet. Mit der Stimme von {n}.",
                "Um 3:12 Uhr empfing ein kleines Radioteleskop ein Signal. Es war eine Sprachnachricht. Und sie war auf Deutsch."],
         aufbau=["{n} arbeitet als Techniker in einer kleinen Sternwarte bei {city}. Die meisten Nächte sind langweilig. Kaffee, Rauschen, endlose Datenkolonnen. Doch in dieser Nacht schlugen plötzlich alle Anzeigen gleichzeitig aus."],
         spannung=["Er hielt es für einen Fehler und startete das System neu. Das Signal kam wieder, klarer diesmal. Eine Stimme, die langsam und deutlich sprach. Sie nannte Koordinaten. Sie nannte ein Datum. Und dann nannte sie seinen Namen. Er saß ganz allein im Raum, und trotzdem fühlte er sich beobachtet.",
                   "Er spielte die Aufnahme ab. Erst Rauschen, dann Atmen. Dann eine Stimme, die er kannte, aber nicht zuordnen konnte. Sie sagte: Hör nicht auf zu suchen. Wir sind näher, als du glaubst. Er spielte die Aufnahme wieder und wieder. Bis er begriff, wessen Stimme das war."],
         aufloesung=[("Er berechnete die Herkunft des Signals. Es kam nicht aus dem All. Es kam aus genau dieser Sternwarte. Gesendet in vierzig Jahren, von einem alten Mann. Von ihm selbst.",
                      "{n} hat niemandem davon erzählt. Aber jede Nacht um 3:12 Uhr schaltet er den Sender für ein paar Sekunden ein. Und flüstert in die Dunkelheit: Ich höre dich."),
                     ("Es war seine eigene Stimme. Älter, rauer, müder. Und am Ende der Aufnahme, fast im Rauschen verloren, kam ein letzter Satz: Sie haben uns nur gefunden, weil du geantwortet hast.",
                      "Am Morgen war die Festplatte leer. Keine Aufnahme, keine Daten, nichts. Doch seitdem lässt {n} das Teleskop jede Nacht eingeschaltet. Denn wer einmal eine Antwort bekommen hat, kann nicht mehr aufhören zuzuhören.")],
         closings=["Was würdest du tun, wenn die Zukunft dir eine Nachricht schickt?", "Vielleicht sind wir nicht so allein, wie wir glauben."]),
    # ------------------------------------------------------------- MOTIVATION
    dict(genre="Motivation", gender="m", tags=["#motivation", "#mindset", "#dranbleiben"],
         titles=["Zehn Minuten am Tag", "Alle haben gelacht", "Nicht perfekt, nur heute"],
         hooks=["Alle haben gelacht, als {n} gesagt hat, dass er mit {age} noch {goal} will. Heute lacht keiner mehr.",
                "Die meisten Menschen geben genau einen Tag zu früh auf. {n} wäre fast einer von ihnen gewesen."],
         aufbau=["{n} lebt in {city}. Ein ganz normales Leben, ein ganz normaler Job, jeden Abend dieselbe Couch. Eines Abends fand er beim Aufräumen ein altes Schulheft. Auf der ersten Seite stand in krakeliger Kinderschrift: Später will ich {goal}."],
         spannung=["Also fing er an. Der erste Versuch war eine Katastrophe. Nach zwei Wochen tat ihm alles weh, und ein Freund sagte: Lass es, du bist zu alt dafür. Er hätte fast aufgehört. Doch dann änderte er eine einzige Sache. Er nahm sich nicht mehr das große Ziel vor, sondern nur zehn Minuten. Jeden Tag. Egal, was passiert.",
                   "Die ersten Wochen waren hart. Er hatte keine Zeit, kein Talent und keinen Plan. Jeden Abend fragte eine Stimme in seinem Kopf: Wozu das alles? Einmal saß er schon da, bereit, alles hinzuschmeißen. Dann schrieb er einen Zettel und klebte ihn an den Kühlschrank: Nicht perfekt. Nur heute."],
         aufloesung=[("Monate vergingen, und niemand sah die kleinen Fortschritte. Nicht einmal er selbst. Bis ihn eines Tages ein junger Mann ansprach und fragte: Wie hast du das geschafft? Erst da merkte {n}, dass er sein Ziel längst erreicht hatte. Er hatte nur vergessen, es zu feiern.",
                      "Große Veränderungen sehen von außen aus wie ein einziger Sprung. Von innen sind es tausend kleine Schritte, die keiner sieht. Fang mit einem an."),
                     ("Ein Jahr später war er genau dort, wo er immer hinwollte. Als ihn jemand nach seinem Geheimnis fragte, sagte er nur: Ich war nicht besser als die anderen. Ich habe nur an den schlechten Tagen nicht aufgehört.",
                      "Vielleicht ist dein Ziel gerade weit weg. Vielleicht lachen andere darüber. Dann denk an {n}. Und an den einen Abend, an dem er weitergemacht hat.")],
         closings=["Dein Moment kommt. Aber nur, wenn du weitermachst.", "Heute ist ein guter Tag, um anzufangen."]),
    dict(genre="Motivation", gender="f", tags=["#motivation", "#niemalsaufgeben", "#mindset"],
         titles=["Siebenundvierzig Absagen", "Die Wand voller Neins", "Das achtundvierzigste Mal"],
         hooks=["Siebenundvierzig Absagen. So viele hat {n} gesammelt, bevor sich ihr Leben verändert hat.",
                "Manchmal ist ein Nein das Beste, was dir passieren kann. {n} hat das auf die harte Tour gelernt."],
         aufbau=["{n} aus {city} hatte einen Traum. Sie wollte {dream}. Sie schrieb Bewerbungen, Mails und Briefe. Und jedes Mal kam dieselbe Antwort zurück: Leider nein."],
         spannung=["Nach der zwanzigsten Absage weinte sie. Nach der dreißigsten wurde sie wütend. Nach der vierzigsten hörte sie auf, die Briefe überhaupt zu lesen. Sie klebte sie einfach an die Wand. Eine ganze Wand voller Neins. Und jeden Morgen stand sie davor und machte trotzdem weiter.",
                   "Ihre Familie meinte es gut. Such dir doch etwas Sicheres, sagten sie. Und {n} versuchte es. Sie nahm einen Bürojob an, Montag bis Freitag. Aber abends, wenn alle schliefen, saß sie am Küchentisch und arbeitete heimlich an ihrem Traum. Stunde um Stunde."],
         aufloesung=[("Dann kam die achtundvierzigste Antwort. Sie war von einer Frau, die vor vielen Jahren selbst fast aufgegeben hätte. Sie schrieb nur einen einzigen Satz: Ich habe deine Arbeit gesehen. Wann kannst du anfangen?",
                      "Heute macht {n} genau das, was sie immer wollte. In ihrem Büro hängt ein Bilderrahmen. Darin ist keine Auszeichnung. Sondern die allererste Absage."),
                     ("Eines Tages schickte sie ihre Arbeit ein letztes Mal los. Diesmal nicht an eine große Firma, sondern einfach an Menschen im Internet. Ohne Erwartungen. Innerhalb einer Woche hatte sie mehr Anfragen als in den fünf Jahren davor.",
                      "Jedes Nein hat sie ein Stück näher an das eine Ja gebracht. Vielleicht sammelst du gerade auch Absagen. Dann sammle weiter. Sie sind der Beweis, dass du es versuchst.")],
         closings=["Gib nicht auf, bevor das Wunder passiert.", "Dein Ja wartet vielleicht schon hinter dem nächsten Nein."]),
    # ----------------------------------------------------------------- ALLTAG
    dict(genre="Alltag", gender="f", tags=["#geschichte", "#menschlichkeit", "#gutetat"],
         titles=["Der Mann auf der Bank", "Ein guter Tag", "Jeden Morgen"],
         hooks=["Drei Jahre lang lag jeden Morgen etwas auf derselben Parkbank. Niemand wusste, von wem.",
                "Eine winzige Geste von einer Fremden hat einem Mann den Mut zurückgegeben. Und sie hat es nie erfahren. Bis heute."],
         aufbau=["{n} arbeitet als {job} in {city}. Ein ruhiger Mensch, der morgens immer denselben Weg durch den Park nimmt. Eines Tages sah sie dort einen Mann auf einer Bank sitzen, der so traurig aussah, dass sie nicht einfach vorbeigehen konnte. Aber sie traute sich auch nicht, ihn anzusprechen."],
         spannung=["Also schrieb sie einen Zettel. Nur ein paar Worte: Du bist nicht allein. Heute wird ein guter Tag. Sie legte ihn neben ihn auf die Bank und ging schnell weiter. Am nächsten Morgen saß der Mann wieder da. Und sie schrieb wieder. Und am Tag danach auch. Es wurde ihr kleines, stilles Ritual.",
                   "Sie kaufte zwei Becher Kaffee, stellte einen neben ihn und ging einfach weiter. Am nächsten Tag tat sie es wieder. Und am übernächsten. Sie kannte seinen Namen nicht. Er kannte ihren nicht. Aber jeden Morgen hob er kurz die Hand, wenn sie vorbeiging. Mehr nicht."],
         aufloesung=[("Dann, eines Tages, war die Bank leer. Wochenlang. {n} machte sich große Sorgen. Bis an einem Montagmorgen ein Umschlag auf der Bank lag, mit ihrem Namen darauf. Darin war ein Foto. Der Mann, lachend, mit einem Baby im Arm. Auf der Rückseite stand: Du hast mich an meinem schlimmsten Tag gesehen. Jetzt bin ich Opa.",
                      "{n} trägt das Foto seitdem in ihrer Jacke. Und jeden Morgen, wenn sie durch den Park geht, schaut sie ganz genau hin. Wer heute wohl auf der Bank sitzt?"),
                     ("Ein Jahr später sprach eine junge Frau {n} im Park an. Sie fragte, ob sie diejenige sei, die jeden Morgen an der Bank vorbeigekommen war. Der Mann war ihr Vater. Damals hatte er gerade seine Arbeit und seine Wohnung verloren. Dass eine Fremde ihn bemerkt hatte, gab ihm die Kraft, neu anzufangen.",
                      "Heute hat er wieder ein Zuhause und eine Arbeit. Und jetzt ist er es, der jeden Morgen für einen Fremden da ist. Auf derselben Bank.")],
         closings=["Manchmal verändern die kleinsten Gesten am meisten.", "Du weißt nie, welchen Kampf ein Fremder gerade kämpft. Sei freundlich."]),
    dict(genre="Alltag", gender="m", tags=["#geschichte", "#nachbarn", "#herz"],
         titles=["Das halbe Lied", "Der Klavierspieler", "Um acht Uhr abends"],
         hooks=["Jeden Abend um acht spielte jemand nebenan Klavier. Nie ein ganzes Lied. Immer nur den Anfang.",
                "Dreißig Jahre lang hat {n} neben einem Mann gewohnt, ohne ein einziges Wort mit ihm zu wechseln. Dann kam das Lied."],
         aufbau=["{n} wohnt in einem alten Mietshaus in {city}. Die Wände sind dünn, und jeden Abend um acht hört er durch die Wand Klavierspiel. Immer dieselbe Melodie. Und immer bricht sie an derselben Stelle ab, als hätte jemand den Rest vergessen."],
         spannung=["Anfangs nervte es ihn. Dann gewöhnte er sich daran. Irgendwann wartete er sogar darauf und summte die Melodie leise mit. Und eines Abends, ohne nachzudenken, summte er laut weiter. Genau an der Stelle, an der das Klavier immer aufhörte. Auf der anderen Seite der Wand wurde es plötzlich ganz still.",
                   "Eines Abends blieb das Klavier stumm. Auch am nächsten Tag. {n} merkte, wie sehr ihm die Melodie fehlte. Zum ersten Mal klingelte er nebenan. Ein alter Mann öffnete, seine Hände zitterten. Leise sagte er: Ich schaffe den Rest nicht mehr. Meine Frau hat ihn immer gespielt."],
         aufloesung=[("Am nächsten Abend spielte das Klavier wieder. Und diesmal brach es nicht ab. Zum ersten Mal erklang das ganze Lied, bis zum allerletzten Ton. Am Morgen klebte ein Zettel an seiner Tür: Danke. Genau so hat sie es mir damals beigebracht.",
                      "Seitdem sitzen die beiden jeden Sonntag zusammen am Klavier. Zwei Nachbarn, die sich dreißig Jahre lang nicht kannten. Verbunden durch ein halbes Lied."),
                     ("{n} hatte noch nie Klavier gespielt. Aber er setzte sich neben den alten Mann und ließ sich die Melodie zeigen. Ton für Ton, Abend für Abend. Wochenlang. Bis sie es eines Abends gemeinsam schafften. Das ganze Lied. Vierhändig.",
                      "Heute Abend um acht klingt die Melodie wieder durch die dünnen Wände. Und alle Nachbarn im Haus öffnen leise ihre Fenster, um zuzuhören.")],
         closings=["Manchmal fehlt nur jemand, der den Rest des Liedes kennt.", "Wann hast du zuletzt bei deinen Nachbarn geklingelt?"]),
    # ----------------------------------------------------------------- GRUSEL
    dict(genre="Grusel", gender="f", tags=["#grusel", "#horror", "#gänsehaut"],
         titles=["Die Sprachnachricht", "2:14 Uhr", "Von meiner Nummer"],
         hooks=["Um 2:14 Uhr bekam {n} eine Sprachnachricht. Von ihrer eigenen Nummer.",
                "Hör dir niemals eine Sprachnachricht an, die von deiner eigenen Nummer kommt. {n} hat es getan."],
         aufbau=["{n} lebt allein in einer kleinen Wohnung am Rand von {city}. Sie schläft schlecht und hat das Handy immer neben dem Kopfkissen. In dieser Nacht vibrierte es. Eine Sprachnachricht, zwölf Sekunden lang. Absender: sie selbst."],
         spannung=["Sie spielte sie ab. Zuerst war nur Atmen zu hören. Dann ein leises Knarren, wie von einer alten Tür. Und dann flüsterte eine Stimme, ihre eigene Stimme: Schau nicht unter das Bett. Sie lag ganz still. Ihr Herz schlug so laut, dass sie glaubte, man könne es hören. Unter dem Bett knarrte etwas.",
                   "Sie zögerte lange. Dann drückte sie auf Abspielen. Im Hintergrund hörte man das Ticken ihrer Küchenuhr. Und Schritte. Langsame Schritte, in ihrer Wohnung. Dann sagte ihre eigene Stimme ganz ruhig: Ich bin schon drin. Im Flur ging das Licht an."],
         aufloesung=[("Mit zitternden Händen schaltete sie die Taschenlampe ein und sah sich um. Auf dem Boden lag ihr altes Handy. Das Handy, das sie vor einem Jahr verloren hatte. Der Bildschirm leuchtete. Und darauf stand: Aufnahme läuft.",
                      "{n} hat in dieser Nacht kein Auge mehr zugemacht. Das alte Handy hat sie in den Fluss geworfen. Doch letzte Woche kam wieder eine Nachricht. Um 2:14 Uhr."),
                     ("Sie rannte zur Wohnungstür. Abgeschlossen, von innen. Niemand war da. Am nächsten Morgen wollte sie die Nachricht einer Freundin zeigen. Doch sie war verschwunden. Stattdessen gab es eine neue. Gesendet um 2:14 Uhr. Von heute Nacht.",
                      "Seitdem schaltet {n} ihr Handy jeden Abend aus. Ganz aus. Aber manchmal, kurz nach zwei, leuchtet der Bildschirm trotzdem auf.")],
         closings=["Und? Hast du heute schon dein Handy überprüft?", "Manche Geschichten warten nur darauf, dass du das Licht ausmachst."]),
    dict(genre="Grusel", gender="m", tags=["#grusel", "#mystery", "#gänsehaut"],
         titles=["Der Mann im Mantel", "Die alten Fotos", "Immer am Rand"],
         hooks=["Auf jedem Familienfoto der letzten hundert Jahre steht derselbe Mann im Hintergrund.",
                "{n} hat beim Aufräumen alte Fotos gefunden. Auf allen ist ein Mann, den niemand kennt."],
         aufbau=["Nach dem Tod seiner Großmutter räumte {n} ihr altes Haus bei {city} aus. Auf dem Dachboden fand er eine Kiste voller Fotos. Hochzeiten, Geburtstage, Weihnachten. Hundert Jahre Familiengeschichte."],
         spannung=["Zuerst fiel es ihm gar nicht auf. Dann sah er ihn. Ganz hinten, am Rand, ein Mann im dunklen Mantel. Er schaute nicht in die Kamera, sondern auf das jüngste Kind im Bild. Auf dem Foto von 1932. Auf dem von 1968. Auf dem von 1995. Immer derselbe Mann. Immer gleich alt.",
                   "Er sortierte die Bilder nach Jahren. Und mit jedem Jahrzehnt bemerkte er etwas Seltsames. Ein Mann im dunklen Mantel, immer am Rand. Auf den alten Bildern weit entfernt. Auf den neueren immer näher. Auf dem letzten Foto stand er direkt hinter seiner Großmutter. Die Hand auf ihrer Schulter."],
         aufloesung=[("{n} fragte seine Mutter danach. Sie wurde blass und holte ein Foto aus ihrer Handtasche. Sein Einschulungsfoto. Er war sechs Jahre alt, mit Schultüte und Zahnlücke. Und ganz hinten, am Rand, stand der Mann im dunklen Mantel. Er lächelte.",
                      "Die Kiste steht wieder auf dem Dachboden. {n} hat sie nie wieder geöffnet. Aber manchmal, auf Fotos von Freunden, sucht er automatisch den Rand ab. Nur zur Sicherheit."),
                     ("In dieser Nacht konnte {n} nicht schlafen. Er nahm sein Handy und scrollte durch die Fotos der letzten Wochen. Geburtstag, Urlaub, ein Abend mit Freunden. Auf dem neuesten Bild, aufgenommen gestern, war ein dunkler Schatten am Rand. Ganz klein. Aber deutlich näher als zuvor.",
                      "{n} hat seitdem kein einziges Foto mehr gemacht. Denn er weiß nicht, wie nah der Mann beim nächsten Mal schon ist.")],
         closings=["Schau dir heute Abend deine alten Fotos an. Ganz genau. Vor allem den Rand.", "Manche Familien teilen mehr als nur Erinnerungen."]),
]

GENRES = sorted({p["genre"] for p in PLOTS})


def _fill(text: str, slots: dict) -> str:
    return text.format(**slots)


def generate_story(seed: str, genre: str | None = None) -> Story:
    """Erzeugt eine vollständige Story (ca. 150–230 Wörter ≈ 60–90 s Sprechzeit)."""
    r = random.Random(seed)
    pool = [p for p in PLOTS if genre is None or p["genre"].lower() == genre.lower()] or PLOTS
    plot = r.choice(pool)
    female = plot["gender"] == "f"
    slots = dict(
        n=r.choice(FEMALE if female else MALE), city=r.choice(CITIES), time=r.choice(TIMES),
        job=r.choice(JOBS_F if female else JOBS_M), goal=r.choice(GOALS), dream=r.choice(DREAMS),
        year=r.choice(YEARS), age=r.choice(AGES),
    )
    if not female:  # "ihrem Geburtstag" passt nur zu weiblichen Figuren
        slots["time"] = r.choice([t for t in TIMES if "ihrem" not in t])
    wendung, abschluss = r.choice(plot["aufloesung"])
    parts = {
        "hook": r.choice(plot["hooks"]),
        "aufbau": r.choice(plot["aufbau"]),
        "spannung": r.choice(plot["spannung"]),
        "wendung": wendung,
        "abschluss": abschluss + " " + r.choice(plot["closings"]),
    }
    sections = [(k, split_sentences(_fill(parts[k], slots))) for k in SECTIONS]
    return Story(r.choice(plot["titles"]), plot["genre"], sections, list(plot["tags"]))
