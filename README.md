# mailseq

CLI-verktyg som kopplar ihop **Gmail** och **HubSpot** för att skicka automatiserade
mejlsekvenser till kontakter hämtade från HubSpot CRM.

- Python 3.11+
- Gmail API (`gmail.send`, `gmail.readonly`) via OAuth 2.0
- HubSpot via Private App Token (default) eller OAuth
- Persistent SQLite-kö som överlever omstart
- Pausar automatiskt om kontakten svarar
- Dry-run som default första gången en sekvens körs

---

## Installation

```bash
git clone <repo-url> mailseq && cd mailseq
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
```

Efter installation finns kommandot `tool` (alias: `mailseq`) på PATH.

---

## Skapa OAuth-credentials

### Gmail (Google Cloud Console)

1. Gå till <https://console.cloud.google.com/> och skapa (eller välj) ett projekt.
2. **APIs & Services → Library** — aktivera **Gmail API**.
3. **APIs & Services → OAuth consent screen** — välj *External* för personliga konton
   eller *Internal* för Google Workspace. Lägg till din mejladress som testanvändare.
4. **APIs & Services → Credentials → Create credentials → OAuth client ID**.
   - Application type: **Desktop app**.
   - Ladda ned JSON och spara som `./credentials/gmail_client_secret.json`
     (eller valfri sökväg, peka ut den via `GMAIL_CLIENT_SECRETS` i `.env`).
5. Kör `tool auth gmail` och godkänn i webbläsaren.

### HubSpot (Private App, rekommenderas)

1. HubSpot → **Settings → Integrations → Private Apps → Create private app**.
2. Ge den namnet *mailseq* och välj scopes:
   - `crm.objects.contacts.read`
   - `crm.objects.contacts.write`
   - `crm.lists.read`
   - `crm.schemas.contacts.read`
   - `sales-email-read`
   - `crm.objects.owners.read`
3. Klicka *Create app* och kopiera access-token.
4. Klistra in tokenet i `.env` som `HUBSPOT_PRIVATE_APP_TOKEN`.

### HubSpot (OAuth, om du behöver flera portaler)

Sätt `HUBSPOT_AUTH_METHOD=oauth`, fyll i `HUBSPOT_CLIENT_ID`, `HUBSPOT_CLIENT_SECRET`
och `HUBSPOT_REDIRECT_URI`, kör sedan `tool auth hubspot`.

---

## Exempel på sekvensfil

Se [`examples/welcome-sequence.yaml`](examples/welcome-sequence.yaml).

```yaml
name: welcome
description: Tre steg för nya leads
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
    subject: "Följer upp kring {{ company }}"
    body_html: |
      <p>Hej {{ firstName }},</p>
      <p>Hur ser det ut på {{ company }} just nu?</p>
```

Tillgängliga variabler: alla HubSpot-properties på kontakten. Vanliga alias:
`{{ firstName }}`, `{{ lastName }}`, `{{ email }}`, `{{ company }}`.

---

## CLI-kommandon

```bash
tool auth gmail                         # OAuth-flöde för Gmail
tool auth hubspot                       # OAuth-flöde för HubSpot (om HUBSPOT_AUTH_METHOD=oauth)

tool sequences list                     # Lista sekvensfiler i ./sequences/ eller aktuell katalog
tool sequences validate <fil>           # Validera en sekvensfil

tool contacts fetch --list-id 42        # Förhandsvisa kontakter i en HubSpot-lista
tool contacts fetch --filter lifecyclestage=lead

tool send --sequence welcome --list-id 42 --dry-run
tool send --sequence welcome --list-id 42 --confirm

tool status                             # Visa status på aktiva sekvenser
tool pause <sekvens-run-id>             # Pausa en pågående sekvens
tool resume <sekvens-run-id>            # Återuppta en pausad sekvens
```

---

## Säkerhet

- API-nycklar ligger i `.env` (git-ignorerad) eller OS-keyring — aldrig i källkod.
- Tokens lagras Fernet-krypterade i `MAILSEQ_DATA_DIR/tokens.enc`.
- Loggar maskerar tokens; mejlinnehåll loggas aldrig.
- Dry-run är default. Riktig körning kräver både `--no-dry-run` och `--confirm`.
- Exponential backoff vid rate-limit-fel (429/5xx) från Gmail och HubSpot.
- Dagskvot (`GMAIL_DAILY_LIMIT`) räknas mot `SendLog`-tabellen och stoppar batchen vid tak.

## GDPR / opt-out

Kontakter exkluderas automatiskt när:
- HubSpot-egenskapen `hs_email_optout` är `true`, eller
- E-postadressen finns i den lokala opt-out-filen `MAILSEQ_DATA_DIR/opt_out.txt`
  (en adress per rad, `#` för kommentarer).

Lägg till manuellt via Python-API:

```python
from mailseq.gdpr import add_opt_out
add_opt_out("customer@example.com")
```

## Reply-detektion

Innan nästa steg skickas hämtas tråden via `gmail.readonly`. Finns det ett meddelande
i tråden från en annan avsändare än oss markeras kontakten som `paused` med
`paused_reason=reply` och fortsatta steg skippas.

---

## Tester

```bash
pytest
```

---

## Mappstruktur

```
src/mailseq/
├── cli/          # Typer-baserad CLI
├── auth/         # OAuth och token-lagring
├── providers/    # Gmail- och HubSpot-klienter
├── sequences/    # Sekvens-schema, loader, templating
├── scheduler/    # Kö, worker, rate-limit, reply-watch
├── models/       # SQLAlchemy-modeller
└── gdpr.py       # Opt-out-hantering
```
