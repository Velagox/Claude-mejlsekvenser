# mailseq

CLI-verktyg som kopplar ihop **Gmail** och **HubSpot** för att skicka
automatiserade mejlsekvenser till kontakter från HubSpot.

- **Barnvänligt**: `tool setup` guidar dig i webbläsaren. `tool send` är interaktivt.
- **Säkert**: dry-run som default, pacing och jitter så Gmail inte flaggar dig som spam.
- **Smart**: pausar automatiskt om kontakten svarar. Överlever omstart (SQLite-kö).

---

## Snabbstart (3 steg)

```bash
# 1. Installera
pip install -e .

# 2. Kör setup – guidar dig igenom Gmail + HubSpot
tool setup

# 3. Skicka!
tool send
```

Första gången är `tool send` helt interaktivt: du väljer sekvens från en meny,
väljer HubSpot-lista från en meny, och ser exakt vad som skickas innan något
går iväg.

---

## Vanliga kommandon

```bash
tool setup               # Första uppsättning (kör detta först!)
tool doctor              # Kontrollera att allt är rätt inställt

tool contacts lists      # Visa dina HubSpot-listor med namn och antal
tool contacts fetch --list-id 42   # Förhandsvisa kontakter

tool sequences new       # Skapa en ny mejlsekvens interaktivt
tool sequences list      # Lista alla sekvensfiler
tool sequences validate sequences/welcome.yaml

tool send                # Interaktivt: meny → meny → torrkörning
tool send --no-dry-run   # Riktig körning (med pacing och progress bar)

tool status              # Visa alla körningar
tool pause 1             # Pausa körning 1
tool resume 1            # Återuppta körning 1
```

---

## Skicka 200–300 mejl per dag

Verktyget använder [pacing](#pacing) per default: det fördelar utskicken över
arbetsdagen (09:00–17:00 lokal tid) med 45–150 sekunders slumpmässiga mellanrum.
Det skyddar Gmail-kontots rykte och håller dig under 500/dag-gränsen.

```bash
tool send --no-dry-run \
  --min-interval 60 --max-interval 180 \
  --start-hour 9 --end-hour 17 \
  --daily-cap 300
```

För 300 mejl med 60–180 sekunders mellanrum tar det ca 10 timmar — det spänner
över två arbetsdagar. Verktyget kör `--watch`-läge: det skickar det som är due,
sover tills nästa är due, och fortsätter tills kön är tom. Du kan trycka
`Ctrl+C` när som helst; jobben ligger kvar i kön och du kör kommandot igen
nästa dag.

### Rekommenderat för nya Gmail-konton

Värm upp kontot genom att börja lågt:

| Dag | Antal mejl | `--min-interval` | `--max-interval` |
|-----|-----------|------------------|------------------|
| 1–3 | 50        | 90               | 240              |
| 4–7 | 100       | 60               | 180              |
| 8+  | 200–300   | 45               | 150              |

---

## Setup manuellt (om du vill hoppa över `tool setup`)

### Gmail (Google Cloud Console)

1. <https://console.cloud.google.com/> → skapa ett projekt
2. **APIs & Services → Library** → aktivera **Gmail API**
3. **APIs & Services → OAuth consent screen** → External → lägg till din mejl
   som testanvändare
4. **Credentials → Create credentials → OAuth client ID** → Desktop app → ladda ner JSON
5. Spara som `./credentials/gmail_client_secret.json`
6. Kör `tool auth gmail`

### HubSpot (Private App)

1. HubSpot → **Settings → Integrations → Private Apps → Create private app**
2. Namn: *mailseq*. Scopes:
   - `crm.objects.contacts.read`
   - `crm.objects.contacts.write`
   - `crm.lists.read`
   - `crm.schemas.contacts.read`
   - `sales-email-read`
3. Klistra in tokenet i `.env` som `HUBSPOT_PRIVATE_APP_TOKEN`

---

## Exempel på sekvensfil

Se [`examples/welcome-sequence.yaml`](examples/welcome-sequence.yaml).
Variabler: alla HubSpot-properties på kontakten, inkl. alias:
`{{ firstName }}`, `{{ lastName }}`, `{{ email }}`, `{{ company }}`.

```yaml
name: welcome
stop_on_reply: true
steps:
  - id: intro
    delay: 0h
    subject: "Hej {{ firstName }}!"
    body_text: |
      Hej {{ firstName }},
      kul att {{ company }} är nyfikna på oss.
  - id: followup
    delay: 2d
    subject: "Uppföljning kring {{ company }}"
    body_html: |
      <p>Hej {{ firstName }},</p>
      <p>Hur ser det ut på {{ company }} just nu?</p>
```

---

## Pacing

Pacing styrs via CLI-flaggorna:

| Flagga            | Default | Effekt                                        |
|-------------------|---------|-----------------------------------------------|
| `--pace/--no-pace`| på      | Slå av pacing helt (inte rekommenderat)       |
| `--min-interval`  | 45      | Minsta sekunder mellan utskick                |
| `--max-interval`  | 150     | Största sekunder mellan utskick               |
| `--start-hour`    | 9       | Tidigaste timma (lokal tid) för utskick       |
| `--end-hour`      | 17      | Senaste timma (lokal tid) för utskick         |
| `--daily-cap`     | 500     | Maxi antal mejl per kalenderdygn              |
| `--watch`         | på      | Stanna kvar och skicka tills kön är tom       |

Om ett utskick faller utanför arbetstiden skjuts det fram till nästa dags
`start-hour`. Kvarstående jobb ligger i SQLite-kön så du kan avbryta med
`Ctrl+C` och återuppta med samma `tool send`-kommando senare.

---

## Säkerhet

- API-nycklar ligger i `.env` (git-ignorerad) eller OS-keyring — aldrig i källkod.
- Tokens lagras Fernet-krypterade i `MAILSEQ_DATA_DIR/tokens.enc`.
- Loggar maskerar tokens; mejlinnehåll loggas aldrig.
- Dry-run är default. Riktig körning kräver explicit `--no-dry-run`.
- Exponential backoff vid rate-limit (429/5xx) från Gmail och HubSpot.
- Dagskvot (`--daily-cap` / `GMAIL_DAILY_LIMIT`) stoppar batchen vid tak.

## GDPR / opt-out

Kontakter exkluderas automatiskt när:
- HubSpot-egenskapen `hs_email_optout` är `true`, eller
- E-postadressen finns i den lokala opt-out-filen `MAILSEQ_DATA_DIR/opt_out.txt`
  (en adress per rad, `#` för kommentarer).

## Reply-detektion

Innan nästa steg skickas hämtas tråden via `gmail.readonly`. Finns det ett
meddelande i tråden från en annan avsändare än oss markeras kontakten som
`paused` och fortsatta steg skippas.

---

## Tester

```bash
pip install -e ".[dev]"
pytest
```

## Mappstruktur

```
src/mailseq/
├── cli/          # Typer-baserad CLI (setup, doctor, send, ...)
├── auth/         # OAuth och Fernet-krypterad token-lagring
├── providers/    # Gmail- och HubSpot-klienter
├── sequences/    # Sekvens-schema, loader, Jinja2-templating
├── scheduler/    # Kö, worker, rate-limit, pacing, reply-watch
├── models/       # SQLAlchemy-modeller (SQLite)
└── gdpr.py       # Opt-out-hantering
```
