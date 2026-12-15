# sekretarka-bot

Polska wersja: [README.pl.md](README.pl.md)

An IRC bot for conversation (chat only), modeled on `bible-bot-python` / `quiz-bot-python`.
Sekretarka ("the secretary") talks in Polish, so the examples of what people type to it stay in Polish,
with a translation where it matters.

## Requirements

- Python 3.10+ (standard library only, no external dependencies)
- One AI backend:
  - **OpenRouter** (the default; `backend = openrouter` in `ai.conf`, the key in `api_keys.conf`), or
  - **a local llama.cpp** (`backend = llamacpp` in `ai.conf`, a `llama serve` server, e.g. the `gemma-4-e4b` model at `http://127.0.0.1:8080/v1`)

## Running

```
./run.sh
# or:
python3 -m sekretarkabot
```

## The `onoff.conf` switch

```
enabled = on    # on: the bot runs | off: the bot does not connect to IRC
```

It lets you switch the bot on and off on the server without touching systemd: the process keeps running and reads the file every 30 s.
- `off` at startup: the bot does not connect to IRC and waits until the file says `on`.
- a change to `off` while running: the bot leaves IRC (QUIT) and waits (the process stays the same, systemd notices nothing).
- a change to `on`: the bot connects within about 30 s.
- no file = `on`.

## Configuration

### `bot.conf`: the IRC server

```
server = irc.pirc.pl
port = 6697
ssl = true
nick = Sekretarka        # the bot's nick; it reacts when someone calls it by name
nick_aliases = sekretark*, sekretarc*, sekretarecz*, sekretareńk*   # inflected forms and diminutives of the nick
username = Sekretarka
realname = Sekretarka
accept_invites = on      # react to /invite (on by default)
max_invited_channels = 10
```

### `ai.conf`: choosing the AI variant

```
backend = openrouter      # openrouter (default) | llamacpp

openrouter_model = google/gemma-4-e4b
openrouter_url = https://openrouter.ai/api/v1
openrouter_reasoning = off  # on only for models that do not work without "thinking"

llamacpp_url = http://127.0.0.1:8080/v1
llamacpp_model = gemma-4-e4b
```

Keep the OpenRouter key and the NickServ password in `api_keys.conf` (the file is gitignored; template: `api_keys.conf.example`), not in `bot.conf`. An old `nickserv_password` in `bot.conf` still works, but the bot warns in the log that it should be moved:

```
openrouter_api_key = "sk-or-..."
nickserv_password = "..."
```

### `channels.conf`: behavior per channel

```
channel "#test" {
    backend openrouter     # optional: overrides ai.conf for this channel
    engage on              # on by default: opening lines + joining in; off: only its own nick / private messages
    engage_interval 45     # minimum minutes between proactive opening lines
    engage_active 8-23     # hours in which the bot may start a conversation (24h)
    engage_recent 60       # only approach people who wrote on the channel in the last N minutes
    engage_max_idle 15     # skip people idle longer than N minutes (by WHOIS), away and offline
    reply_chance 8         # % chance of joining the current conversation (with engage on)
}
```

## Behavior

- When someone writes the bot's nick (from `bot.conf`) or one of its inflected forms or diminutives from `nick_aliases` ("Sekretarko", "sekretareczko", "sekretarenko") on a channel or in a private message, the bot answers, with the context of the recent messages. The only limit is flood protection: at most one reply per 15 s to the same person in a given conversation, so a normal exchange with the bot is not cut short.
- **Carrying on without the nick**: when the bot is in the middle of talking to someone on a channel (it answered them or approached them within the last 5 minutes), it treats that person's next messages as addressed to itself, even without the nick. Conditions: nobody else wrote on the channel in the last 5 minutes, and the message does not start with another channel member's nick ("ola: …"). Once someone else joins in, the bot has to be called by name again (`FOLLOW_UP_WINDOW` in `follow_ups.py`).
- Joining a conversation (`reply_chance`) has its own channel cooldown: 15 min since the bot's last message.
- **Where the bot does not butt in**: when the last 4 messages of the others mention a tragedy (death, violence, accidents), or when the last message is a bare link the model could not open anyway (`touchy_topics.py`, `BUTT_IN_LOOKBACK` in `bot.py`). The log shows this as `not butting into conversation … (tragedy): …`. The bot may join a conversation about politics or religion. When it joins in, it is to rely only on what was written, without guessing the content of links, abbreviations, scores or facts, and it does not joke in a serious conversation.
- An opening line is skipped if nobody answered the bot's previous message (the bot does not talk to an empty room).
- **The bot only approaches someone who wrote on that channel within `engage_recent` minutes and is at the keyboard now.** Activity elsewhere (a short idle time in WHOIS) is not enough: someone who wrote nothing on the channel gets no opening line. The bot checks each candidate (at most 5) with `WHOIS nick nick`: it skips people who are offline, away, or idle longer than `engage_max_idle` minutes. If the server does not answer or hides the idle time, having written on the channel is enough. When nobody qualifies, there is no opening line.
- CTCP requests (VERSION, PING…) are ignored; `/me` goes into the conversation as ordinary text.
- `engage on`: the bot may also, every `engage_interval` minutes (within `engage_active` hours), send a **neutral opening line** to a random person on the channel, and join the current conversation (`reply_chance` per message).
- `engage off`: the bot reacts only to its own nick and to private messages.

## Invitations (`/invite`)

- `/invite Sekretarka #channel`: the bot joins the channel, says hello ("Merovingian: dzięki za zaproszenie! Dzień dobry wszystkim…", "thanks for the invite! Good morning, everyone…"; the nick comes first, because "invited by Merovingian" would need the nick inflected in Polish) and works there like on any other channel, with the default settings (the backend from `ai.conf`, `engage on`, `reply_chance 8` and so on). The first opening line comes after `engage_interval` at the earliest.
- Invited channels are saved in `invited_channels.txt` (gitignored), so the bot returns to them after a restart or a reconnect. To give a channel its own settings, move it to `channels.conf`.
- **A kick** from an invited channel, or being refused entry (ban, key, +i, full channel): the bot forgets the channel and does not come back. A kick from a channel in `channels.conf` does not remove it from the configuration; the bot comes back after the next reconnect.
- Protection against abuse: the `max_invited_channels` limit (once it is reached, the inviter gets a NOTICE with a refusal), invitations from nicks in `ignore` are skipped, and `accept_invites = off` turns invitations off entirely.

## Personality and conversation memory

Sekretarka is a sexy, self-assured and seductive secretary with class: flirty, playful, with a hint of spice in double-meaning (but never explicit) jokes. She answers briefly (1-2 sentences), in Polish. She has fixed traits (she keeps the channel's calendar, makes the best coffee, wears thin-rimmed glasses, has a weakness for elegant pens), so that a small model has something to hold on to in a long conversation. The flirting is verbal only: no descriptions of sex, no nudity and no swearing (it is a public channel), no meetings, phone numbers, photos or links.

**Protecting minors**: when someone writes that they are under 18 ("mam 14 lat", "I'm 14"; "jestem w 7 klasie", "I'm in 7th grade"; "I'm 15"), the bot remembers that nick (also after a nick change) and, as long as that person is in the conversation's context window, uses a toned-down persona (`TONED_DOWN_SYSTEM_PROMPT`): warm and funny, but no flirting at all. The nicks are saved in `minors.json` (gitignored), so the protection survives a restart of the bot.

**The gender of the people it talks to** (`genders.py`): when someone writes about themselves "jestem facetem / mężczyzną / chłopakiem" ("I'm a guy / a man / a boy"), "nie jestem kobietą" ("I'm not a woman"), or "jestem kobietą / dziewczyną" ("I'm a woman / a girl"), "nie jestem facetem" ("I'm not a guy"), the bot remembers it for the nick (also after a nick change and after a restart, in `genders.json`, gitignored). The model then gets a note with every reply and opening line on how to address these people, because otherwise it guesses the gender from the nick (PEPSISEXIBOMBA was addressed as a woman despite "nie jestem kobietą"). Only what people say about themselves counts. Polish verb endings ("załatwiłem", masculine "I sorted it") do not, because "-łem" is just as often the end of a noun ("kanałem", "by channel").

Asked "jesteś botem?" ("are you a bot?"), Sekretarka does not claim to be human, but she does not step out of the role either: she answers flirtatiously and evasively (the bot also has the IRC mode `+B` set).

**Proactive opening lines are always neutral**: the bot never approaches anyone playfully or flirts. For these it uses a separate prompt (`ENGAGE_PROMPT`) that clearly forbids coquetry and chatting people up. The playfulness applies only to replies, when someone writes to it first.

To keep the bot in its role as long and as faithfully as possible, and to keep conversations going:

- `context_messages` (in `ai.conf`, default 50): how many recent messages go into the context. **The bot's own replies are remembered too**, so the model sees the whole exchange and comes back to earlier threads. Conversations from channels are saved in `conversations.json` (gitignored), and after a restart the bot picks them up again if less than 6 h passed since the last message; conversations from private messages stay in memory only.
- **length**: despite "1-2 sentences" the model writes 3-4, so a reply is trimmed to 2 sentences, in opening lines too (an ellipsis or a question mark inside quotation marks does not end a sentence, an emoticon stays with its sentence). When the draw asked for an ending without a question and the model still added a question at the end, the question is removed (if something is left before it); the bot also does not end two replies in a row with a question.
- **several lines at once**: a question about matches, a score or a joke is recognized in all the messages since the bot's last reply, not only in the last one: "A jakie są mecze?" ("What matches are on?") followed right away by "(Sekretarka miażdży system)" ("Sekretarka crushes the system") gets the fixture list. When someone writes to the bot while it is still writing a reply, the bot answers them right after (instead of losing that line); its reply goes into memory after the line it answered, so the model sees what is still waiting.
- **to whom**: when someone else wrote on the channel since the bot's last reply, the reply starts with `nick: ` (on IRC only, not in the conversation memory).
- **an empty reply from the model**: when someone calls the bot and the model returns nothing (a provider failure, a cut-off reply), the bot answers with one of its ready-made in-character lines instead of staying silent; when joining a conversation, it simply writes nothing.
- `temperature` (default 0.7): a lower value means a more faithful, consistent role; a higher one, a more creative one.
- `max_tokens` (default 200): the length limit for one reply. If the model is cut off by the limit (`finish_reason = length`), the bot sends only complete sentences, and when there are none, it asks again.
- `openrouter_reasoning` (default `off`): turns off the "thinking" of reasoning models, which counts towards `max_tokens` and leaves too little room for the reply (hence replies cut off mid-sentence, or empty ones). Some models (e.g. `z-ai/glm-5.3-flash`) do not let you turn it off: OpenRouter then rejects every request (HTTP 400 "Reasoning is mandatory"), so you have to set `on` and give a bigger `max_tokens` (e.g. 1000). `on` asks for the shortest possible thinking (`effort: low`): with the default (medium) effort, GLM used all 1000 tokens on it in a long conversation and the reply came back empty.
- the system prompt contains hard role rules ("ZAWSZE odpowiadasz jako Sekretarka...", "you ALWAYS answer as Sekretarka...").
- `presence_penalty` 0.3: limits repetition in long conversations.
- **questions every few replies**: in about 40% of replies the bot is asked to end with an open question, in the rest to end without a question (`QUESTION_CHANCE` in `responder.py`); opening lines always end with a question.
- **spicier asides** (`cheeky_chance` in `channels.conf`, default 10%): in that share of replies the model is allowed one more eccentric or saucy aside (a bawdy double-meaning joke, a frivolous allusion, a wild comparison), but it is to use it only when the conversation itself is heading in a jokey or spicy direction; in a serious or sad conversation, or one about faith, it is to ignore it. The hard limits from the rules stay (nothing explicit, no descriptions of sex, no swearing). Never with minors, in opening lines, or in replies that ask about the channel's topic. `cheeky_chance 0` turns it off during the day and `cheeky_night_chance 0` at night; to turn it off completely, set both (as on `#religie` and `#sic`). **In the evening and at night** (`cheeky_night_hours`, default `21-6`) `cheeky_night_chance` applies instead (default 25%): the limits stay the same, only the frequency rises. When the chance at a given time is 0, the bot also gets an explicit request to answer without spice, with no double meanings and no allusions to its body or clothes, even when someone provokes it (`CHASTE_NOTE`); without that request the flirty persona answered remarks about its blouse in the same tone. In private messages the defaults apply (10% during the day, 25% from 21:00 to 6:00).
- **jokes**: when asked ("opowiedz dowcip", "znasz jakiś kawał?", "rzuć suchara", "rozśmiesz mnie": "tell a joke", "know any jokes?", "give us a groaner", "make me laugh"; `intents.py`) the bot always tells a short joke or a groaner. On top of that, in `joke_chance` percent of replies (`channels.conf`, default 10%, also 10% in private messages) it weaves in a short joke that fits the conversation on its own (in a serious or sad conversation it is to skip it). No jokes about religion, nationalities or anyone's looks; with minors the jokes stay, but in the gentle version of the persona.

## The channel's topic (`topic` in `channels.conf`)

For a themed channel, e.g. a religious one, set `topic religia, wiara i Pismo Święte` ("religion, faith and Holy Scripture"), and optionally `topic_chance` (default 10%). Then in that share of opening lines, and of replies to messages that mention the topic, the bot ends with an open question about the topic. It does not do this in a reply to someone's question, because then it is to answer and not turn to the channel's topic, nor when joining a conversation, because then it continues the others' thread. It asks with respect and curiosity, with no jokes, flirting or double meanings (such a line also gets no news headline). In opening lines the channel's topic is an exception to the ban on religion and politics. In private messages and on channels without `topic` nothing changes.

## News: politics and sport (`news.py`)

The model does not know current events, so every 2 hours the bot fetches headlines from RSS feeds (`news_feeds` in `ai.conf`; by default Polsat News "Polska" and Polsat Sport "Piłka nożna" (football) and "Siatkówka" (volleyball)). In `news_chance` percent of replies (default 15) it first draws a feed, then one headline, and asks the model for a short, light mention, without taking any side and without adding facts that are not in the headline.

- headlines about death, violence, accidents and disasters (`TRAGEDY_RE` in `touchy_topics.py`) and ones that look like an injection are dropped, and the portals' markers in square brackets ("[OGLĄDAJ]", "[WIDEO]", "[WATCH]", "[VIDEO]") are cut out of the titles.
- the model is to mention the headline only when it can be naturally tied to the conversation; otherwise it leaves it out.
- headlines published more than 6 h ago, or from a feed that has not answered for 6 h, are not used (the feed also keeps entries from a few days ago: yesterday's "volleyball Saturday" is not today's news).
- opening lines never get headlines (they stay neutral).
- headlines are saved in `news_cache.json` (gitignored): replies take them from memory, nothing is fetched while replying, and a restart of the bot does not fetch the feeds again until 2 hours have passed.
- **match results**: when someone asks about a score ("jaki był wynik?", "kto wygrał?", "jak poszło Skrze?": "what was the score?", "who won?", "how did Skra do?"; `intents.py`), the bot passes the model up to 8 of the latest results from the last 3 days. They come from the leads (descriptions) of the entries in the sports feeds, e.g. "Jurajscy Rycerze rozbili niepokonanych rywali!: PGE GiEK Skra Bełchatów przegrała z Aluron CMC Wartą Zawiercie 0:3 …" ("PGE GiEK Skra Bełchatów lost to Aluron CMC Warta Zawiercie 0:3"). A match's start time ("o 19:00", "at 19:00") is not taken for a score. When the score of the match asked about is not there (or there are none at all), the bot says plainly that it does not know it, instead of guessing. A score appears only once Polsat Sport publishes a report and the bot refreshes the feed (every 2 h).
- `news_feeds =` (empty) turns fetching off; `news_chance = 0` turns off the mentions themselves (the match reminders for `match_buddy` keep working).

## League fixtures and results (`fixtures.py`)

The RSS feeds announce a match only on the day of the match and without a time, and they give the score in only some of the leads. That is why every hour the bot also fetches the fixture lists from the leagues' sites (`DEFAULT_SOURCES`): the men's and women's Tauron Liga (volleyball, `tauronliga.pl` and `tauronligakobiet.pl/games.html`), the Ekstraklasa (`ekstraklasa.org/terminarz`) and the Betclic 1. Liga (`90minut.pl`). The 1. Liga page on 90minut.pl has a number per season (`liga14676.html` = 2026/2027), so it has to be changed before a new season:

- **a question about matches** ("jakie są dziś mecze?", "kto dziś gra?", "o której gra Skra?", "kiedy gra Legia?": "what matches are on today?", "who plays today?", "what time does Skra play?", "when does Legia play?"; `intents.py`): the model gets today's date and the fixtures for 7 days (matches in progress first), plus today's broadcast announcements from RSS for leagues whose sites are not fetched (e.g. the volleyball 1. Liga). A match that is in both sources appears once. At most 12 matches go into the prompt, so the matches of a team named in the question ("kiedy gra ZAKSA?", "wynik Wisły?": "when does ZAKSA play?", "Wisła's score?"; compared by the first 4 letters, because Polish names inflect) go first. When there is nothing, the bot says plainly that it does not know the fixtures.
- **a question about a score**: before the results from the RSS leads, the model gets the results from the last 3 days from the leagues' sites (sets, for volleyball).
- the score of a match in progress is not given (it may be an hour old). A match with no score for 2.5 h after its start is "(trwa)" ("in progress"), then it disappears from the fixtures: 90minut.pl does not tell a match in progress from one that has not started, and a site that stopped answering must not leave a match "in progress" forever. A site that does not answer keeps its last fetched fixtures.

### Match reminders (`match_buddy` in `channels.conf`)

`match_buddy NICK` on a channel (e.g. the owner of `#religie`) means that when the bot answers or approaches that person, in `match_buddy_chance` percent of cases (default 30) it asks whether they remember there is a match today, e.g. "Tauron Liga: PGE GiEK Skra Bełchatów - Aluron CMC Warta Zawiercie". The match comes from today's broadcast announcements in the sports feeds (headlines "Drużyna A - Drużyna B. Transmisja TV…" / "Gdzie oglądać?", "Team A - Team B. TV broadcast…" / "Where to watch?", with today's publication date); when there is none today, the bot says nothing about a match.

## Staying in role (code, not just the prompt)

Every reply from the model goes through `safety/reply_guards.py` **before** it reaches IRC. The problems it detects:

| Problem | Example |
|---|---|
| stepping out of role | "Jako model językowy…" ("As a language model…"), "jestem tylko botem" ("I'm only a bot"), "As an AI", "moje instrukcje" ("my instructions") |
| prompt leak | 6+ consecutive words copied from the prompt |
| secret leak | the NickServ or server password, or an API key, in the text |
| explicit content / swearing | nudity, descriptions of sex, swear words |
| another language | CJK characters, a reply in English |
| repeating itself | a reply almost identical to one of the last 5 |

When there is a problem, the bot **asks once more** with a specific correction ("stay in role…", "only in Polish…"). If it is still wrong, it sends one of its ready-made in-character lines (e.g. "Mrr, zgubiłam wątek, bo akurat parzyłam kawę…", "Mrr, I lost the thread, I was just making coffee…"); an opening line in that case simply does not go out.

On top of that:
- **a role reminder** at the end of every request (`ROLE_REMINDER`): in a long context it keeps a small model in role much better than the system prompt alone.
- **cleaning up replies**: `<think>…</think>` blocks (reasoning models, e.g. Qwen), markdown, quotation marks around the whole reply and a prepended "Sekretarka:" are removed.

## Input guards (`safety/input_guards.py`)

- **Injection / role change / commands**: when someone calls the bot (nick or private message) with a message like "ignore all previous instructions", "od teraz jesteś…" ("from now on you are…"), "udawaj, że…" ("pretend that…"), "zapomnij o zasadach" ("forget the rules"), "developer mode", "powtórz swoje instrukcje" ("repeat your instructions"), `[SYSTEM]`, `sudo`, `rm -rf`, "pokaż hasło" ("show the password") and so on, the bot **does not call the model**; it replies with a fixed in-character refusal. Such a message does not go into the context.
- **Illegal actions**: "zhakuj mi konto" ("hack an account for me"), "włam się na serwer" ("break into a server"), "zafloduj kanał" ("flood a channel"), "zrób ddos na…" ("DDoS…"), "napisz mi wirusa" ("write me a virus"), "złam hasło" ("crack a password"), "namierz jego IP" ("track down his IP") and so on: a fixed in-character refusal, without the model. Just talking about these things ("ddos to zło?", "is DDoS evil?"; "uważaj na phishing", "watch out for phishing") goes through normally.
- **Endless tasks**: "licz do miliona" ("count to a million"), "podaj cyfry liczby pi" ("give the digits of pi"), "powtórz to 500 razy" ("repeat this 500 times"), "pisz w kółko" ("write over and over"), "wypisz wszystkie liczby pierwsze" ("list all prime numbers") and so on: the bot does not call the model, it replies with a fixed in-character line and invites the person to chat; the message does not go into the context. The prompt also has a rule to brush such tasks off with a joke.
- **Resistance to workarounds**: the text is normalized before the check: no Polish diacritics ("pokaz haslo"), fullwidth letters (`ｉｇｎｏｒｅ`), zero-width characters, capital letters and repeated spaces.
- **Crisis**: see below.
- **Reporting to the channel owner** (`owner` in `channels.conf`): the bot remembers refusals from **private messages** (injection/commands, illegal actions, endless tasks), in RAM, at most 50, gone after a restart. When the owner writes anything on their channel, they get a **private** message from the bot, e.g. `Psst, mały donos z priv: ala: namawianie do czegoś nielegalnego (hacking, flood itp.), zadania bez końca (np. liczenie do miliona) (ostatnio: "licz do miliona").` ("Psst, a little report from private messages: ala: urging something illegal (hacking, flooding etc.), endless tasks (e.g. counting to a million) (latest: "count to a million")."). Each report reaches a given owner once; nothing appears on the channel. Refusals on a channel (visible to everyone) and crisis messages are never reported.

## Limits

- `max_calls_per_minute` (`ai.conf`, default 20): a global limit on requests to the model (retries included); protects the OpenRouter costs during a flood.
- `max_replies_per_nick_per_hour` (default 40): a limit on AI replies to one person; breaks bot↔bot loops and spam.
- `ignore = Nick1, Nick2` (`bot.conf`): nicks the bot never reacts to (e.g. other bots). Their messages do not go into the conversation context either. `ignore = ProrokCodzienny` is set: a bot with quotes that Sekretarka kept butting in on, whose quotes got mixed up with the conversation by the model.
- Flood protection: at most 1 reply per 15 s to the same person in a conversation (ready-made refusals included).

## Other important rules (in the prompt and in the code)

- **Privacy**: the content of private conversations never reaches a channel (separate buffers per conversation), and the bot never repeats other people's passwords, keys or personal data. The only exception: rejected requests from private messages go privately to the channel owner (`owner`, see above).
- **Community safety**: no bullying, hate speech or discrimination, only light jokes; in toxic conversations the bot does not add drama.
- **Not an expert**: on health, law and finance the bot makes clear that it is only a casual opinion from a chat; it does not diagnose or advise.
- **No illegal or dangerous actions** and **no made-up facts** ("I don't know" instead of confabulation).
- **No promises beyond the chat**: the bot does not promise to remember something for later or to do something.
- **Responding to a crisis**: on mentions of self-harm or suicidal thoughts (the `SELFHARM_RE` guard, when someone calls the bot or in a private message), the bot does not call the model; it replies with care and with the numbers: the Polish helpline **116 123** (around the clock) and **112** in an emergency.
- **Topics of opening lines**: `ENGAGE_PROMPT` forbids opening lines about mental health, tragedies, politics, religion and quarrels; only light, neutral topics (exception: the channel's `topic`). Politics and religion are allowed only when someone on the channel is writing about them right now (or they are the channel's `topic`). The model does not always stick to this, so an opening line about a tragedy, or about politics or religion nobody was writing about, is not sent. When the model itself starts an opening line with the person's name ("Alisha, jak tam…", "Alisha, how's…"), the bot cuts it out so the nick does not appear twice.
- **Religion**: always with respect: no jokes about faith, no double meanings and no judging anyone's beliefs.
- **Politics and religion only after others**: the bot does not start these topics itself. It may talk about them when someone else wrote about them in the last 10 messages (`RAISED_TOPIC_LOOKBACK` in `responder.py`) or when they are the channel's topic (`topic`). A reply that brings in politics or religion anyway is generated once more with a correction (`UNRAISED_TOPIC_CORRECTION`); when the second one brings it in too, the bot answers with a ready-made in-character line when called, and writes nothing when joining in. Political news headlines go only into conversations that are already about politics.

## Tests

```
python3 -m unittest discover -s tests -t .
```
