<div align="center">
  <img src="../docs/huong-dan-cai-dat/img/notebook.jpg" alt="ResearchBook : réponses avec citations cliquables, sources et Studio côte à côte" width="820"/>

  # ResearchBook - Alternative locale à NotebookLM

  **Discutez avec vos PDF, fichiers Word, présentations et pages web. Chaque réponse cite le passage exact, que vous vérifiez en un clic.**

  **Fonctionne sur votre ordinateur (Windows, macOS, Linux), avec votre propre clé Gemini, OpenAI, Claude ou DeepSeek, et se connecte à Claude Code, Codex et Antigravity via MCP.**

  [![npm](https://img.shields.io/npm/v/researchbook?color=CA7A5E&label=npm)](https://www.npmjs.com/package/researchbook)
  [![Downloads](https://img.shields.io/npm/dm/researchbook?color=CA7A5E&label=downloads)](https://www.npmjs.com/package/researchbook)
  [![GHCR](https://img.shields.io/badge/GHCR-researchbook-blue?logo=github)](https://github.com/researchbook-team/ResearchBook/pkgs/container/researchbook)
  [![MCP](https://img.shields.io/badge/MCP-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity-8A2BE2)](#-utilisation-avec-les-assistants-ia-mcp)
  [![ResearchBook MCP server](https://glama.ai/mcp/servers/researchbook-team/ResearchBook/badges/score.svg)](https://glama.ai/mcp/servers/researchbook-team/ResearchBook)
  [![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE)

  [🚀 Démarrage rapide](#-démarrage-rapide) • [💡 Fonctionnalités](#-fonctionnalités-clés) • [🤖 MCP](#-utilisation-avec-les-assistants-ia-mcp) • [🐳 Docker](#-docker) • [❓ FAQ](#-faq)

  [🇬🇧 English](../README.md) • [🇻🇳 Tiếng Việt](./README.vi.md) • [🇨🇳 简体中文](./README.zh-CN.md) • [🇪🇸 Español](./README.es.md) • [🇩🇪 Deutsch](./README.de.md)
</div>

---

## 🤔 Pourquoi ResearchBook ?

**Lire avec l'IA oblige souvent à renoncer au contrôle :**

- ❌ Vos documents sont stockés dans le cloud de quelqu'un d'autre
- ❌ Les réponses semblent sûres d'elles, mais vous ne voyez pas d'où elles viennent
- ❌ Un seul fournisseur d'IA, un seul abonnement, un seul prix
- ❌ Les PDF numérisés, présentations et tableurs sont difficiles à interroger
- ❌ Votre assistant de code ne peut pas lire les articles rangés dans vos notes

**ResearchBook règle tout cela :**

- ✅ **Local d'abord** - notebooks, notes et clés restent dans un seul dossier sur votre ordinateur. Aucun compte.
- ✅ **Citations cliquables** - chaque point reçoit un `[1]` ; cliquez dessus pour ouvrir le passage et la page exacts.
- ✅ **Votre propre IA** - Gemini (offre gratuite), OpenAI, Claude, DeepSeek, Grok, Mistral, Qwen et plus de 10 autres, ainsi que toute passerelle compatible OpenAI / Anthropic. Limites de dépenses quotidiennes et mensuelles incluses.
- ✅ **Vrais documents** - PDF (numérisés aussi, via OCR), Word, PowerPoint, Excel, EPUB, OpenDocument (ODT/ODS/ODP), HTML, images, Markdown, texte collé, pages web, vidéos YouTube, fichiers audio et vidéo.
- ✅ **Studio** - résumés, FAQ, guides de révision, rapports détaillés, présentations PowerPoint, quiz, cartes mentales, fiches de révision, résumés audio et vos propres modèles de prompt.
- ✅ **Serveur MCP** - Claude Code, Codex, Antigravity, Cursor et VS Code peuvent chercher dans vos notebooks et les citer.

---

## 🔄 Fonctionnement

```
┌──────────────────────────┐        ┌──────────────────────────────────────┐
│  Vos sources             │        │  ResearchBook (sur votre ordinateur) │
│  PDF · Office · EPUB     │ ─────► │  • extrait le texte (+ OCR des scans)│
│  images · web · YouTube  │        │  • découpe en passages (avec pages)  │
└──────────────────────────┘        │  • recherche par mots-clés (BM25)    │
                                    │  • recherche sémantique (modèle      │
┌──────────────────────────┐        │    local ou API d'embedding)         │
│  Claude Code · Codex     │ ◄────► │  • serveur MCP (rsbook mcp)          │
│  Antigravity · Cursor    │  MCP   └───────────────┬──────────────────────┘
└──────────────────────────┘                        │ question + passages pertinents
                                                    ▼
                                    ┌──────────────────────────────────────┐
                                    │  Fournisseur d'IA choisi (votre clé) │
                                    │  Gemini · OpenAI · Claude · DeepSeek │
                                    └───────────────┬──────────────────────┘
                                                    ▼
                                    Réponse avec citations [1] [2] → cliquez pour vérifier
```

---

## ⚡ Démarrage rapide

**1. Installer** - nécessite [Node.js](https://nodejs.org) 18+ (LTS). Python est téléchargé automatiquement.

```bash
npm i -g researchbook
rsbook
```

Sous Windows, lancez ces commandes dans l'**Invite de commandes** (`cmd`). Le premier lancement prend de quelques secondes à quelques minutes, puis un menu s'affiche : appuyez sur **Entrée** sur *Ouvrir ResearchBook dans le navigateur* (`http://127.0.0.1:8000`). Vous préférez les conteneurs ? Voir [Docker](#-docker).

**2. Connecter un fournisseur d'IA** - **Paramètres** (icône d'engrenage) → **IA et clés API** → choisissez un fournisseur → **Obtenir une clé** → collez-la → **Enregistrer la clé**. Google Gemini propose une offre gratuite et c'est le plus simple pour commencer.

**3. Créer un notebook, ajouter des sources, poser une question** - appuyez sur `N` pour un nouveau notebook, sur `A` pour ajouter des sources (ou glissez-déposez des fichiers), puis demandez :

> *« Comment chaque étude a-t-elle sélectionné ses participants ? Cite la section méthodes de chaque article. »*

Cliquez sur `[1]`, `[2]` dans la réponse pour lire les passages d'origine. L'interface est disponible en English, Tiếng Việt, Français, 简体中文, Español et Deutsch (bouton drapeau dans la barre du haut).

---

## 💡 Fonctionnalités clés

### 💬 Des réponses vérifiables

- Citations numérotées `[n]` pour chaque point ; survolez pour un aperçu, cliquez pour ouvrir le passage dans sa source.
- Interrogez par chapitre, section ou article (*« que dit le chapitre 3 ? »*, *« Article 5 »*) et l'IA lit toute la partie concernée.
- Style de réponse (par défaut, coach d'études ou vos propres instructions) et longueur (courte / moyenne / longue / adaptative).
- Langue des réponses par notebook : celle de la question, ou toujours anglais / vietnamien / français / chinois / espagnol / allemand. Posez une question dans une langue sur des documents dans une autre ; la question est traduite pour trouver les bons passages.
- Plusieurs discussions par notebook, suggestions de relance, enregistrement de n'importe quelle réponse en note, nouvel essai avec un autre modèle en un clic.
- Les diagrammes (Mermaid) s'affichent directement dans les réponses et les notes.

### 🔎 Recherche par mots-clés + sémantique (RAG)

- Les passages sont trouvés avant tout envoi à l'IA : la recherche par mots-clés (BM25) gère les accents, les fautes de frappe, les pluriels et les abréviations en anglais, en français, en espagnol, en allemand, en chinois et en vietnamien.
- La recherche sémantique trouve le bon passage même quand les mots diffèrent. Utilisez-la gratuitement et hors ligne avec le lecteur local : [Basic](https://www.npmjs.com/package/researchbook-e5-vien) (anglais, vietnamien, français) ou [Avancé](https://www.npmjs.com/package/researchbook-e5-multi) (ajoute le chinois, l'espagnol, l'allemand, le japonais, le coréen, le russe… ; conseillé pour des documents en chinois, en espagnol ou en allemand), ou bien les embeddings de Gemini, OpenAI, Voyage AI, Cohere ou Jina AI.
- D'autres modèles locaux : BGE-M3 (la meilleure qualité, plus de 100 langues) et Granite 97M (léger), ainsi qu'un modèle de reclassement local facultatif (BGE Reranker v2 M3). Chacun est un module distinct dans **Paramètres → Modules** : rien n'est téléchargé tant que vous ne l'installez pas, et chacun peut être supprimé pour libérer de l'espace disque.
- Les petits notebooks sont envoyés en entier ; les plus volumineux passent automatiquement à la recherche.
- **Rechercher dans tous les notebooks** à la fois, ou **Demander à l'IA sur tous les notebooks** : elle planifie quelques recherches et rédige une seule réponse citée à partir de l'ensemble (les notebooks protégés par mot de passe sont ignorés).

### 🎓 Studio

Transformez vos sources en résumés, FAQ, guides de révision, quiz, cartes mentales, fiches de révision et résumés audio (style podcast, à deux voix ou avec un seul narrateur), et aussi :

- **Rapport** - un rapport détaillé avec un vrai titre, des sections et des citations, rédigé selon vos consignes.
- **Présentation** - des diapositives créées selon vos consignes, prévisualisées dans l'application et téléchargées en fichier PowerPoint `.pptx` (notes de l'orateur et diapositive des sources incluses).
- **Modèles de prompt** - choisissez-en un prêt à l'emploi (analyse d'article scientifique, critique de l'argumentation, termes et concepts…) ou écrivez le vôtre, lancez-le sur une seule source, ou laissez-le s'exécuter automatiquement sur chaque nouvelle source.

Chaque tâche vous demande d'abord vos consignes et vous permet de décocher des sources pour cette génération uniquement, afin que l'IA ne lise que ce dont vous avez besoin (et consomme moins de tokens). Les résultats sont enregistrés comme notes et se téléchargent en `.md`, `.txt` ou `.docx`.

### 🎬 YouTube, audio et vidéo

Collez un lien YouTube pour importer ses sous-titres avec horodatage (aucune clé API nécessaire). Les fichiers audio (MP3, M4A, WAV…) et vidéo (MP4, MOV, WebM) sont transcrits avec horodatage par Google Gemini (clé Gemini requise). Ajouter un fichier ou un lien déjà présent dans le notebook demande d'abord confirmation.

### 💰 Maîtrise des coûts

Payez directement les fournisseurs pour ce que vous consommez. Limites quotidiennes et mensuelles (en USD, ou en tokens pour les passerelles personnalisées), tableau de bord des coûts, comptage précis des tokens et mise en cache des prompts gardent la facture prévisible.

### 🗂️ Organiser et protéger

Épinglez vos notebooks, ajoutez icônes et descriptions, classez les sources en dossiers, activez / désactivez des sources, protégez des notebooks par mot de passe, exportez / importez des notebooks en `.zip`, sauvegardez en un clic (automatiquement avant chaque mise à jour), thème clair / sombre, six polices (dont Times New Roman et Arial), raccourcis clavier (`?`). Ouvrez vos notebooks depuis votre téléphone sur le même Wi-Fi (chiffré, protégé par mot de passe).

---

## 🌐 Fournisseurs d'IA pris en charge

Google Gemini · OpenAI · Anthropic (Claude) · DeepSeek · xAI (Grok) · Mistral · Qwen · Z.ai (GLM) · Kimi · MiniMax · Meta · Microsoft AI · Cohere · Groq · OpenRouter · Perplexity · Command Code · Cerebras · NVIDIA · Together AI, ainsi que toute passerelle **compatible OpenAI** ou **compatible Anthropic** (modèles locaux compris). Un seul fournisseur suffit ; chaque notebook choisit son propre modèle.

---

## 🤖 Utilisation avec les assistants IA (MCP)

ResearchBook inclut un serveur **MCP** (Model Context Protocol) local. Claude Code, Claude Desktop, OpenAI Codex, Google Antigravity, Cursor, VS Code et Gemini CLI peuvent lister vos notebooks, chercher des passages avec numéros de page, lire les sources, ajouter des fichiers, enregistrer des notes et lancer le Studio. Si ResearchBook n'est pas ouvert, il démarre en arrière-plan.

**Pas à pas, en images** - **Paramètres → MCP** dans l'application : choisissez votre application d'IA, puis copiez chaque commande d'un clic.

**Configuration la plus rapide** - laissez `rsbook` s'ajouter à la configuration MCP de votre app (les autres serveurs sont conservés, une sauvegarde `.researchbook.bak` est créée), ou affichez une configuration prête à coller :

```bash
rsbook mcp install claude-desktop   # ou: claude-code, codex, antigravity, cursor, vscode, gemini
rsbook mcp config                   # afficher la configuration pour toutes les apps
rsbook mcp config codex             # une seule app
```

Configuration manuelle (`mcpServers`) :

```json
{
  "mcpServers": {
    "researchbook": { "command": "rsbook", "args": ["mcp"] }
  }
}
```

Sous Windows, utilisez `"command": "cmd", "args": ["/c", "rsbook", "mcp"]`. Pour Codex (`~/.codex/config.toml`), ajoutez une table `[mcp_servers.researchbook]` avec les mêmes `command` / `args` et `tool_timeout_sec = 300`.

| Outil | Rôle | Coût |
|---|---|---|
| `search_notebook` | Trouve des passages dans un notebook ou dans **tous les notebooks**, entièrement sur votre ordinateur | Gratuit |
| `list_notebooks`, `list_sources`, `read_source`, `get_chunk`, `list_notes`, `read_note`, `list_models`, `list_templates`, `list_chat_sessions`, `read_chat`, `server_info` | Parcourt les notebooks, lit les sources page par page, lit les notes et les conversations passées | Gratuit |
| `add_file_source`, `add_url_source`, `add_text_source`, `wait_sources` | Ajoute des fichiers locaux, des pages web ou du texte et attend la fin de l'indexation (signale les scans sans texte lisible) | Gratuit* |
| `create_notebook`, `create_note`, `update_notebook`, `update_source`, `update_note` | Crée et renomme des notebooks, active ou désactive des sources, écrit et modifie des notes Markdown | Gratuit |
| `delete_notebook`, `delete_source`, `delete_note` | Supprime, seulement après un aperçu et un second appel avec l'id et `confirm=true` | Gratuit |
| `ask_notebook` | L'IA de ResearchBook répond avec des citations ; poursuit une conversation ou en commence une nouvelle | **Payant** |
| `ask_all_notebooks` | Une seule réponse citée, tirée de tous les notebooks à la fois | **Payant** |
| `create_studio_note` | Résumés, FAQ, quiz, cartes mentales, fiches de révision, rapports, présentations du Studio ou vos propres modèles de prompt, sur toutes les sources ou une sélection | **Payant** |
| `task_status`, `cancel_task` | Suit ou arrête un travail lancé avec `background=true` | Gratuit |

\* Les PDF numérisés et les images utilisent votre clé d'IA pour l'OCR. Les outils payants respectent vos limites de dépenses et s'arrêtent quand l'assistant annule. Les longues réponses et le Studio peuvent utiliser `background=true` pour que l'assistant n'expire pas.

Les notebooks se désignent par id ou par titre, avec ou sans accents (`lich su` trouve `Lịch sử`). Les erreurs portent un code comme `NOT_FOUND`, `LOCKED` ou `BUDGET` et indiquent si réessayer peut aider.

**Prompts** : `research_question`, `summarize_notebook`, `literature_review` (dans Claude Code : `/mcp__researchbook__research_question`).

- Les notebooks protégés par mot de passe ne sont jamais accessibles via MCP.
- Mode lecture seule (masque les outils qui ajoutent, modifient, suppriment ou coûtent de l'argent) : définissez `RESEARCHBOOK_MCP_READONLY=1` dans l'`env` du serveur.
- `add_file_source` lit uniquement dans Documents, Téléchargements, Bureau et OneDrive (jamais dans les dossiers cachés comme `.ssh`), jusqu'à 10 fichiers de 50 Mo. Autorisez d'autres dossiers avec `RESEARCHBOOK_MCP_FILE_DIRS` (séparés par `;` sous Windows, `:` ailleurs).

---

## 🐳 Docker

Des images pour `linux/amd64` et `linux/arm64` sont publiées sur GitHub Container Registry :

```bash
docker run -d --name researchbook --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v researchbook-data:/data \
  ghcr.io/researchbook-team/researchbook:latest
```

Ouvrez `http://127.0.0.1:8000`. Tout (notebooks, notes, clés API, sauvegardes, modèles locaux) se trouve dans le volume `/data`. Vous pouvez aussi utiliser le [`docker-compose.yml`](../docker-compose.yml) de ce dépôt : `docker compose up -d`.

- **Mise à jour** : `docker pull ghcr.io/researchbook-team/researchbook:latest`, puis recréez le conteneur (les données restent dans le volume). Fixez une version avec un tag comme `:1.9.7`.
- **Sécurité** : le port principal n'a pas d'écran de connexion. Gardez le préfixe `127.0.0.1:` pour que seul cet ordinateur puisse y accéder. Les requêtes dont le `Host` n'est pas `localhost` / `127.0.0.1` sont refusées, sauf s'il figure dans `ALLOWED_HOSTS`.
- Le conteneur s'exécute avec un utilisateur non root. L'accès depuis le téléphone et la commande `rsbook` sont des fonctions de l'installation sur ordinateur.

---

## ⌨️ La commande `rsbook`

| Commande | Rôle |
|---|---|
| `rsbook` | Démarre ResearchBook (menu : ouvrir dans le navigateur, journaux, rapport de bug, mise à jour, langue, quitter) |
| `rsbook stop` | Arrête ResearchBook |
| `rsbook status` | En cours d'exécution ou non, version, espace disque, mise à jour disponible |
| `rsbook update` | Met à jour vers la dernière version (ou cliquez sur **Installer la mise à jour** dans l'application) |
| `rsbook lang en` | Langue du terminal : `en`, `vi`, `fr`, `zh`, `es`, `de` |
| `rsbook mcp config` | Configuration MCP prête à coller pour les assistants IA |
| `rsbook mcp install cursor` | Ajoute ResearchBook à la configuration MCP d'une app d'IA |
| `rsbook report` | Crée un fichier de rapport de bug (sans documents ni clés API) |
| `rsbook uninstall` | Supprime les données de ResearchBook et le désinstalle (demande confirmation) |
| `rsbook --port 8080` | Utilise un autre port |

---

## 🔒 Données et confidentialité

- Tout se trouve dans `~/.researchbook` (`%USERPROFILE%\.researchbook` sous Windows). Les mises à jour conservent vos données ; `rsbook uninstall` ne supprime que ce que ResearchBook a créé.
- **Stocké en local, traité là où vous le choisissez.** Lorsque vous utilisez un fournisseur d'IA dans le cloud, ResearchBook envoie votre clé et seulement ce dont la tâche a besoin : la question et les passages pertinents pour la discussion et le Studio, les pages numérisées pour l'OCR, le texte des passages pour les API d'embedding. Le lecteur local garde la recherche entièrement locale.
- Les clés API ne sont jamais réaffichées en entier ; une clé enregistrée pour une passerelle personnalisée n'est envoyée qu'à l'adresse pour laquelle elle a été enregistrée.
- Les mots de passe des notebooks protègent l'accès dans l'application ; ils ne chiffrent pas les fichiers. Les sauvegardes contiennent aussi les notebooks protégés : conservez-les avec soin.
- L'application écoute uniquement sur `127.0.0.1`. Les pages web ajoutées comme sources doivent être des adresses Internet publiques, sauf si elles sont autorisées dans `URL_ALLOW_HOSTS`.
- Aucun compte, aucune publicité, aucune télémétrie. En dehors de votre fournisseur d'IA, ResearchBook ne se connecte à Internet que pour télécharger Python au premier lancement, vérifier les mises à jour, télécharger les modules et les modèles locaux que vous installez, et récupérer les pages web et les sous-titres YouTube que vous ajoutez. Les fichiers audio et vidéo que vous ajoutez sont envoyés à Gemini pour être transcrits.

---

## ❓ FAQ

**Est-ce gratuit ?** ResearchBook est gratuit et open source (MIT). Vous payez votre fournisseur d'IA selon votre usage, ou utilisez l'offre gratuite de Gemini ; la recherche locale est gratuite.

**Quelle différence avec NotebookLM ?** Vos notebooks restent sur votre ordinateur, vous choisissez le fournisseur d'IA et le modèle, les citations ouvrent le passage exact, et les assistants de code peuvent utiliser vos notebooks via MCP.

**Est-ce que ça marche hors ligne ?** La lecture, l'organisation et la recherche locale fonctionnent hors ligne. Les réponses et le Studio nécessitent le fournisseur d'IA que vous avez configuré (ou un modèle local derrière une passerelle compatible OpenAI).

**Quelles langues ?** L'interface est disponible en anglais, vietnamien, français, chinois, espagnol et allemand. L'IA répond dans ces six langues (ou dans celle de votre question) ; le lecteur Avancé cherche dans des documents en bien d'autres langues.

**Mon assistant peut-il lire les notebooks protégés par mot de passe ?** Non. Ces notebooks ne sont accessibles que dans l'application web.

---

## 🐛 Dépannage

| Problème | Solution |
|---|---|
| PowerShell affiche `running scripts is disabled` | Utilisez plutôt l'**Invite de commandes** (`cmd`) |
| `'npm'` ou `'rsbook' is not recognized` | Fermez le terminal et ouvrez-en un nouveau |
| Aucun modèle à choisir | **Paramètres → IA et clés API**, collez une clé |
| « Invalid API key » / « Quota exceeded » | Saisissez à nouveau la clé, vérifiez votre solde ou **Réessayer avec un autre modèle** |
| Un PDF numérisé / une image n'a pas de texte | Il faut une clé Gemini, Claude ou OpenAI ; puis **Retraiter** depuis le menu ⋮ de la source |
| Impossible de récupérer une page web | Le site bloque les outils automatisés ou exige une connexion : copiez le texte et utilisez **Coller du texte** |
| Autre chose | **Paramètres → À propos → Créer un rapport de bug** (ou `rsbook report`) et joignez-le à une [issue](https://github.com/researchbook-team/ResearchBook/issues) |

---

## 🛠️ Technologies

FastAPI + Uvicorn · SQLite (WAL, FTS5) · React 19 + Vite + TypeScript + Tailwind · ONNX Runtime (multilingual-e5-small, BGE-M3, Granite 97M, BGE Reranker v2 M3) · httpx (sans SDK propriétaires) · CLI Node.js et serveur MCP (sans dépendances).

Documentation développeur (lancer depuis les sources, configuration, sécurité, tests, versions) : [docs/development.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/development.md) · traductions : [docs/i18n.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/i18n.md).

---

## 🤝 Contribuer

Rapports de bugs, traductions, documentation et code sont les bienvenus. Commencez par [CONTRIBUTING.md](https://github.com/researchbook-team/ResearchBook/blob/main/CONTRIBUTING.md) et les [good first issues](https://github.com/researchbook-team/ResearchBook/labels/good%20first%20issue) ; posez vos questions dans [Discussions](https://github.com/researchbook-team/ResearchBook/discussions). Signalez les problèmes de sécurité en privé comme indiqué dans [SECURITY.md](https://github.com/researchbook-team/ResearchBook/blob/main/SECURITY.md).

---

## 📬 Contact

- Site officiel : [huyrsbook.dev](https://huyrsbook.dev/)
- E-mail : [khongcobiet1049@gmail.com](mailto:khongcobiet1049@gmail.com)
- Discord : [discord.com/invite/8KA7KvGEp](https://discord.com/invite/8KA7KvGEp)
- GitHub : [researchbook-team/ResearchBook](https://github.com/researchbook-team/ResearchBook)
- npm : [researchbook](https://www.npmjs.com/package/researchbook)

---

## 📄 Licence

[MIT](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE) - libre d'utilisation, de copie, de modification et de distribution, y compris à des fins commerciales, à condition de conserver la mention de copyright et la licence.
