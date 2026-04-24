# Changelog

Alla större ändringar dokumenteras här. Formatet följer [Keep a Changelog](https://keepachangelog.com/)
och versionering följer [SemVer](https://semver.org/).

## [Unreleased]

### Added – användarvänlighet
- `tool setup`: interaktiv första uppsättning som guidar genom Gmail-OAuth
  och HubSpot-Private App, skriver `.env` och kopierar exempel-sekvens.
- `tool doctor`: diagnostik som verifierar `.env`, credentials, tokens,
  HubSpot-anrop och sekvensfiler.
- `tool contacts lists`: visar alla HubSpot-listor med ID, namn och storlek.
- `tool sequences new`: interaktiv wizard för att skapa en sekvens-YAML.
- `tool send` är interaktivt när flaggor saknas: meny för sekvens, meny för
  HubSpot-lista, och bekräftelse innan riktiga utskick.
- Progress bar under `tool send` med `--watch`-läge som skickar tills kön är tom.

### Added – pacing och volym
- `scheduler.pacing.PacingPolicy`: sprider utskick med jitter (`--min-interval`,
  `--max-interval`) och håller sig inom `--start-hour`–`--end-hour` lokal tid.
- `--daily-cap` för att begränsa utskick per kalenderdygn (default 500 för gratis Gmail).
- Automatiskt: jobb schemalagda utanför arbetstiden skjuts till nästa arbetsdag.

### Added – ursprunglig implementation
- Projektskelett med Typer-baserad CLI (`tool` / `mailseq`).
- Pydantic-baserad sekvensmodell med YAML/JSON-loader och Jinja2-templating.
- Gmail OAuth (installed-app flow) med Fernet-krypterad tokenlagring.
- HubSpot Private App-klient för kontaktläsning och engagement-logg.
- SQLite-backad kö via SQLAlchemy 2.0 och APScheduler-worker.
- Rate limiting för Gmails dagsgränser (token-bucket per dag).
- Reply-detektion via `gmail.readonly` som pausar sekvens vid svar.
- Dry-run-läge som default vid första körning per sekvens.
- Kommandon: `auth`, `sequences list|validate`, `contacts fetch`, `send`, `status`, `pause`, `resume`.
- Exempel-sekvens `examples/welcome-sequence.yaml`.
- GDPR-opt-out: exkludera kontakter som avregistrerat sig.
- Enhetstester för templating, sekvensvalidering, schemaläggning och HubSpot-sync.
