# Changelog

Alla större ändringar dokumenteras här. Formatet följer [Keep a Changelog](https://keepachangelog.com/)
och versionering följer [SemVer](https://semver.org/).

## [Unreleased]

### Added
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
