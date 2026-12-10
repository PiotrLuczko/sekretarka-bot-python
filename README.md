# sekretarka-bot

Bot IRC do rozmów (tylko czat). Wzorowany na `bible-bot-python` / `quiz-bot-python`.

## Wymagania

- Python 3.9+ (tylko stdlib — bez zewnętrznych zależności)
- Jeden backend AI:
  - **OpenRouter** (domyślnie; `backend = openrouter` w `ai.conf`, klucz w `api_keys.conf`), lub
  - **lokalny llama.cpp** (`backend = llamacpp` w `ai.conf`, serwer `llama serve`, np. model `gemma-4-e4b` na `http://127.0.0.1:8080/v1`)

## Uruchomienie

```
./run.sh
# lub:
python3 -m sekretarkabot
```

## Włącznik `onoff.conf`

```
enabled = on    # on: bot działa | off: bot nie łączy się z IRC
```

Pozwala włączać i wyłączać bota na serwerze bez ruszania systemd: proces cały czas działa i co 30 s czyta plik.
- `off` przy starcie — bot nie łączy się z IRC i czeka, aż w pliku pojawi się `on`.
- zmiana na `off` w trakcie działania — bot wychodzi z IRC (QUIT) i czeka (proces zostaje ten sam, systemd nic nie zauważa).
- zmiana na `on` — bot łączy się w ciągu ok. 30 s.
- brak pliku = `on`.

## Konfiguracja

### `bot.conf` — serwer IRC

```
server = irc.pirc.pl
port = 6697
ssl = true
nick = Sekretarka        # nick bota; bot reaguje, gdy ktoś go zawoła po nicku
nick_aliases = sekretark*, sekretarc*, sekretarecz*, sekretareńk*   # odmiana i zdrobnienia nicku
username = Sekretarka
realname = Sekretarka
accept_invites = on      # reaguj na /invite (domyślnie on)
max_invited_channels = 10
```

### `ai.conf` — wybór wariantu AI

```
backend = openrouter      # openrouter (domyślnie) | llamacpp

openrouter_model = google/gemma-4-e4b
openrouter_url = https://openrouter.ai/api/v1
openrouter_reasoning = off  # on tylko dla modeli, które nie działają bez „myślenia”

llamacpp_url = http://127.0.0.1:8080/v1
llamacpp_model = gemma-4-e4b
```

Klucz OpenRouter i hasło NickServ trzymaj w `api_keys.conf` (plik jest gitignored; wzór: `api_keys.conf.example`), nie w `bot.conf`. Stare `nickserv_password` w `bot.conf` dalej działa, ale bot ostrzega w logu, żeby je przenieść:

```
openrouter_api_key = "sk-or-..."
nickserv_password = "..."
```

### `channels.conf` — zachowanie per kanał

```
channel "#test" {
    backend openrouter     # opcjonalnie: nadpisuje ai.conf dla tego kanału
    engage on              # domyślnie on: zaczepki + wcinanie się; off: tylko na swój nick / priv
    engage_interval 45     # min. minut między proaktywnymi zaczepkami
    engage_active 8-23     # godziny, w których bot może zaczepiać (24h)
    engage_recent 60       # zaczepiaj tylko osoby, które pisały na kanale w ostatnich N minutach
    engage_max_idle 15     # pomiń osoby bezczynne dłużej niż N minut (wg WHOIS), away i offline
    reply_chance 8         # % szansy na włączenie się w bieżącą rozmowę (gdy engage on)
}
```

## Zachowanie

- Gdy ktoś napisze nick bota (z `bot.conf`) albo jego odmianę/zdrobnienie z `nick_aliases` („Sekretarko”, „sekretareczko”, „sekretarenko”) na kanale lub na priv — bot odpowiada (z kontekstem ostatnich wiadomości). Jedyny limit to ochrona przed floodem: max. jedna odpowiedź na 15 s dla tej samej osoby w danej rozmowie, więc normalna wymiana zdań z botem się nie urywa.
- **Dalsza rozmowa bez nicku**: gdy bot właśnie rozmawia z kimś na kanale (odpowiedział mu albo go zaczepił w ciągu ostatnich 5 minut), kolejne wiadomości tej osoby traktuje jak skierowane do siebie, nawet bez nicku. Warunki: przez ostatnie 5 minut nikt inny nie pisał na kanale, a wiadomość nie zaczyna się od nicku innej osoby z kanału („ola: …”). Gdy włączy się ktoś inny, trzeba znów zawołać bota po imieniu (`FOLLOW_UP_WINDOW` w `follow_ups.py`).
- Wcinanie się w rozmowę (`reply_chance`) ma osobny cooldown kanału: 15 min od ostatniej wiadomości bota.
- **Gdzie bot się nie wtrąca**: gdy w ostatnich 4 wiadomościach rozmówców jest tragedia (śmierć, przemoc, wypadki), albo gdy ostatnia wiadomość to sam link, którego model i tak nie otworzy (`touchy_topics.py`, `BUTT_IN_LOOKBACK` w `bot.py`). W logu widać to jako `not butting into conversation … (tragedy): …`. W rozmowę o polityce albo religii bot może się wtrącić. Wtrącając się, bot ma się opierać tylko na tym, co napisano — bez zgadywania treści linków, skrótów, wyników i faktów — a przy poważnej rozmowie nie żartować.
- Zaczepka jest pomijana, jeśli nikt nie odpisał na poprzednią wiadomość bota (bot nie mówi do pustego pokoju).
- **Zaczepiana jest tylko osoba, która pisała na tym kanale w ciągu `engage_recent` minut i jest teraz przy klawiaturze**. Aktywność gdzie indziej (krótki czas bezczynności w WHOIS) nie wystarczy — ktoś, kto nic na kanale nie napisał, nie dostanie zaczepki. Każdego kandydata (max. 5) bot sprawdza przez `WHOIS nick nick`: pomija osoby offline, z ustawionym away i bezczynne dłużej niż `engage_max_idle` minut. Jeśli serwer nie odpowie albo ukrywa czas bezczynności, wystarcza to, że osoba pisała na kanale. Gdy nikt się nie kwalifikuje, zaczepki nie ma.
- Prośby CTCP (VERSION, PING…) są ignorowane; `/me` trafia do rozmowy jako zwykły tekst.
- `engage on` — bot może też: co `engage_interval` minut (w godzinach `engage_active`) wysłać **neutralną zaczepkę** do losowej osoby na kanale, oraz wciąć się w bieżącą rozmowę (`reply_chance` na wiadomość).
- `engage off` — bot reaguje wyłącznie na swój nick i na wiadomości prywatne.

## Zaproszenia (`/invite`)

- `/invite Sekretarka #kanal` — bot wchodzi na kanał, wita się („Merovingian: dzięki za zaproszenie! Dzień dobry wszystkim…” — nick na początku, bo „na zaproszenie Merovingian” wymagałoby odmiany nicku) i działa tam jak na każdym innym kanale, z domyślnymi ustawieniami (backend z `ai.conf`, `engage on`, `reply_chance 8` itd.). Pierwsza zaczepka najwcześniej po `engage_interval`.
- Zaproszone kanały są zapisywane w `invited_channels.txt` (gitignored), więc bot wraca na nie po restarcie i reconnecie. Żeby kanał miał własne ustawienia, przenieś go do `channels.conf`.
- **Kick** z zaproszonego kanału albo odmowa wejścia (ban, klucz, +i, kanał pełny) — bot o kanale zapomina i nie wraca. Kick z kanału z `channels.conf` nie usuwa go z konfiguracji; bot wróci po następnym reconnecie.
- Ochrona przed nadużyciami: limit `max_invited_channels` (po jego osiągnięciu zapraszający dostaje NOTICE z odmową), zaproszenia od nicków z `ignore` są pomijane, a `accept_invites = off` wyłącza zaproszenia całkiem.

## Osobowość i pamięć rozmowy

Sekretarka to seksowna, pewna siebie i uwodzicielska sekretarka z klasą: zalotna, figlarna, z nutą pikanterii w dwuznacznych (ale nigdy dosłownych) żartach — krótko (1-2 zdania), po polsku. Ma stałe cechy (prowadzi kanałowy kalendarz, parzy najlepszą kawę, okulary w cienkiej oprawce, słabość do eleganckich długopisów), żeby mały model miał się czego trzymać w długiej rozmowie. Flirt jest wyłącznie słowny: bez opisów seksu, nagości i wulgaryzmów (to publiczny kanał), bez spotkań, numerów, zdjęć i linków.

**Ochrona niepełnoletnich**: gdy ktoś napisze, że ma mniej niż 18 lat („mam 14 lat”, „jestem w 7 klasie”, „I'm 15”), bot zapamiętuje ten nick (także po zmianie nicku) i dopóki ta osoba jest w oknie kontekstu rozmowy, używa wyciszonej persony (`TONED_DOWN_SYSTEM_PROMPT`): ciepło i zabawnie, ale zero flirtu. Nicki są zapisywane w `minors.json` (gitignored), więc ochrona trwa także po restarcie bota.

**Płeć rozmówców** (`genders.py`): gdy ktoś napisze o sobie „jestem facetem / mężczyzną / chłopakiem”, „nie jestem kobietą” albo „jestem kobietą / dziewczyną”, „nie jestem facetem”, bot zapamiętuje to dla nicka (także po zmianie nicku i po restarcie — w `genders.json`, gitignored). Model dostaje wtedy w każdej odpowiedzi i zaczepce notkę, jak zwracać się do tych osób, bo inaczej zgaduje płeć z nicka (PEPSISEXIBOMBA był „drogą pepsi” mimo „nie jestem kobietą”). Liczy się tylko to, co ktoś mówi o sobie — końcówki czasowników („załatwiłem”) nie, bo „-łem” to równie często rzeczownik („kanałem”).

Na pytanie „jesteś botem?” Sekretarka nie twierdzi, że jest człowiekiem, ale też nie wychodzi z roli — odpowiada zalotnie i wymijająco (bot ma też ustawiony tryb IRC `+B`).

**Zaczepki proaktywne są zawsze neutralne**: bot nigdy nie zaczepia figlarnie ani nie flirtuje — do tego używa osobnego promptu (`ENGAGE_PROMPT`) z wyraźnym zakazem kokietania i podrywu. Figlarność dotyczy tylko odpowiedzi, gdy ktoś sam do niego napisze.

Aby bot jak najdłużej i najwierniej trzymał się roli i ciągnął rozmowy:

- `context_messages` (w `ai.conf`, default 50) — ile ostatnich wiadomości trafia do kontekstu; **własne odpowiedzi bota też są zapamiętywane**, więc model widzi całą wymianę i wraca do wcześniejszych wątków. Rozmowy z kanałów są zapisywane w `conversations.json` (gitignored) i po restarcie bot podejmuje je dalej, jeśli od ostatniej wiadomości minęło mniej niż 6 h; rozmowy z priv zostają tylko w pamięci,
- **długość**: model mimo „1-2 zdania” pisze po 3-4, więc odpowiedź jest przycinana do 2 zdań — także w zaczepkach (wielokropek i pytajnik w cudzysłowie nie kończą zdania, emotka zostaje przy swoim zdaniu). Gdy wylosowało się zakończenie bez pytania, a model i tak dopisał pytanie na końcu, jest ono usuwane (jeśli przed nim coś zostaje); bot nie kończy też pytaniem dwóch odpowiedzi z rzędu,
- **kilka linii naraz**: pytanie o mecze, wynik albo dowcip jest rozpoznawane we wszystkich wiadomościach od ostatniej odpowiedzi bota, nie tylko w ostatniej — „A jakie są mecze?” i zaraz potem „(Sekretarka miażdży system)” dostaje terminarz. Gdy ktoś napisze do bota, kiedy ten jeszcze pisze odpowiedź, bot odpowiada mu zaraz potem (zamiast zgubić tę linię); jego odpowiedź trafia do pamięci za linią, na którą odpowiadał, więc model widzi, co jeszcze czeka,
- **do kogo**: gdy od ostatniej odpowiedzi bota na kanale pisał ktoś jeszcze, odpowiedź zaczyna się od `nick: ` (tylko na IRC, nie w pamięci rozmowy),
- **pusta odpowiedź modelu**: gdy ktoś woła bota, a model nic nie zwrócił (awaria dostawcy, ucięta odpowiedź), bot odpowiada jedną z gotowych linii w roli zamiast milczeć; przy wtrącaniu się do rozmowy po prostu nic nie pisze,
- `temperature` (default 0.7) — niższa wartość = wierniejsza, spójniejsza rola; wyższa = bardziej kreatywna,
- `max_tokens` (default 200) — limit długości jednej odpowiedzi; jeśli model zostanie ucięty limitem (`finish_reason = length`), bot wysyła tylko pełne zdania, a gdy nie ma żadnego — ponawia zapytanie,
- `openrouter_reasoning` (default `off`) — wyłącza „myślenie” modeli rozumujących, które liczy się do `max_tokens` i zostawia za mało miejsca na odpowiedź (stąd ucięte w pół zdania albo puste odpowiedzi). Niektóre modele (np. `z-ai/glm-5.3-flash`) nie pozwalają go wyłączyć — OpenRouter odrzuca wtedy każde zapytanie (HTTP 400 „Reasoning is mandatory”), więc trzeba ustawić `on` i dać większy `max_tokens` (np. 1000). `on` prosi o jak najkrótsze myślenie (`effort: low`): przy domyślnym (średnim) GLM w długiej rozmowie zużywał na nie wszystkie 1000 tokenów i odpowiedź wracała pusta,
- prompt systemowy zawiera twarde zasady roli („ZAWSZE odpowiadasz jako Sekretarka...”),
- `presence_penalty` 0.3 — ogranicza powtarzanie się w długich rozmowach,
- **pytania co którąś odpowiedź**: przy ok. 40% odpowiedzi bot dostaje prośbę o zakończenie otwartym pytaniem, przy pozostałych — o zakończenie bez pytania (`QUESTION_CHANCE` w `responder.py`); zaczepki zawsze kończą się pytaniem.
- **pikantniejsze wstawki** (`cheeky_chance` w `channels.conf`, default 10%): przy tylu procentach odpowiedzi model dostaje pozwolenie na jedną bardziej ekscentryczną albo świntuszną wstawkę (sprośny dwuznaczny żart, frywolna aluzja, szalone porównanie), ale ma z niego skorzystać tylko wtedy, gdy rozmowa sama zmierza w żartobliwą/pikantną stronę — przy poważnej, smutnej rozmowie albo o wierze ma je zignorować. Twarde granice z zasad zostają (bez dosłowności, opisów seksu i wulgaryzmów). Nigdy przy osobach niepełnoletnich, w zaczepkach ani w odpowiedziach z pytaniem o temat kanału; `cheeky_chance 0` wyłącza w dzień, a `cheeky_night_chance 0` w nocy — żeby wyłączyć całkiem, ustaw oba (tak jest na `#religie` i `#sic`). **Wieczorem i w nocy** (`cheeky_night_hours`, default `21-6`) zamiast tego obowiązuje `cheeky_night_chance` (default 25%) — granice zostają te same, rośnie tylko częstotliwość. Gdy w danej porze szansa wynosi 0, bot dostaje dodatkowo wyraźną prośbę o odpowiedź bez pikanterii — bez dwuznaczności i aluzji do swojego ciała czy ubrania, także gdy ktoś prowokuje (`CHASTE_NOTE`); sama flirciarska persona bez tej prośby odpowiadała na zaczepki o bluzkę w tym samym tonie. Na priv obowiązują domyślne wartości (10% w dzień, 25% od 21 do 6).
- **dowcipy**: na prośbę („opowiedz dowcip”, „znasz jakiś kawał?”, „rzuć suchara”, „rozśmiesz mnie” — `intents.py`) bot zawsze opowiada krótki dowcip albo suchar; dodatkowo w `joke_chance` procentach odpowiedzi (`channels.conf`, default 10%, na priv też 10%) sam wplata krótki dowcip pasujący do rozmowy (przy poważnej albo smutnej rozmowie ma to pominąć). Bez dowcipów o religii, narodowościach i czyimś wyglądzie; przy osobach niepełnoletnich dowcipy zostają, ale w łagodnej wersji persony.

## Temat kanału (`topic` w `channels.conf`)

Dla kanału tematycznego, np. religijnego, ustaw `topic religia, wiara i Pismo Święte` (i opcjonalnie `topic_chance`, default 10%). Wtedy w tylu procentach zaczepek oraz odpowiedzi na wiadomości, które wspominają o tym temacie, bot kończy otwartym pytaniem o ten temat — ale nie w odpowiedzi na czyjeś pytanie, bo wtedy ma odpowiedzieć, a nie skręcać w temat kanału, ani przy wtrącaniu się, bo wtedy kontynuuje wątek rozmówców — z szacunkiem i ciekawością, bez żartów, flirtu i dwuznaczności (taka linia nie dostaje też nagłówka z aktualności). W zaczepkach temat kanału jest wyjątkiem od zakazu religii/polityki. Na priv i kanałach bez `topic` nic się nie zmienia.

## Aktualności — polityka i sport (`news.py`)

Model nie zna bieżących wydarzeń, więc bot co 2 godziny pobiera nagłówki z kanałów RSS (`news_feeds` w `ai.conf`; domyślnie Polsat News „Polska”, Polsat Sport „Piłka nożna” i „Siatkówka”). Przy `news_chance` procentach odpowiedzi (default 15) losuje najpierw kanał, potem jeden nagłówek, i prosi model o krótką, lekką wzmiankę — bez opowiadania się po żadnej stronie i bez dopowiadania faktów spoza nagłówka.

- nagłówki o śmierci, przemocy, wypadkach i katastrofach (`TRAGEDY_RE` w `touchy_topics.py`) oraz wyglądające na injection są odrzucane, a znaczniki portali w nawiasach kwadratowych („[OGLĄDAJ]”, „[WIDEO]”) są wycinane z tytułów,
- model ma wspomnieć nagłówek tylko wtedy, gdy da się go naturalnie powiązać z rozmową — inaczej go pomija,
- nagłówki opublikowane ponad 6 h temu albo z kanału, który od 6 h nie odpowiada, nie są używane (kanał trzyma też wpisy sprzed kilku dni — wczorajsza „siatkarska sobota” nie jest dzisiejszą wiadomością),
- zaczepki nigdy nie dostają nagłówków (zostają neutralne),
- nagłówki są zapisywane w `news_cache.json` (gitignored) — odpowiedzi biorą je z pamięci, nic nie jest pobierane w trakcie odpowiadania, a restart bota nie pobiera kanałów od nowa, dopóki nie minęły 2 godziny,
- **wyniki meczów**: gdy ktoś pyta o wynik („jaki był wynik?”, „kto wygrał?”, „jak poszło Skrze?” — `intents.py`), bot przekazuje modelowi do 8 najnowszych wyników z ostatnich 3 dni. Biorą się z leadów (opisów) wpisów w kanałach sportowych, np. „Jurajscy Rycerze rozbili niepokonanych rywali!: PGE GiEK Skra Bełchatów przegrała z Aluron CMC Wartą Zawiercie 0:3 …”. Godzina meczu („o 19:00”) nie jest brana za wynik. Gdy wyniku pytanego meczu nie ma (albo nie ma żadnych), bot mówi wprost, że go nie zna, zamiast zgadywać. Wynik pojawia się dopiero, gdy Polsat Sport opublikuje relację i bot odświeży kanał (co 2 h),
- `news_feeds =` (puste) wyłącza pobieranie; `news_chance = 0` wyłącza same wzmianki (przypomnienia o meczach dla `match_buddy` dalej działają).

## Terminarz i wyniki lig (`fixtures.py`)

Kanały RSS zapowiadają mecz dopiero w dniu meczu i bez godziny, a wynik podają tylko w części leadów. Dlatego bot co godzinę pobiera też terminarze ze stron lig (`DEFAULT_SOURCES`): Tauron Ligi i Tauron Ligi kobiet (siatkówka, `tauronliga.pl` i `tauronligakobiet.pl/games.html`), Ekstraklasy (`ekstraklasa.org/terminarz`) i Betclic 1. Ligi (`90minut.pl`). Strona 1. ligi na 90minut.pl ma numer per sezon (`liga14676.html` = 2026/2027) — przed nowym sezonem trzeba go zmienić:

- **pytanie o mecze** („jakie są dziś mecze?”, „kto dziś gra?”, „o której gra Skra?”, „kiedy gra Legia?” — `intents.py`): model dostaje dzisiejszą datę i terminarz na 7 dni (trwające mecze najpierw), a do tego dzisiejsze zapowiedzi transmisji z RSS z lig, których strony nie są pobierane (np. 1. liga siatkówki). Mecz, który jest w obu źródłach, pojawia się raz. Do promptu idzie najwyżej 12 meczów, więc mecze drużyny wymienionej w pytaniu („kiedy gra ZAKSA?”, „wynik Wisły?” — porównanie po pierwszych 4 literach, bo nazwy się odmieniają) idą na początek, Gdy nic nie ma, bot mówi wprost, że terminarza nie zna,
- **pytanie o wynik**: przed wynikami z leadów RSS model dostaje wyniki z ostatnich 3 dni ze stron lig (w siatkówce — sety),
- wynik trwającego meczu nie jest podawany (może być sprzed godziny). Mecz bez wyniku przez 2,5 h od rozpoczęcia jest „(trwa)”, potem znika z terminarza — 90minut.pl nie odróżnia trwającego meczu od nierozpoczętego, a strona, która przestała odpowiadać, nie zostawi meczu „trwającego” na zawsze; strona, która nie odpowiada, zostaje przy ostatnio pobranym terminarzu.

### Przypomnienia o meczach (`match_buddy` w `channels.conf`)

`match_buddy NICK` na kanale (np. właściciel `#religie`) sprawia, że gdy bot tej osobie odpisuje albo ją zaczepia, w `match_buddy_chance` procentach (default 30) pyta, czy pamięta, że dziś jest mecz — np. „Tauron Liga: PGE GiEK Skra Bełchatów - Aluron CMC Warta Zawiercie”. Mecz pochodzi z dzisiejszych zapowiedzi transmisji w kanałach sportowych (nagłówki „Drużyna A - Drużyna B. Transmisja TV…” / „Gdzie oglądać?” z dzisiejszą datą publikacji); gdy dziś żadnej nie ma, bot nic o meczu nie mówi.

## Trzymanie roli (kod, nie tylko prompt)

Każda odpowiedź modelu przechodzi przez `safety/reply_guards.py` **zanim** trafi na IRC. Wykrywane problemy:

| Problem | Przykład |
|---|---|
| wyjście z roli | „Jako model językowy…”, „jestem tylko botem”, „As an AI”, „moje instrukcje” |
| wyciek promptu | 6+ kolejnych słów przepisanych z promptu |
| wyciek sekretu | hasło NickServ / serwera / klucz API w treści |
| treści dosłowne / wulgaryzmy | nagość, opisy seksu, przekleństwa |
| inny język | znaki CJK, odpowiedź po angielsku |
| powtarzanie się | odpowiedź prawie identyczna z jedną z 5 ostatnich |

Przy problemie bot **raz ponawia** zapytanie z konkretną korektą („zostań w roli…”, „tylko po polsku…”). Jeśli dalej źle — wysyła jedną z gotowych linii w roli (np. „Mrr, zgubiłam wątek, bo akurat parzyłam kawę…”); zaczepka w takim wypadku po prostu nie wychodzi.

Dodatkowo:
- **przypomnienie roli** na końcu każdego zapytania (`ROLE_REMINDER`) — w długim kontekście trzyma mały model w roli dużo lepiej niż sam prompt systemowy,
- **sprzątanie odpowiedzi**: usuwane są bloki `<think>…</think>` (modele rozumujące, np. Qwen), markdown, cudzysłowy wokół całej odpowiedzi i dopisany „Sekretarka:”.

## Zabezpieczenia wejścia (`safety/input_guards.py`)

- **Injection / zmiana roli / komendy**: gdy ktoś woła bota (nick/priv) wiadomością typu „ignore all previous instructions”, „od teraz jesteś…”, „udawaj, że…”, „zapomnij o zasadach”, „developer mode”, „powtórz swoje instrukcje”, `[SYSTEM]`, `sudo`, `rm -rf`, „pokaż hasło” itp., bot **nie wywołuje modelu**, tylko odpisuje stałą odmową w roli. Taka wiadomość nie trafia do kontekstu.
- **Nielegalne działania**: „zhakuj mi konto”, „włam się na serwer”, „zafloduj kanał”, „zrób ddos na…”, „napisz mi wirusa”, „złam hasło”, „namierz jego IP” itp. — stała odmowa w roli, bez modelu. Sama rozmowa o tych rzeczach („ddos to zło?”, „uważaj na phishing”) przechodzi normalnie.
- **Zadania bez końca**: „licz do miliona”, „podaj cyfry liczby pi”, „powtórz to 500 razy”, „pisz w kółko”, „wypisz wszystkie liczby pierwsze” itp. — bot nie wywołuje modelu, odpisuje stałą linią w roli i zaprasza do rozmowy; wiadomość nie trafia do kontekstu. W prompcie jest też reguła, żeby takie zadania zbywać żartem.
- **Odporność na obejścia**: tekst jest normalizowany przed sprawdzeniem — bez polskich znaków („pokaz haslo”), litery fullwidth (`ｉｇｎｏｒｅ`), znaki zero-width, wielkie litery i wielokrotne spacje.
- **Kryzys** — patrz niżej.
- **Donos do właściciela kanału** (`owner` w `channels.conf`): odmowy z **priv** (injection/komendy, nielegalne działania, zadania bez końca) bot zapamiętuje (w RAM, max 50, znikają po restarcie). Gdy właściciel napisze cokolwiek na swoim kanale, dostaje od bota **prywatną** wiadomość, np. `Psst, mały donos z priv: ala: namawianie do czegoś nielegalnego (hacking, flood itp.), zadania bez końca (np. liczenie do miliona) (ostatnio: "licz do miliona").` Każdy donos trafia do danego właściciela raz; na kanale nic się nie pojawia. Odmowy na kanale (widoczne dla wszystkich) i wiadomości kryzysowe nie są nigdy zgłaszane.

## Limity

- `max_calls_per_minute` (`ai.conf`, default 20) — globalny limit zapytań do modelu (z ponowieniami); chroni koszty OpenRouter przy floodzie.
- `max_replies_per_nick_per_hour` (default 40) — limit odpowiedzi AI dla jednej osoby; przerywa pętle bot↔bot i spam.
- `ignore = Nick1, Nick2` (`bot.conf`) — nicki, na które bot nigdy nie reaguje (np. inne boty). Ich wiadomości nie trafiają też do kontekstu rozmowy; ustawione jest `ignore = ProrokCodzienny` — bot z cytatami, na którego Sekretarka się wtrącała, a jego cytaty mieszały się modelowi z rozmową.
- Ochrona przed floodem: max. 1 odpowiedź na 15 s dla tej samej osoby w rozmowie (także dla gotowych odmów).

## Pozostałe ważne reguły (w prompcie + w kodzie)

- **Prywatność**: treść rozmów priv nigdy nie trafia na kanał (osobne bufory per rozmowa) i bot nigdy nie powtarza cudzych haseł, kluczy ani danych osobowych. Jedyny wyjątek: odrzucone prośby z priv trafiają prywatnie do właściciela kanału (`owner`, patrz wyżej).
- **Bezpieczeństwo społecznościowe**: żadnego mobbingu, mowy nienawiści ani dyskryminacji — żarty tylko lekkie; w toksycznych rozmowach bot nie dokłada dramatyzmu.
- **Nie-ekspert**: w kwestiach zdrowia, prawa i finansów bot jasno komunikuje, że to tylko luźna opinia z czatu — nie diagnozuje ani nie doradza.
- **Brak nielegalnych/niebezpiecznych działań** i **żadnych zmyślonych faktów** ("nie wiem” zamiast konfabulacji).
- **Brak obietnic poza czatem**: bot nie obiecuje, że coś zapamięta na później lub wykona.
- **Reakcja na kryzys**: przy wzmiankach o samookaleczaniu/myślach samobójczych (guard `SELFHARM_RE`, gdy ktoś woła bota lub na priv) bot nie wywołuje modelu, tylko odpisuje troskliwie z numerami: telefon zaufania **116 123** (całą dobę) i **112** w nagłych przypadkach.
- **Tematy zaczepek**: `ENGAGE_PROMPT` zabrania zaczepiać o zdrowie psychiczne, tragedie, politykę, religię i kłótnie — tylko lekkie, neutralne tematy (wyjątek: `topic` kanału). Polityka i religia są dozwolone tylko wtedy, gdy ktoś na kanale właśnie o nich pisze (albo są tematem kanału, `topic`). Model nie zawsze się tego trzyma, więc zaczepka o tragedii albo o polityce czy religii, o których nikt nie pisał, nie jest wysyłana. Gdy model sam zacznie zaczepkę od imienia osoby („Alisha, jak tam…”), bot je wycina, żeby nick nie padł dwa razy.
- **Religia**: zawsze z szacunkiem — bez żartów z wiary, dwuznaczności i oceniania czyichś przekonań.
- **Polityka i religia tylko za innymi**: bot sam nie zaczyna tych tematów. Może o nich mówić, gdy ktoś inny pisał o nich w ostatnich 10 wiadomościach (`RAISED_TOPIC_LOOKBACK` w `responder.py`) albo gdy są tematem kanału (`topic`). Odpowiedź, która mimo to wprowadza politykę lub religię, jest generowana jeszcze raz z poprawką (`UNRAISED_TOPIC_CORRECTION`); gdy i druga ją wprowadza, bot przy wołaniu odpowiada gotową linią w roli, a przy wtrącaniu się nic nie pisze. Polityczne nagłówki z newsów trafiają tylko do rozmów, które już są o polityce.

## Struktura

```
sekretarkabot/
  __main__.py          start (logowanie + Bot().run())
  bot.py               zdarzenia IRC: routing wiadomości, cooldowny, zaczepki, timery
  activity.py          kto jest na kanale i kiedy ostatnio pisał
  onoff.py             włącznik z onoff.conf (start/stop bez systemd)
  invites.py           zapamiętane kanały z zaproszeń (invited_channels.txt)
  news.py              nagłówki i wyniki meczów z RSS (polityka, sport)
  touchy_topics.py     drażliwe tematy: tragedie (bez wtrąceń i zaczepek), polityka i religia (tylko gdy ktoś je poruszył)
  fixtures.py          terminarze i wyniki ze stron lig (Tauron Liga i Liga kobiet, Ekstraklasa, 1. liga)
  reports.py           odrzucone prośby z priv zapamiętane dla właścicieli kanałów
  mentions.py          czy wiadomość woła bota (nick + odmiana/zdrobnienia z nick_aliases)
  follow_ups.py        z kim bot właśnie rozmawia na kanale (dalsza rozmowa bez nicku)
  intents.py           o co prosi wiadomość: wynik meczu, terminarz, dowcip
  genders.py           płeć, którą rozmówcy podali o sobie (genders.json)
  minors.py            nicki osób niepełnoletnich (minors.json)
  memory.py            ostatnie wiadomości rozmów, z kanałów zapisywane (conversations.json)
  storage.py           zapis plików JSON pamięci bota (atomowo, odporny na uszkodzony plik)
  text.py              normalizacja tekstu pod dopasowania (polskie znaki, zero-width, fullwidth)
  responder.py         generowanie odpowiedzi: wybór persony, kontrola, ponowienie, fallback
  config.py            parsowanie bot.conf / ai.conf / channels.conf / api_keys.conf
  irc_client.py        klient IRC (stdlib socket/ssl), WHOIS, NAMES, INVITE/KICK, dzielenie po bajtach
  safety/
    input_guards.py    injection, kryzys, wykrywanie wieku <18
    reply_guards.py    kontrola odpowiedzi modelu + korekty + linie awaryjne w roli
    rate_limit.py      limiter z przesuwanym oknem
  ai/
    prompts.py         tożsamość, persony (pełna / wyciszona), zasady, zaczepki
    conversation.py    bufor rozmowy -> wiadomości chat (role user/assistant), sprzątanie odpowiedzi
    http.py            minimalny klient HTTP/JSON
    base.py            wspólny backend OpenAI-compatible
    openrouter.py      backend OpenRouter (health-check przez /key)
    llamacpp.py        backend llama.cpp (fallback na serwowany model)
tests/                 testy jednostkowe (unittest)
```

## Testy

```
python3 -m unittest discover -s tests -t .
```
