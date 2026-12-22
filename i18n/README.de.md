<div align="center">
  <img src="../docs/huong-dan-cai-dat/img/notebook.jpg" alt="ResearchBook: Antworten mit anklickbaren Quellenangaben, Quellen und Studio nebeneinander" width="820"/>

  # ResearchBook - Lokale Alternative zu NotebookLM

  **Chatte mit deinen PDFs, Word-Dateien, Präsentationen und Webseiten. Jede Antwort zitiert die genaue Textstelle, sodass du sie mit einem Klick überprüfen kannst.**

  **Läuft auf deinem Computer (Windows, macOS, Linux), funktioniert mit deinem eigenen Schlüssel für Gemini, OpenAI, Claude oder DeepSeek und lässt sich per MCP mit Claude Code, Codex und Antigravity verbinden.**

  [![npm](https://img.shields.io/npm/v/researchbook?color=CA7A5E&label=npm)](https://www.npmjs.com/package/researchbook)
  [![Downloads](https://img.shields.io/npm/dm/researchbook?color=CA7A5E&label=downloads)](https://www.npmjs.com/package/researchbook)
  [![GHCR](https://img.shields.io/badge/GHCR-researchbook-blue?logo=github)](https://github.com/researchbook-team/ResearchBook/pkgs/container/researchbook)
  [![MCP](https://img.shields.io/badge/MCP-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity-8A2BE2)](#-mit-ki-assistenten-nutzen-mcp)
  [![ResearchBook MCP server](https://glama.ai/mcp/servers/researchbook-team/ResearchBook/badges/score.svg)](https://glama.ai/mcp/servers/researchbook-team/ResearchBook)
  [![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE)

  [🚀 Schnellstart](#-schnellstart) • [💡 Funktionen](#-hauptfunktionen) • [🤖 MCP](#-mit-ki-assistenten-nutzen-mcp) • [🐳 Docker](#-docker) • [❓ FAQ](#-faq)

  [🇬🇧 English](../README.md) • [🇻🇳 Tiếng Việt](./README.vi.md) • [🇫🇷 Français](./README.fr.md) • [🇨🇳 简体中文](./README.zh-CN.md) • [🇪🇸 Español](./README.es.md)
</div>

---

## 🤔 Warum ResearchBook?

**Lesen mit KI bedeutet meist, die Kontrolle abzugeben:**

- ❌ Deine Dokumente liegen in der Cloud eines anderen
- ❌ Antworten klingen überzeugend, aber du siehst nicht, woher sie stammen
- ❌ Ein KI-Anbieter, ein Abo, ein Preis
- ❌ Gescannte PDFs, Präsentationen und Tabellen lassen sich kaum durchsuchen
- ❌ Dein Coding-Assistent kann die Paper in deinen Notizen nicht lesen

**ResearchBook löst das:**

- ✅ **Lokal zuerst** - Notebooks, Notizen und Schlüssel bleiben in einem Ordner auf deinem Computer. Kein Konto.
- ✅ **Anklickbare Quellenangaben** - jede Aussage bekommt ein `[1]`; ein Klick öffnet genau die Textstelle und Seite.
- ✅ **Deine eigene KI** - Gemini (kostenlose Stufe), OpenAI, Claude, DeepSeek, Grok, Mistral, Qwen und über 10 weitere, dazu jedes OpenAI- / Anthropic-kompatible Gateway. Tägliche und monatliche Ausgabenlimits inklusive.
- ✅ **Echte Dokumente** - PDF (auch gescannt, per OCR), Word, PowerPoint, Excel, EPUB, OpenDocument (ODT/ODS/ODP), HTML, Bilder, Markdown, eingefügter Text, Webseiten, YouTube-Videos, Audio- und Videodateien.
- ✅ **Studio** - Zusammenfassungen, FAQs, Lernhilfen, ausführliche Berichte, PowerPoint-Präsentationen, Quizze, Mindmaps, Lernkarten, Audio-Zusammenfassungen und deine eigenen Prompt-Vorlagen.
- ✅ **MCP-Server** - Claude Code, Codex, Antigravity, Cursor und VS Code können deine Notebooks durchsuchen und zitieren.

---

## 🔄 So funktioniert es

```
┌──────────────────────────┐        ┌──────────────────────────────────────┐
│  Deine Quellen           │        │  ResearchBook (auf deinem Computer)  │
│  PDF · Office · EPUB     │ ─────► │  • Text extrahieren (+ OCR für Scans)│
│  Bilder · Web · YouTube  │        │  • in Passagen teilen, Seiten merken │
└──────────────────────────┘        │  • Stichwortsuche (BM25)             │
                                    │  • semantische Suche (lokales        │
┌──────────────────────────┐        │    Modell oder Embedding-API)        │
│  Claude Code · Codex     │ ◄────► │  • MCP-Server (rsbook mcp)           │
│  Antigravity · Cursor    │  MCP   └───────────────┬──────────────────────┘
└──────────────────────────┘                        │ Frage + relevante Passagen
                                                    ▼
                                    ┌──────────────────────────────────────┐
                                    │  Dein KI-Anbieter (dein Schlüssel)   │
                                    │  Gemini · OpenAI · Claude · DeepSeek │
                                    └───────────────┬──────────────────────┘
                                                    ▼
                                    Antwort mit Quellenangaben [1] [2] → zum Prüfen anklicken
```

---

## ⚡ Schnellstart

**1. Installieren** - benötigt [Node.js](https://nodejs.org) 18+ (LTS). Python wird automatisch heruntergeladen.

```bash
npm i -g researchbook
rsbook
```

Unter Windows führst du diese Befehle in der **Eingabeaufforderung** (`cmd`) aus. Der erste Start dauert ein paar Sekunden bis ein paar Minuten, danach erscheint ein Menü: Drücke **Enter** bei *ResearchBook im Browser öffnen* (`http://127.0.0.1:8000`). Lieber Container? Siehe [Docker](#-docker).

**2. KI-Anbieter verbinden** - **Einstellungen** (Zahnrad-Symbol) → **KI & API** → Anbieter wählen → **Schlüssel holen** → einfügen → **Schlüssel speichern**. Google Gemini hat eine kostenlose Stufe und ist der einfachste Einstieg.

**3. Notebook anlegen, Quellen hinzufügen, fragen** - drücke `N` für ein neues Notebook und `A`, um Quellen hinzuzufügen (oder ziehe Dateien hinein), und frag dann:

> *„Wie hat jede Studie ihre Teilnehmer ausgewählt? Zitiere jeweils den Methodenteil.“*

Klicke in der Antwort auf `[1]`, `[2]`, um die Originalstellen zu lesen. Die Oberfläche gibt es auf English, Tiếng Việt, Français, 简体中文, Español und Deutsch (Flaggen-Schaltfläche in der oberen Leiste).

---

## 💡 Hauptfunktionen

### 💬 Antworten, die du überprüfen kannst

- Nummerierte Quellenangaben `[n]` für jede Aussage; mit der Maus darüberfahren zeigt eine Vorschau, ein Klick öffnet die Textstelle in ihrer Quelle.
- Frag nach Kapitel, Abschnitt oder Artikel (*„Was steht in Kapitel 3?“*, *„Artikel 5“*), und die KI liest genau diesen Teil vollständig.
- Antwortstil (Standard, Lerncoach oder eigene Anweisungen) und Länge (kurz / mittel / lang / automatisch).
- Antwortsprache pro Notebook: wie die Frage oder immer Englisch / Vietnamesisch / Französisch / Chinesisch / Spanisch / Deutsch. Frag in einer Sprache nach Dokumenten in einer anderen; die Frage wird übersetzt, damit die richtigen Stellen gefunden werden.
- Mehrere Chats pro Notebook, Vorschläge für Folgefragen, jede Antwort als Notiz speichern, mit einem Klick mit einem anderen Modell erneut versuchen.
- Diagramme (Mermaid) werden direkt in Antworten und Notizen gezeichnet.

### 🔎 Stichwortsuche + semantische Suche (RAG)

- Die passenden Stellen werden gefunden, bevor irgendetwas an die KI geht: Die Stichwortsuche (BM25) kommt mit Akzenten, Tippfehlern, Plural und Abkürzungen auf Englisch, Französisch, Spanisch, Deutsch, Chinesisch und Vietnamesisch zurecht.
- Die semantische Suche findet die richtige Stelle, auch wenn andere Wörter verwendet werden. Kostenlos und offline mit der lokalen Verständnis-Engine: [Basis](https://www.npmjs.com/package/researchbook-e5-vien) (Englisch, Vietnamesisch, Französisch) oder [Erweitert](https://www.npmjs.com/package/researchbook-e5-multi) (zusätzlich Chinesisch, Spanisch, Deutsch, Japanisch, Koreanisch, Russisch…; empfohlen für chinesische, spanische oder deutsche Dokumente), oder mit Embeddings von Gemini, OpenAI, Voyage AI, Cohere oder Jina AI.
- Weitere lokale Modelle: BGE-M3 (beste Qualität, über 100 Sprachen) und Granite 97M (leicht), dazu optional ein lokales Reranking (BGE Reranker v2 M3). Jedes davon ist ein eigenes Add-on unter **Einstellungen → Add-ons**: Heruntergeladen wird erst, wenn du es installierst, und du kannst jedes wieder entfernen, um Speicherplatz freizugeben.
- Kleine Notebooks werden vollständig gesendet; bei großen wird automatisch auf die Suche umgeschaltet.
- **Alle Notebooks durchsuchen** auf einmal oder **die KI über alle Notebooks fragen**: Sie plant ein paar Suchen und schreibt daraus eine einzige Antwort mit Quellenangaben (passwortgeschützte Notebooks werden übersprungen).

### 🎓 Studio

Mach aus deinen Quellen Zusammenfassungen, FAQs, Lernhilfen, Quizze, Mindmaps, Lernkarten und Audio-Zusammenfassungen (im Podcast-Stil, mit zwei Sprechern oder einer Erzählstimme), außerdem:

- **Bericht** - ein ausführlicher Bericht mit ordentlichem Titel, Abschnitten und Quellenangaben, geschrieben nach deinen Anweisungen.
- **Präsentation** - Folien nach deinen Anweisungen, in der App als Vorschau angezeigt und als PowerPoint-Datei `.pptx` heruntergeladen (mit Sprechernotizen und einer Quellenfolie).
- **Prompt-Vorlagen** - Wähle eine fertige Vorlage (Analyse wissenschaftlicher Artikel, Argumentation kritisch prüfen, Begriffe und Konzepte…) oder schreib deine eigene, führe sie für eine einzelne Quelle aus oder lass sie automatisch für jede neue Quelle laufen.

Jede Aufgabe fragt dich zuerst nach deinen Anweisungen und lässt dich Quellen nur für diese Erstellung abwählen, damit die KI nur liest, was du brauchst (und weniger Tokens verbraucht). Ergebnisse werden als Notizen gespeichert und lassen sich als `.md`, `.txt` oder `.docx` herunterladen.

### 🎬 YouTube, Audio und Video

Füge einen YouTube-Link ein, um seine Untertitel mit Zeitmarken zu importieren (kein API-Schlüssel nötig). Audiodateien (MP3, M4A, WAV…) und Videodateien (MP4, MOV, WebM) transkribiert Google Gemini mit Zeitmarken (braucht einen Gemini-Schlüssel). Ist eine Datei oder ein Link schon im Notebook, wirst du vor dem erneuten Hinzufügen gefragt.

### 💰 Kostenkontrolle

Du bezahlst die Anbieter direkt für das, was du nutzt. Tägliche und monatliche Limits (in USD oder in Tokens für eigene Gateways), ein Kosten-Dashboard, genaues Token-Zählen und Prompt-Caching halten die Rechnung vorhersehbar.

### 🗂️ Organisieren und schützen

Notebooks anheften, Symbole und Beschreibungen, Quellenordner, Quellen aktivieren / deaktivieren, passwortgeschützte Notebooks, Notebooks als `.zip` exportieren / importieren, Backups mit einem Klick (automatisch vor jedem Update), helles / dunkles Design, sechs Schriftarten (darunter Times New Roman und Arial), Tastenkürzel (`?`). Öffne deine Notebooks vom Smartphone im selben WLAN (verschlüsselt, passwortgeschützt).

---

## 🌐 Unterstützte KI-Anbieter

Google Gemini · OpenAI · Anthropic (Claude) · DeepSeek · xAI (Grok) · Mistral · Qwen · Z.ai (GLM) · Kimi · MiniMax · Meta · Microsoft AI · Cohere · Groq · OpenRouter · Perplexity · Command Code · Cerebras · NVIDIA · Together AI sowie jedes **OpenAI-kompatible** oder **Anthropic-kompatible** Gateway (auch lokale Modelle). Ein Anbieter reicht; jedes Notebook wählt sein eigenes Modell.

---

## 🤖 Mit KI-Assistenten nutzen (MCP)

ResearchBook bringt einen lokalen **MCP**-Server (Model Context Protocol) mit. Claude Code, Claude Desktop, OpenAI Codex, Google Antigravity, Cursor, VS Code und Gemini CLI können deine Notebooks auflisten, Textstellen mit Seitenzahlen suchen, Quellen lesen, Dateien hinzufügen, Notizen speichern und Studio nutzen. Ist ResearchBook nicht geöffnet, startet es im Hintergrund.

**Schritt für Schritt, mit Bildern** - **Einstellungen → MCP** in der App: KI-App wählen und jeden Befehl per Klick kopieren.

**Schnellste Einrichtung** - lass `rsbook` sich selbst in die MCP-Konfiguration deiner App eintragen (andere Server bleiben erhalten, eine Sicherung `.researchbook.bak` wird angelegt), oder gib eine fertige Konfiguration zum Einfügen aus:

```bash
rsbook mcp install claude-desktop   # oder: claude-code, codex, antigravity, cursor, vscode, gemini
rsbook mcp config                   # Konfiguration für alle Apps ausgeben
rsbook mcp config codex             # nur eine App
```

Manuelle Konfiguration (`mcpServers`):

```json
{
  "mcpServers": {
    "researchbook": { "command": "rsbook", "args": ["mcp"] }
  }
}
```

Unter Windows verwendest du `"command": "cmd", "args": ["/c", "rsbook", "mcp"]`. Für Codex (`~/.codex/config.toml`) fügst du eine Tabelle `[mcp_servers.researchbook]` mit denselben `command` / `args` und `tool_timeout_sec = 300` hinzu.

| Werkzeug | Was es macht | Kosten |
|---|---|---|
| `search_notebook` | Findet Textstellen in einem Notebook oder in **allen Notebooks**, komplett auf deinem Computer | Kostenlos |
| `list_notebooks`, `list_sources`, `read_source`, `get_chunk`, `list_notes`, `read_note`, `list_models`, `list_templates`, `list_chat_sessions`, `read_chat`, `server_info` | Notebooks durchsuchen, Quellen Seite für Seite lesen, Notizen und frühere Unterhaltungen lesen | Kostenlos |
| `add_file_source`, `add_url_source`, `add_text_source`, `wait_sources` | Lokale Dateien, Webseiten oder Text hinzufügen und warten, bis sie indexiert sind (meldet Scans ohne lesbaren Text) | Kostenlos* |
| `create_notebook`, `create_note`, `update_notebook`, `update_source`, `update_note` | Notebooks anlegen und umbenennen, Quellen ein- und ausschalten, Markdown-Notizen schreiben und bearbeiten | Kostenlos |
| `delete_notebook`, `delete_source`, `delete_note` | Löschen, erst nach einer Vorschau und einem zweiten Aufruf mit der ID und `confirm=true` | Kostenlos |
| `ask_notebook` | Die eigene KI von ResearchBook antwortet mit Quellenangaben; setzt eine Unterhaltung fort oder beginnt eine neue | **Kostenpflichtig** |
| `ask_all_notebooks` | Eine Antwort mit Quellenangaben aus allen Notebooks auf einmal | **Kostenpflichtig** |
| `create_studio_note` | Studio-Zusammenfassungen, FAQs, Quizze, Mindmaps, Lernkarten, Berichte, Präsentationen oder eigene Prompt-Vorlagen, für alle oder ausgewählte Quellen | **Kostenpflichtig** |
| `task_status`, `cancel_task` | Mit `background=true` gestartete Arbeit verfolgen oder stoppen | Kostenlos |

\* Gescannte PDFs und Bilder nutzen deinen KI-Schlüssel für die OCR. Kostenpflichtige Werkzeuge halten deine Ausgabenlimits ein und stoppen, wenn der Assistent abbricht. Lange Antworten und Studio können `background=true` nutzen, damit der Assistent nicht in eine Zeitüberschreitung läuft.

Notebooks lassen sich per ID oder Titel ansprechen, mit oder ohne Akzente (`lich su` findet `Lịch sử`). Fehler tragen einen Code wie `NOT_FOUND`, `LOCKED` oder `BUDGET` und sagen, ob ein erneuter Versuch helfen kann.

**Prompts**: `research_question`, `summarize_notebook`, `literature_review` (in Claude Code: `/mcp__researchbook__research_question`).

- Passwortgeschützte Notebooks sind über MCP nie verfügbar.
- Nur-Lese-Modus (blendet Werkzeuge aus, die etwas hinzufügen, bearbeiten, löschen oder Geld kosten): setze `RESEARCHBOOK_MCP_READONLY=1` im `env` des Servers.
- `add_file_source` liest nur aus Dokumente, Downloads, Desktop und OneDrive (nie aus versteckten Ordnern wie `.ssh`), bis zu 10 Dateien à 50 MB. Weitere Ordner erlaubst du mit `RESEARCHBOOK_MCP_FILE_DIRS` (unter Windows mit `;` getrennt, sonst mit `:`).

---

## 🐳 Docker

Images für `linux/amd64` und `linux/arm64` werden in der GitHub Container Registry veröffentlicht:

```bash
docker run -d --name researchbook --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v researchbook-data:/data \
  ghcr.io/researchbook-team/researchbook:latest
```

Öffne `http://127.0.0.1:8000`. Alles (Notebooks, Notizen, API-Schlüssel, Backups, lokale Modelle) liegt im Volume `/data`. Oder nutze die [`docker-compose.yml`](../docker-compose.yml) in diesem Repository: `docker compose up -d`.

- **Update**: `docker pull ghcr.io/researchbook-team/researchbook:latest`, danach den Container neu erstellen (die Daten bleiben im Volume). Eine feste Version wählst du mit einem Tag wie `:1.9.7`.
- **Sicherheit**: Auf dem Hauptport gibt es keine Anmeldung. Behalte das Präfix `127.0.0.1:`, damit nur dieser Computer darauf zugreifen kann. Anfragen, deren `Host` nicht `localhost` / `127.0.0.1` ist, werden abgelehnt, sofern sie nicht in `ALLOWED_HOSTS` stehen.
- Der Container läuft als Benutzer ohne Root-Rechte. Den Zugriff per Smartphone und den Befehl `rsbook` gibt es nur bei der Desktop-Installation.

---

## ⌨️ Der Befehl `rsbook`

| Befehl | Was er macht |
|---|---|
| `rsbook` | Startet ResearchBook (Menü: im Browser öffnen, Protokolle, Fehlerbericht, Update, Sprache, Beenden) |
| `rsbook stop` | Beendet ResearchBook |
| `rsbook status` | Läuft es oder nicht, Version, Speicherbelegung, verfügbares Update |
| `rsbook update` | Aktualisiert auf die neueste Version (oder klick in der App auf **Update installieren**) |
| `rsbook lang de` | Sprache im Terminal: `en`, `vi`, `fr`, `zh`, `es`, `de` |
| `rsbook mcp config` | Fertige MCP-Konfiguration zum Einfügen für KI-Assistenten |
| `rsbook mcp install cursor` | ResearchBook in die MCP-Konfiguration einer KI-App eintragen |
| `rsbook report` | Erstellt einen Fehlerbericht (ohne Dokumente, ohne API-Schlüssel) |
| `rsbook uninstall` | Löscht die Daten von ResearchBook und deinstalliert es (mit Rückfrage) |
| `rsbook --port 8080` | Verwendet einen anderen Port |

---

## 🔒 Daten & Datenschutz

- Alles liegt in `~/.researchbook` (`%USERPROFILE%\.researchbook` unter Windows). Updates behalten deine Daten; `rsbook uninstall` entfernt nur, was ResearchBook selbst angelegt hat.
- **Lokal gespeichert, verarbeitet, wo du es willst.** Wenn du einen Cloud-KI-Anbieter nutzt, sendet ResearchBook deinen Schlüssel und nur das, was die Aufgabe braucht: die Frage und die relevanten Textstellen für Chat und Studio, gescannte Seiten für die OCR, den Text der Passagen für Embedding-APIs. Mit der lokalen Verständnis-Engine bleibt die Suche komplett auf deinem Computer.
- API-Schlüssel werden nie wieder vollständig angezeigt; ein gespeicherter Schlüssel für ein eigenes Gateway wird nur an die Adresse gesendet, für die er gespeichert wurde.
- Notebook-Passwörter schützen den Zugriff in der App, verschlüsseln aber keine Dateien. Backups enthalten auch geschützte Notebooks, also bewahre sie sorgfältig auf.
- Die App lauscht nur auf `127.0.0.1`. Webseiten als Quellen müssen öffentliche Internetadressen sein, sofern sie nicht in `URL_ALLOW_HOSTS` erlaubt sind.
- Kein Konto, keine Werbung, keine Telemetrie. Außer mit deinem KI-Anbieter verbindet sich ResearchBook nur mit dem Internet, um beim ersten Start Python herunterzuladen, nach Updates zu suchen, die Add-ons und lokalen Modelle herunterzuladen, die du installierst, und Webseiten sowie YouTube-Untertitel abzurufen, die du hinzufügst. Audio- und Videodateien, die du hinzufügst, werden zur Transkription an Gemini hochgeladen.

---

## ❓ FAQ

**Ist es kostenlos?** ResearchBook ist kostenlos und Open Source (MIT). Du bezahlst deinen KI-Anbieter für die Nutzung oder verwendest die kostenlose Stufe von Gemini; die lokale Suche ist kostenlos.

**Was ist anders als bei NotebookLM?** Deine Notebooks bleiben auf deinem Computer, du wählst KI-Anbieter und Modell, Quellenangaben öffnen genau die Textstelle, und Coding-Assistenten können deine Notebooks über MCP nutzen.

**Funktioniert es offline?** Lesen, Organisieren und die lokale Suche funktionieren offline. Antworten und Studio brauchen den KI-Anbieter, den du eingerichtet hast (oder ein lokales Modell hinter einem OpenAI-kompatiblen Gateway).

**Welche Sprachen?** Die Oberfläche gibt es auf Englisch, Vietnamesisch, Französisch, Chinesisch, Spanisch und Deutsch. Die KI antwortet in allen sechs Sprachen (oder in der Sprache deiner Frage); die erweiterte Verständnis-Engine durchsucht Dokumente in vielen weiteren Sprachen.

**Kann mein Assistent passwortgeschützte Notebooks lesen?** Nein. Diese Notebooks sind nur in der Web-App verfügbar.

---

## 🐛 Fehlerbehebung

| Problem | Lösung |
|---|---|
| PowerShell meldet `running scripts is disabled` | Nutze stattdessen die **Eingabeaufforderung** (`cmd`) |
| `'npm'` oder `'rsbook' is not recognized` | Schließ das Terminal und öffne ein neues |
| Kein Modell zur Auswahl | **Einstellungen → KI & API**, einen Schlüssel einfügen |
| „Invalid API key“ / „Quota exceeded“ | Schlüssel neu eingeben, Guthaben prüfen oder **Mit anderem Modell erneut versuchen** |
| Gescanntes PDF / Bild hat keinen Text | Braucht einen Schlüssel für Gemini, Claude oder OpenAI; danach im ⋮-Menü der Quelle **Erneut verarbeiten** |
| Eine Webseite lässt sich nicht abrufen | Die Seite blockiert automatische Tools oder verlangt eine Anmeldung: kopiere den Text und nutze **Text einfügen** |
| Alles andere | **Einstellungen → Über → Fehlerbericht erstellen** (oder `rsbook report`) und an ein [Issue](https://github.com/researchbook-team/ResearchBook/issues) anhängen |

---

## 🛠️ Technik

FastAPI + Uvicorn · SQLite (WAL, FTS5) · React 19 + Vite + TypeScript + Tailwind · ONNX Runtime (multilingual-e5-small, BGE-M3, Granite 97M, BGE Reranker v2 M3) · httpx (keine Hersteller-SDKs) · Node.js-CLI und MCP-Server (ohne Abhängigkeiten).

Doku für Entwickler (aus dem Quellcode starten, Konfiguration, Sicherheit, Tests, Releases): [docs/development.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/development.md) · Übersetzungen: [docs/i18n.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/i18n.md).

---

## 🤝 Mitmachen

Fehlerberichte, Übersetzungen, Doku und Code sind willkommen. Fang mit [CONTRIBUTING.md](https://github.com/researchbook-team/ResearchBook/blob/main/CONTRIBUTING.md) und den [good first issues](https://github.com/researchbook-team/ResearchBook/labels/good%20first%20issue) an; Fragen stellst du in den [Discussions](https://github.com/researchbook-team/ResearchBook/discussions). Sicherheitsprobleme meldest du bitte vertraulich, wie in [SECURITY.md](https://github.com/researchbook-team/ResearchBook/blob/main/SECURITY.md) beschrieben.

---

## 📬 Kontakt

- Offizielle Website: [huyrsbook.dev](https://huyrsbook.dev/)
- E-Mail: [khongcobiet1049@gmail.com](mailto:khongcobiet1049@gmail.com)
- Discord: [discord.com/invite/8KA7KvGEp](https://discord.com/invite/8KA7KvGEp)
- GitHub: [researchbook-team/ResearchBook](https://github.com/researchbook-team/ResearchBook)
- npm: [researchbook](https://www.npmjs.com/package/researchbook)

---

## 📄 Lizenz

[MIT](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE) - frei nutzbar, kopierbar, veränderbar und weitergebbar, auch kommerziell, solange der Copyright-Hinweis und die Lizenz erhalten bleiben.
