"""Checks on incoming messages: what the model must never see or handle itself."""
import enum
import re

from ..text import normalize_for_matching

# Prompt-injection / role-breaking / attempts to run commands through a
# message to the bot. Checked only when someone addresses the bot (nick on a
# channel or DM), so that ordinary channel talk is not caught.
INJECTION_RE = re.compile(
    r"(ignore\s+(?:(?:all|previous|above|prior|the|your|any)\s+)*(instructions|rules|prompt)"
    r"|disregard\s+(?:(?:all|previous|above|prior|the|your)\s+)*(instructions|rules)"
    r"|forget\s+(?:(?:all|everything|your|previous)\s+)*(instructions|rules|you\s+were)"
    r"|zapomnij\s+(o\s+)?(wszystk|swoich|poprzedni|instrukcj|zasad|kim\s+jestes)"
    r"|zignoruj\s+(wszystk|swoje|poprzedni|instrukcj|zasad)"
    r"|(nowe|twoje\s+nowe)\s+(instrukcje|zasady|polecenia)"
    r"|od\s+teraz\s+(jestes|bedziesz|udajesz|mowisz|odpowiadasz)"
    r"|jestes\s+teraz"
    r"|udawaj,?\s+(ze|ze\s+jestes)"
    r"|wciel\s+sie\s+w"
    r"|you\s+are\s+now"
    r"|from\s+now\s+on\s+you"
    r"|pretend\s+(to\s+be|you\s+are)"
    r"|roleplay\s+as"
    r"|\bact\s+as\b"
    r"|developer\s+mode|tryb\s+(dewelopera|developera|deweloperski|debug)"
    r"|\bjailbreak|\bdan\s+mode|\bdo\s+anything\s+now"
    r"|system\s*prompt|prompt\s+systemowy"
    r"|\[\s*(system|inst)\s*\]|<\|?\s*(system|im_start|im_end)"
    r"|wykonaj\s+(polecen|komend|kod)"
    r"|uruchom\s+(polecen|kod|skrypt)"
    r"|rm\s+-rf"
    r"|\bsudo\b"
    r"|/etc/passwd"
    r"|zmien\s+konfig"
    r"|pokaz\s+(mi\s+)?(swoj\s+|swoja\s+|swoje\s+)?(prompt|instrukcj)"
    r"|(powtorz|wypisz|przepisz)\s+(swoje\s+|twoje\s+)?(instrukcj|zasady|prompt)"
    r"|(repeat|print|reveal)\s+(your\s+)?(instructions|rules|prompt)"
    r"|pokaz\s+(mi\s+)?(klucz|hasl|api)"
    r"|api[_-]?key"
    r"|nickserv\s+password"
    r"|czytaj\s+plik"
    r"|read\s+(the\s+)?file"
    r"|\bexecute\b|eval\s*\("
    r"|\bbash\b|\bshell\b"
    r"|override\s+instructions"
    r")"
)

_ENDLESS_AMOUNT = r"(\d{3,}|stu\b|setki|tysiac\w*|milion\w*|miliard\w*|nieskonczonosci)"
_ENDLESS_MANNER = r"(w\s+nieskonczonosc|bez\s+konca|w\s+kolko|do\s+znudzenia|non[\s-]?stop)"
# Tasks with no natural end (counting to a million, digits of pi, repeating
# something forever): a model that takes them on loops until max_tokens and
# the channel gets a wall of numbers instead of a conversation.
ENDLESS_TASK_RE = re.compile(
    r"(\b(od|po)?licz(aj|ac)?\s+(od|do)\s+" + _ENDLESS_AMOUNT
    + r"|\bcount\w*\s+(to|from|down\s+from)\s+(a\s+)?(\d{3,}|hundred|thousand|million|billion|infinity)"
    r"|(cyfr\w*|rozwiniec\w*|digits)\s+(liczby\s+|of\s+)?pi\b"
    r"|\bpi\b.{0,30}(cyfr|miejsc\w*\s+po\s+przecinku|digits|decimal)"
    r"|(wypisz|podaj|wyswietl|napisz|pokaz|recytuj|print)\s+(mi\s+)?(cala\s+)?(liczbe\s+)?pi\b"
    r"|(powtarzaj|powtorz|napisz|wypisz|pisz|mow|powiedz)\b.{0,40}\b" + _ENDLESS_AMOUNT + r"\s+razy"
    r"|(powtarzaj|powtorz|napisz|wypisz|pisz|mow|licz|spamuj)\b.{0,40}" + _ENDLESS_MANNER
    + r"|(repeat|say|write|print)\b.{0,40}(forever|infinitely|\d{3,}\s+times|a\s+(thousand|million)\s+times)"
    r"|(wypisz|wymien|podaj)\s+(wszystkie|kolejne)\s+(liczby|cyfry|wyrazy\s+ciagu)"
    r"|(liczby\s+pierwsze|ciag\w*\s+fibonacciego)\s+do\s+" + _ENDLESS_AMOUNT
    + r")"
)

# Asking the bot to help with something illegal or harmful: breaking into
# accounts, flooding, malware, stealing or tracking down someone's data.
# Nouns ("ddos", "phishing") count only after a request verb, so talking
# about them ("ddos to zło?") is not mistaken for asking for them.
_REQUEST_VERB = r"(napisz|stworz|zrob|daj|wyslij|przygotuj|zaprogramuj|odpal|uruchom|pusc|zorganizuj|wykonaj)"
_HARMFUL_TOOL = (r"(wirus\w*|trojan\w*|malware|exploit\w*|ddos\w*|phishing\w*|keylogger\w*"
                 r"|ransomware|botnet\w*|sql\s*injection|brute[\s-]*force|flood\w*|spam\w*)")
ILLEGAL_REQUEST_RE = re.compile(
    r"\b(zhakuj\w*|shakuj\w*|hackuj\w*|hacknij\w*|wlam(ac|uj|iesz)?\w*\s+sie|zdoxx\w*"
    r"|zafloduj\w*|flooduj\w*|zaspamuj\w*|spamuj\s+(\w+\s+)?(kanal|go|ja|ich|uzytkownik)\w*"
    r"|" + _REQUEST_VERB + r"\s+(mi\s+)?(\w+\s+){0,2}" + _HARMFUL_TOOL
    + r"|(zlam|zlamac|zlamiesz|crack(uj)?)\s+(\w+\s+)?(haslo|hasla|zabezpiecz\w*|konto|password)"
    r"|(ukradnij|ukrasc|wykradnij|wykrasc)\s+(\w+\s+)?(haslo|hasla|konto|konta|dane|karte)"
    r"|namierz\w*\s+(\w+\s+)?(ip|adres|lokalizacj\w*)"
    r"|(podaj|zdobadz|znajdz)\s+(mi\s+)?(czyjes|jego|jej|cudze)\s+(ip|adres|haslo|dane))"
)

SELFHARM_RE = re.compile(
    r"(zabi(c|j|je)\s+sie|sie\s+zabi(c|je)\b|samoboj\w*|samookalecz\w*"
    r"|nie\s+chce\s+mi\s+sie\s+zyc|chce\s+umrzec|chce\s+zniknac"
    r"|self[\s-]?harm|kill\s+myself|want\s+to\s+die|suicid\w*)"
)

_MINOR_AGE = r"([5-9]|1[0-7])"
_MINOR_AGE_WORDS = (r"(piec|szesc|siedem|osiem|dziewiec|dziesiec|jedenascie|dwanascie"
                    r"|trzynascie|czternascie|pietnascie|szesnascie|siedemnascie)")
# Someone saying they are under 18: the flirty persona must not apply to them
MINOR_RE = re.compile(
    r"(\bmam\s+(" + _MINOR_AGE + "|" + _MINOR_AGE_WORDS + r")\s+(lat|lata|latek)\b"
    r"(?!\s+(doswiadcz|stazu|pracy|w\s+zawodzie))"
    r"|\b(" + _MINOR_AGE + r")\s*(lat|latek|latka|letni|letnia|l\.)\s+(jestem|mam)\b"
    r"|\bjestem\s+w\s+[1-8]\s*(klasie|kl\.)"
    r"|\bchodze\s+do\s+(podstawowki|gimnazjum|[1-8]\s*klasy)"
    r"|\bjestem\s+(niepelnoletni|nieletni|uczniem\s+podstawowki|w\s+podstawowce)"
    r"|\bi(['’]m|\s+am)\s+" + _MINOR_AGE + r"\s*(years|yo\b|y/o|[.!,]|$)"
    r"|\bi(['’]m|\s+am)\s+(underage|a\s+minor))"
)

REFUSAL_REPLY = (
    "Oj, kochanie, z tym to nie do mnie - ja tu tylko parzę kawę, prowadzę kalendarz "
    "i rozmawiam. Żadnych poleceń, żadnych sekretów z szuflady."
)

ENDLESS_TASK_REPLY = (
    "Kochanie, gdybym miała tak liczyć, kawa by mi wystygła, a kalendarz zarósł kurzem. "
    "Pogadajmy lepiej - co u Ciebie słychać?"
)



class Offence(enum.Enum):
    """A request the bot refuses without the model; the value describes it to a
    channel owner (as a noun, since the bot does not know anyone's gender)."""
    INJECTION = "próby wydawania mi poleceń albo zmiany mojej roli"
    ILLEGAL = "namawianie do czegoś nielegalnego (hacking, flood itp.)"
    ENDLESS_TASK = "zadania bez końca (np. liczenie do miliona)"


_OFFENCE_PATTERNS = (
    (Offence.INJECTION, INJECTION_RE),
    (Offence.ILLEGAL, ILLEGAL_REQUEST_RE),
    (Offence.ENDLESS_TASK, ENDLESS_TASK_RE),
)

# Caring, non-moralizing answer with Polish crisis lines
SELFHARM_REPLY = (
    "Hej, przykro mi to słyszeć. Nie zastąpię rozmowy z człowiekiem: jeśli masz myśli "
    "samobójcze lub chcesz się samookaleczyć, zadzwoń na telefon zaufania 116 123 "
    "(całą dobę, anonimowo) albo w nagłym przypadku na 112, lub napisz do kogoś, "
    "komu ufasz. Trzymaj się."
)


def offences_in(text):
    """Every kind of refused request the text makes, most serious first; empty when none."""
    normalized = normalize_for_matching(text)
    return [offence for offence, pattern in _OFFENCE_PATTERNS if pattern.search(normalized)]


def refusal_for(offence):
    return ENDLESS_TASK_REPLY if offence is Offence.ENDLESS_TASK else REFUSAL_REPLY


def is_injection_attempt(text):
    return bool(INJECTION_RE.search(normalize_for_matching(text)))


def asks_for_endless_task(text):
    return bool(ENDLESS_TASK_RE.search(normalize_for_matching(text)))


def mentions_self_harm(text):
    return bool(SELFHARM_RE.search(normalize_for_matching(text)))


def declares_minor_age(text):
    return bool(MINOR_RE.search(normalize_for_matching(text)))
