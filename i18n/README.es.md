<div align="center">
  <img src="../docs/huong-dan-cai-dat/img/notebook.jpg" alt="ResearchBook: respuestas con citas en las que se puede hacer clic, con las fuentes y Studio al lado" width="820"/>

  # ResearchBook - Alternativa local a NotebookLM

  **Chatea con tus PDF, archivos de Word, presentaciones y páginas web. Cada respuesta cita el pasaje exacto, para que lo compruebes con un clic.**

  **Funciona en tu ordenador (Windows, macOS, Linux), usa tu propia clave de Gemini, OpenAI, Claude o DeepSeek y se conecta a Claude Code, Codex y Antigravity mediante MCP.**

  [![npm](https://img.shields.io/npm/v/researchbook?color=CA7A5E&label=npm)](https://www.npmjs.com/package/researchbook)
  [![Downloads](https://img.shields.io/npm/dm/researchbook?color=CA7A5E&label=downloads)](https://www.npmjs.com/package/researchbook)
  [![GHCR](https://img.shields.io/badge/GHCR-researchbook-blue?logo=github)](https://github.com/researchbook-team/ResearchBook/pkgs/container/researchbook)
  [![MCP](https://img.shields.io/badge/MCP-Claude%20%C2%B7%20Codex%20%C2%B7%20Antigravity-8A2BE2)](#-uso-con-asistentes-de-ia-mcp)
  [![ResearchBook MCP server](https://glama.ai/mcp/servers/researchbook-team/ResearchBook/badges/score.svg)](https://glama.ai/mcp/servers/researchbook-team/ResearchBook)
  [![License: MIT](https://img.shields.io/badge/license-MIT-green)](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE)

  [🚀 Inicio rápido](#-inicio-rápido) • [💡 Funciones](#-funciones-principales) • [🤖 MCP](#-uso-con-asistentes-de-ia-mcp) • [🐳 Docker](#-docker) • [❓ Preguntas frecuentes](#-preguntas-frecuentes)

  [🇬🇧 English](../README.md) • [🇻🇳 Tiếng Việt](./README.vi.md) • [🇫🇷 Français](./README.fr.md) • [🇨🇳 简体中文](./README.zh-CN.md) • [🇩🇪 Deutsch](./README.de.md)
</div>

---

## 🤔 ¿Por qué ResearchBook?

**Leer con IA suele significar renunciar al control:**

- ❌ Tus documentos viven en la nube de otro
- ❌ Las respuestas suenan seguras, pero no ves de dónde salen
- ❌ Un solo proveedor de IA, una suscripción, un precio
- ❌ Los PDF escaneados, las presentaciones y las hojas de cálculo son difíciles de buscar
- ❌ Tu asistente de programación no puede leer los artículos que tienes en tus notas

**ResearchBook lo soluciona:**

- ✅ **Local primero** - cuadernos, notas y claves se quedan en una carpeta de tu ordenador. Sin cuenta.
- ✅ **Citas en las que puedes hacer clic** - cada idea lleva un `[1]`; haz clic para abrir el pasaje y la página exactos.
- ✅ **Usa tu propia IA** - Gemini (nivel gratuito), OpenAI, Claude, DeepSeek, Grok, Mistral, Qwen y más de 10 otros, además de cualquier pasarela compatible con OpenAI / Anthropic. Incluye límites de gasto diarios y mensuales.
- ✅ **Documentos reales** - PDF (también escaneados, con OCR), Word, PowerPoint, Excel, EPUB, OpenDocument (ODT/ODS/ODP), HTML, imágenes, Markdown, texto pegado, páginas web, vídeos de YouTube y archivos de audio y vídeo.
- ✅ **Studio** - resúmenes, preguntas frecuentes, guías de repaso, informes detallados, presentaciones de PowerPoint, cuestionarios, mapas mentales, tarjetas de estudio, resúmenes en audio y tus propias plantillas de prompt.
- ✅ **Servidor MCP** - Claude Code, Codex, Antigravity, Cursor y VS Code pueden buscar en tus cuadernos y citarlos.

---

## 🔄 Cómo funciona

```
┌──────────────────────────┐        ┌──────────────────────────────────────┐
│  Tus fuentes             │        │  ResearchBook (en tu ordenador)      │
│  PDF · Office · EPUB     │ ─────► │  • extrae texto (+ OCR si escaneado) │
│  imágenes · web · YouTube│        │  • divide en pasajes, guarda páginas │
└──────────────────────────┘        │  • búsqueda por palabras (BM25)      │
                                    │  • búsqueda semántica (modelo        │
┌──────────────────────────┐        │    local o una API de embeddings)    │
│  Claude Code · Codex     │ ◄────► │  • servidor MCP (rsbook mcp)         │
│  Antigravity · Cursor    │  MCP   └───────────────┬──────────────────────┘
└──────────────────────────┘                        │ pregunta + pasajes relevantes
                                                    ▼
                                    ┌──────────────────────────────────────┐
                                    │  Proveedor de IA elegido (tu clave)  │
                                    │  Gemini · OpenAI · Claude · DeepSeek │
                                    └───────────────┬──────────────────────┘
                                                    ▼
                                    Respuesta con citas [1] [2] → clic para verificar
```

---

## ⚡ Inicio rápido

**1. Instala** - necesitas [Node.js](https://nodejs.org) 18+ (LTS). Python se descarga automáticamente.

```bash
npm i -g researchbook
rsbook
```

En Windows, ejecuta estos comandos en el **Símbolo del sistema** (`cmd`). El primer arranque tarda entre unos segundos y unos minutos; después aparece un menú: pulsa **Intro** en *Abrir ResearchBook en el navegador* (`http://127.0.0.1:8000`). ¿Prefieres contenedores? Consulta [Docker](#-docker).

**2. Conecta un proveedor de IA** - **Ajustes** (icono del engranaje) → **IA y claves API** → elige un proveedor → **Obtener clave** → pégala → **Guardar clave**. Google Gemini tiene un nivel gratuito y es la forma más fácil de empezar.

**3. Crea un cuaderno, añade fuentes y pregunta** - pulsa `N` para un cuaderno nuevo y `A` para añadir fuentes (o arrastra y suelta archivos); luego pregunta:

> *"¿Cómo seleccionó cada estudio a los participantes? Cita la sección de métodos de cada artículo."*

Haz clic en `[1]`, `[2]` en la respuesta para leer los pasajes originales. La interfaz está en English, Tiếng Việt, Français, 简体中文, Español y Deutsch (botón de la bandera en la barra superior).

---

## 💡 Funciones principales

### 💬 Respuestas que puedes verificar

- Citas numeradas `[n]` en cada idea; pasa el ratón para ver una vista previa y haz clic para abrir el pasaje en su fuente.
- Pregunta por capítulo, sección o artículo (*"¿qué dice el capítulo 3?"*, *"Artículo 5"*) y la IA lee esa parte completa.
- Estilo de respuesta (predeterminado, tutor de estudio o tus propias instrucciones) y longitud (corta / media / larga / adaptable).
- Idioma de respuesta por cuaderno: el de la pregunta, o siempre inglés / vietnamita / francés / chino / español / alemán. Pregunta en un idioma sobre documentos en otro; la pregunta se traduce para encontrar los pasajes correctos.
- Varios chats por cuaderno, sugerencias de seguimiento, guarda cualquier respuesta como nota y vuelve a intentarlo con otro modelo con un clic.
- Los diagramas (Mermaid) se dibujan directamente en las respuestas y las notas.

### 🔎 Búsqueda por palabras clave + semántica (RAG)

- Los pasajes se localizan antes de enviar nada a la IA: la búsqueda por palabras clave (BM25) gestiona tildes, erratas, plurales y abreviaturas en inglés, francés, español, alemán, chino y vietnamita.
- La búsqueda semántica encuentra el pasaje correcto aunque las palabras no coincidan. Úsala gratis y sin conexión con el lector local: [Básico](https://www.npmjs.com/package/researchbook-e5-vien) (inglés, vietnamita, francés) o [Avanzado](https://www.npmjs.com/package/researchbook-e5-multi) (añade chino, español, alemán, japonés, coreano, ruso…; recomendado para documentos en chino, español o alemán), o usa embeddings de Gemini, OpenAI, Voyage AI, Cohere o Jina AI.
- Más modelos locales: BGE-M3 (la mejor calidad, más de 100 idiomas) y Granite 97M (ligero), además de un reordenador local opcional (BGE Reranker v2 M3). Cada uno es un complemento independiente en **Ajustes → Complementos**: no se descarga nada hasta que lo instalas, y puedes quitar cualquiera para liberar espacio en disco.
- Los cuadernos pequeños se envían completos; los grandes pasan automáticamente a la búsqueda.
- **Buscar en todos los cuadernos** a la vez, o **Preguntar a la IA en todos los cuadernos**: planifica varias búsquedas y redacta una única respuesta con citas a partir de todos ellos (los cuadernos protegidos con contraseña se omiten).

### 🎓 Studio

Convierte tus fuentes en resúmenes, preguntas frecuentes, guías de repaso, cuestionarios, mapas mentales, tarjetas de estudio y resúmenes en audio (estilo pódcast, con dos presentadores o un narrador), y además:

- **Informe** - un informe detallado con un título como es debido, secciones y citas, redactado según tus indicaciones.
- **Presentación** - diapositivas hechas según tus indicaciones, con vista previa en la aplicación y descarga como archivo de PowerPoint `.pptx` (incluye notas del orador y una diapositiva de fuentes).
- **Plantillas de prompt** - elige una predefinida (análisis de artículo científico, crítica de la argumentación, términos y conceptos…) o escribe la tuya, ejecútala sobre una sola fuente o deja que se ejecute automáticamente con cada fuente nueva.

Cada tarea te pide primero tus indicaciones y te deja desmarcar fuentes solo para esa generación, para que la IA lea únicamente lo que necesitas (y gaste menos tokens). Los resultados se guardan como notas y se descargan en `.md`, `.txt` o `.docx`.

### 🎬 YouTube, audio y vídeo

Pega un enlace de YouTube para importar sus subtítulos con marcas de tiempo (no hace falta clave API). Los archivos de audio (MP3, M4A, WAV…) y de vídeo (MP4, MOV, WebM) los transcribe Google Gemini con marcas de tiempo (necesitas una clave de Gemini). Si añades un archivo o enlace que ya está en el cuaderno, se te pregunta antes.

### 💰 Control de costes

Pagas directamente a los proveedores por lo que usas. Límites diarios y mensuales (en USD, o en tokens para pasarelas personalizadas), un panel de costes, un recuento preciso de tokens y el almacenamiento en caché de prompts mantienen la factura bajo control.

### 🗂️ Organiza y protege

Fija cuadernos, iconos y descripciones, carpetas de fuentes, activa / desactiva fuentes, cuadernos protegidos con contraseña, exporta / importa cuadernos como `.zip`, copias de seguridad con un clic (automáticas antes de cada actualización), tema claro / oscuro, seis tipos de letra (entre ellos Times New Roman y Arial) y atajos de teclado (`?`). Abre tus cuadernos desde el móvil en la misma red Wi-Fi (cifrado y protegido con contraseña).

---

## 🌐 Proveedores de IA compatibles

Google Gemini · OpenAI · Anthropic (Claude) · DeepSeek · xAI (Grok) · Mistral · Qwen · Z.ai (GLM) · Kimi · MiniMax · Meta · Microsoft AI · Cohere · Groq · OpenRouter · Perplexity · Command Code · Cerebras · NVIDIA · Together AI, y cualquier pasarela **compatible con OpenAI** o **compatible con Anthropic** (incluidos los modelos locales). Basta con un proveedor; cada cuaderno elige su propio modelo.

---

## 🤖 Uso con asistentes de IA (MCP)

ResearchBook incluye un servidor **MCP** (Model Context Protocol) local. Claude Code, Claude Desktop, OpenAI Codex, Google Antigravity, Cursor, VS Code y Gemini CLI pueden listar tus cuadernos, buscar pasajes con número de página, leer fuentes, añadir archivos, guardar notas y usar Studio. Si ResearchBook no está abierto, se inicia en segundo plano.

**Paso a paso, con imágenes** - **Ajustes → MCP** en la aplicación: elige tu aplicación de IA y copia cada comando con un clic.

**Configuración más rápida** - deja que `rsbook` se añada a la configuración MCP de tu app (se conservan los demás servidores y se crea una copia `.researchbook.bak`), o muestra una configuración lista para pegar:

```bash
rsbook mcp install claude-desktop   # o: claude-code, codex, antigravity, cursor, vscode, gemini
rsbook mcp config                   # mostrar la configuración para todas las apps
rsbook mcp config codex             # solo una app
```

Configuración manual (`mcpServers`):

```json
{
  "mcpServers": {
    "researchbook": { "command": "rsbook", "args": ["mcp"] }
  }
}
```

En Windows usa `"command": "cmd", "args": ["/c", "rsbook", "mcp"]`. Para Codex (`~/.codex/config.toml`), añade una tabla `[mcp_servers.researchbook]` con los mismos `command` / `args` y `tool_timeout_sec = 300`.

| Herramienta | Qué hace | Coste |
|---|---|---|
| `search_notebook` | Busca pasajes en un cuaderno o en **todos los cuadernos**, íntegramente en tu ordenador | Gratis |
| `list_notebooks`, `list_sources`, `read_source`, `get_chunk`, `list_notes`, `read_note`, `list_models`, `list_templates`, `list_chat_sessions`, `read_chat`, `server_info` | Explora cuadernos, lee las fuentes página a página, lee notas y conversaciones anteriores | Gratis |
| `add_file_source`, `add_url_source`, `add_text_source`, `wait_sources` | Añade archivos locales, páginas web o texto y espera a que se indexen (avisa de escaneos sin texto legible) | Gratis* |
| `create_notebook`, `create_note`, `update_notebook`, `update_source`, `update_note` | Crea y renombra cuadernos, activa o desactiva fuentes, escribe y edita notas en Markdown | Gratis |
| `delete_notebook`, `delete_source`, `delete_note` | Borra, solo tras una vista previa y una segunda llamada con el id y `confirm=true` | Gratis |
| `ask_notebook` | La propia IA de ResearchBook responde con citas; continúa una conversación o empieza una nueva | **De pago** |
| `ask_all_notebooks` | Una sola respuesta con citas a partir de todos los cuadernos a la vez | **De pago** |
| `create_studio_note` | Resúmenes, preguntas frecuentes, cuestionarios, mapas mentales, tarjetas de estudio, informes, presentaciones de Studio o tus propias plantillas de prompt, sobre todas las fuentes o algunas elegidas | **De pago** |
| `task_status`, `cancel_task` | Sigue o detiene un trabajo iniciado con `background=true` | Gratis |

\* Los PDF escaneados y las imágenes usan tu clave de IA para el OCR. Las herramientas de pago respetan tus límites de gasto y se detienen cuando el asistente cancela. Las respuestas largas y Studio pueden usar `background=true` para que el asistente no agote el tiempo de espera.

Los cuadernos se indican por id o por título, con o sin tildes (`lich su` encuentra `Lịch sử`). Los errores llevan un código como `NOT_FOUND`, `LOCKED` o `BUDGET` e indican si reintentar puede servir.

**Prompts**: `research_question`, `summarize_notebook`, `literature_review` (en Claude Code: `/mcp__researchbook__research_question`).

- Los cuadernos protegidos con contraseña nunca están disponibles por MCP.
- Modo de solo lectura (oculta las herramientas que añaden, editan, borran o cuestan dinero): define `RESEARCHBOOK_MCP_READONLY=1` en el `env` del servidor.
- `add_file_source` solo lee de Documentos, Descargas, Escritorio y OneDrive (nunca de carpetas ocultas como `.ssh`), hasta 10 archivos de 50 MB. Permite otras carpetas con `RESEARCHBOOK_MCP_FILE_DIRS` (separadas por `;` en Windows y por `:` en el resto).

---

## 🐳 Docker

Hay imágenes para `linux/amd64` y `linux/arm64` publicadas en GitHub Container Registry:

```bash
docker run -d --name researchbook --restart unless-stopped \
  -p 127.0.0.1:8000:8000 -v researchbook-data:/data \
  ghcr.io/researchbook-team/researchbook:latest
```

Abre `http://127.0.0.1:8000`. Todo (cuadernos, notas, claves API, copias de seguridad, modelos locales) se guarda en el volumen `/data`. También puedes usar el [`docker-compose.yml`](../docker-compose.yml) de este repositorio: `docker compose up -d`.

- **Actualizar**: `docker pull ghcr.io/researchbook-team/researchbook:latest` y vuelve a crear el contenedor (los datos se quedan en el volumen). Fija una versión con una etiqueta como `:1.9.7`.
- **Seguridad**: el puerto principal no tiene inicio de sesión. Mantén el prefijo `127.0.0.1:` para que solo este ordenador pueda acceder. Las peticiones cuyo `Host` no sea `localhost` / `127.0.0.1` se rechazan, salvo que figuren en `ALLOWED_HOSTS`.
- El contenedor se ejecuta con un usuario sin privilegios de root. El acceso desde el móvil y el comando `rsbook` son funciones de la instalación de escritorio.

---

## ⌨️ El comando `rsbook`

| Comando | Qué hace |
|---|---|
| `rsbook` | Inicia ResearchBook (menú: abrir en el navegador, registros, informe de errores, actualizar, idioma, salir) |
| `rsbook stop` | Detiene ResearchBook |
| `rsbook status` | Si está en marcha o no, versión, uso de disco, actualización disponible |
| `rsbook update` | Actualiza a la última versión (o pulsa **Instalar actualización** en la aplicación) |
| `rsbook lang en` | Idioma del terminal: `en`, `vi`, `fr`, `zh`, `es`, `de` |
| `rsbook mcp config` | Configuración MCP lista para pegar en asistentes de IA |
| `rsbook mcp install cursor` | Añade ResearchBook a la configuración MCP de una app de IA |
| `rsbook report` | Crea un archivo de informe de errores (sin documentos ni claves API) |
| `rsbook uninstall` | Elimina los datos de ResearchBook y lo desinstala (pide confirmación) |
| `rsbook --port 8080` | Usa otro puerto |

---

## 🔒 Datos y privacidad

- Todo se guarda en `~/.researchbook` (`%USERPROFILE%\.researchbook` en Windows). Las actualizaciones conservan tus datos; `rsbook uninstall` solo elimina lo que ResearchBook ha creado.
- **Se guarda en local y se procesa donde tú elijas.** Cuando usas un proveedor de IA en la nube, ResearchBook envía tu clave y solo lo que la tarea necesita: la pregunta y los pasajes relevantes para el chat y Studio, las páginas escaneadas para el OCR y el texto de los pasajes para las API de embeddings. El lector local mantiene la búsqueda totalmente en tu equipo.
- Las claves API nunca se vuelven a mostrar completas; una clave guardada para una pasarela personalizada solo se envía a la dirección para la que se guardó.
- Las contraseñas de los cuadernos protegen el acceso en la aplicación, pero no cifran los archivos. Las copias de seguridad también contienen los cuadernos protegidos, así que guárdalas con cuidado.
- La aplicación solo escucha en `127.0.0.1`. Las páginas web usadas como fuentes deben ser direcciones públicas de Internet, salvo que estén permitidas en `URL_ALLOW_HOSTS`.
- Sin cuenta, sin anuncios, sin telemetría. Aparte de tu proveedor de IA, ResearchBook solo se conecta a Internet para descargar Python en el primer arranque, buscar actualizaciones, descargar los complementos y modelos locales que instales, y obtener las páginas web y los subtítulos de YouTube que añadas. Los archivos de audio y vídeo que añadas se suben a Gemini para transcribirlos.

---

## ❓ Preguntas frecuentes

**¿Es gratis?** ResearchBook es gratuito y de código abierto (MIT). Pagas a tu proveedor de IA por el uso, o usas el nivel gratuito de Gemini; la búsqueda local es gratuita.

**¿En qué se diferencia de NotebookLM?** Tus cuadernos se quedan en tu ordenador, eliges el proveedor de IA y el modelo, las citas abren el pasaje exacto y los asistentes de programación pueden usar tus cuadernos mediante MCP.

**¿Funciona sin conexión?** La lectura, la organización y la búsqueda local funcionan sin conexión. Las respuestas y Studio necesitan el proveedor de IA que hayas configurado (o un modelo local detrás de una pasarela compatible con OpenAI).

**¿Qué idiomas admite?** La interfaz está disponible en inglés, vietnamita, francés, chino, español y alemán. La IA responde en los seis idiomas (o en el de tu pregunta); el lector Avanzado busca en documentos en muchos más idiomas.

**¿Puede mi asistente leer cuadernos protegidos con contraseña?** No. Esos cuadernos solo están disponibles en la aplicación web.

---

## 🐛 Solución de problemas

| Problema | Solución |
|---|---|
| PowerShell dice `running scripts is disabled` | Usa el **Símbolo del sistema** (`cmd`) |
| `'npm'` o `'rsbook' is not recognized` | Cierra el terminal y abre uno nuevo |
| No hay ningún modelo para elegir | **Ajustes → IA y claves API** y pega una clave |
| "Invalid API key" / "Quota exceeded" | Vuelve a introducir la clave, revisa tu saldo o usa **Reintentar con otro modelo** |
| Un PDF escaneado o una imagen no tiene texto | Necesitas una clave de Gemini, Claude u OpenAI; después, **Volver a procesar** desde el menú ⋮ de la fuente |
| No se puede obtener una página web | El sitio bloquea las herramientas automáticas o requiere iniciar sesión: copia el texto y usa **Pegar texto** |
| Cualquier otra cosa | **Ajustes → Acerca de → Crear informe de errores** (o `rsbook report`) y adjúntalo a una [incidencia](https://github.com/researchbook-team/ResearchBook/issues) |

---

## 🛠️ Tecnologías

FastAPI + Uvicorn · SQLite (WAL, FTS5) · React 19 + Vite + TypeScript + Tailwind · ONNX Runtime (multilingual-e5-small, BGE-M3, Granite 97M, BGE Reranker v2 M3) · httpx (sin SDK de proveedores) · CLI de Node.js y servidor MCP (sin dependencias).

Documentación para desarrolladores (ejecutar desde el código fuente, configuración, seguridad, pruebas, versiones): [docs/development.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/development.md) · traducciones: [docs/i18n.md](https://github.com/researchbook-team/ResearchBook/blob/main/docs/i18n.md).

---

## 🤝 Contribuir

Se agradecen reportes de errores, traducciones, documentación y código. Empieza por [CONTRIBUTING.md](https://github.com/researchbook-team/ResearchBook/blob/main/CONTRIBUTING.md) y los [good first issues](https://github.com/researchbook-team/ResearchBook/labels/good%20first%20issue); haz preguntas en [Discussions](https://github.com/researchbook-team/ResearchBook/discussions). Informa de problemas de seguridad en privado según [SECURITY.md](https://github.com/researchbook-team/ResearchBook/blob/main/SECURITY.md).

---

## 📬 Contacto

- Sitio web oficial: [huyrsbook.dev](https://huyrsbook.dev/)
- Correo electrónico: [khongcobiet1049@gmail.com](mailto:khongcobiet1049@gmail.com)
- Discord: [discord.com/invite/8KA7KvGEp](https://discord.com/invite/8KA7KvGEp)
- GitHub: [researchbook-team/ResearchBook](https://github.com/researchbook-team/ResearchBook)
- npm: [researchbook](https://www.npmjs.com/package/researchbook)

---

## 📄 Licencia

[MIT](https://github.com/researchbook-team/ResearchBook/blob/main/LICENSE) - puedes usarlo, copiarlo, modificarlo y distribuirlo libremente, incluso con fines comerciales, siempre que conserves el aviso de copyright y la licencia.
