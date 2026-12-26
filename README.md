![LURA.AI - Your Intelligent Knowledge Assistant](docs/screenshots/lura-banner.png)
# LURA.AI

**An AI-powered assistant for conversations, research, and
document-based knowledge.**

LURA.AI is a full-stack AI assistant with a React frontend and a FastAPI
backend. It combines conversational AI, web search, calculation tools,
and retrieval over uploaded documents in one workspace.

> Project status: The deployed application is running and its `/health`
> endpoint currently reports a healthy service. The Enterprise Knowledge
> sidebar item is visible in the current frontend, but its navigation is
> not yet implemented.

## Screenshots

### Home

![LURA.AI home screen](docs/screenshots/homepage.webp)

### AI conversation

![LURA.AI conversation view](docs/screenshots/ai-conversation.webp)

## Current capabilities

* Conversational AI interface with streaming responses.
* Conversation history, including opening, renaming, and deleting
chats.
* Stop/cancel support for an active response.
* Tool-assisted answers using web search and a calculator.
* Upload and indexing of supported documents for document-based
questions.
* Document listing and deletion endpoints.
* Markdown-formatted assistant responses and syntax-highlighted code.
* Light and dark interface themes.
* Configurable model provider: Ollama or Gemini.

## Supported uploads

The backend currently accepts files up to **25 MB** with these
extensions:

Type            Supported formats

\---

Text and data   `.txt`, `.md`, `.csv`
PDF             `.pdf`
Word            `.doc`, `.docx`
Excel           `.xls`, `.xlsx`
PowerPoint      `.ppt`, `.pptx`
Images          `.jpg`, `.jpeg`, `.png`

Document extraction uses format-specific loaders. PDF extraction uses
PyMuPDF/PyPDF with RapidOCR available for scanned content; image text
extraction uses RapidOCR. Legacy `.doc` and `.ppt` files require
LibreOffice to be installed on the backend host.

## Technology

### Frontend

* React 19
* Create React App (`react-scripts`)
* Axios
* `react-markdown`, `remark-gfm`, and `rehype-highlight`
* `highlight.js`
* `lucide-react`

### Backend and AI

* Python and FastAPI
* LangChain and LangGraph
* Ollama or Gemini chat model provider
* Tool calling for web search, calculator, and document retrieval
* RapidOCR, PyMuPDF, and PyPDF for document/image text extraction

### Storage and persistence

* PostgreSQL with pgvector for hosted vector storage when
`DATABASE\_URL` is configured
* ChromaDB as the local vector-store option
* PostgreSQL or SQLite for chat history
* Tigris (S3-compatible object storage) for uploaded document files

## Repository layout

``` text
LURA/
├── backend/
│   └── app/
│       ├── agents/
│       ├── db/
│       ├── rag/
│       ├── services/
│       ├── tools/
│       └── main.py
├── frontend/
│   ├── public/
│   └── src/
├── data/                 # Local runtime data; not required in Git
├── requirements.txt
└── .gitignore
```

## Run locally

The following commands are for Windows PowerShell.

### 1\. Clone the repository

``` powershell
git clone https://github.com/bhuvan0603/LURA.AI.git
Set-Location .\\LURA.AI
```

### 2\. Create and activate a Python environment

``` powershell
py -3.10 -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 3\. Configure backend environment variables

Create a `.env` file in the project root. Do not commit this file.
Configure the provider and services you intend to use.

The source code reads configuration including:

* `LLM\_PROVIDER` (`ollama` or `gemini`)
* `GOOGLE\_API\_KEY` when using Gemini
* `GEMINI\_CHAT\_MODEL`
* `DATABASE\_URL` for PostgreSQL-backed chat history and hosted vector
storage
* `GEMINI\_EMBEDDING\_DIMENSIONS`
* `CHROMA\_COLLECTION\_NAME`
* `CORS\_ORIGINS`
* `TIGRIS\_BUCKET\_NAME`
* `TIGRIS\_ACCESS\_KEY\_ID`
* `TIGRIS\_SECRET\_ACCESS\_KEY`
* `TIGRIS\_ENDPOINT\_URL`
* `TIGRIS\_REGION`

The exact required variables depend on the selected model and storage
configuration. Tigris credentials and bucket configuration are required
by the current storage service initialization. Never place real
credentials in source control.

If using Ollama, install and run Ollama separately and make the selected
model available locally. If using Gemini, provide a valid Google API
key.

### 4\. Start the backend

From the project root:

``` powershell
python -m uvicorn app.main:app --app-dir backend --reload
```

Backend API: `http://127.0.0.1:8000`

Interactive API documentation: `http://127.0.0.1:8000/docs`

Health check: `http://127.0.0.1:8000/health`

### 5\. Start the frontend

Open a second PowerShell window:

``` powershell
Set-Location .\\LURA.AI\\frontend
npm install
$env:REACT\_APP\_API\_URL = "http://127.0.0.1:8000"
npm start
```

The frontend development server normally opens at
`http://localhost:3000`.

## API overview

The FastAPI application currently defines these routes:

\---

Method                  Endpoint                     Purpose

\---

`GET`                   `/`                          API welcome response

`GET`                   `/health`                    Service health
information

`POST`                  `/chat`                      Non-streaming chat

`POST`                  `/chat/stream`               Streaming chat

`POST`                  `/chat/cancel/{thread\_id}`   Cancel an active
generation

`GET`                   `/chats`                     List conversations

`GET`                   `/chats/{thread\_id}`         Get a conversation

`PATCH`                 `/chats/{thread\_id}`         Rename a conversation

`DELETE`                `/chats/{thread\_id}`         Delete a conversation

`POST`                  `/upload`                    Upload and process a
document

`GET`                   `/documents`                 List indexed documents

`DELETE`                `/documents/{document\_id}`   Delete a document and
its indexed content
---

For request and response schemas, use the running API's `/docs` page.

## Deployment

The project has been deployed with: - Frontend: Vercel ---
https://lura-ai-xi.vercel.app/ - Backend: Render ---
https://lura-ai-backend.onrender.com

The frontend uses `REACT\_APP\_API\_URL` to select its backend API URL.
Configure this variable in the frontend deployment environment and allow
the deployed frontend origin in the backend's `CORS\_ORIGINS` setting.

## Current development notes

* The health endpoint has been verified and returned
`status: healthy`.
* A document upload initially failed once and succeeded on retry;
intermittent upload failures still need log-based investigation if
they recur.
* The Enterprise Knowledge sidebar label is currently present but does
not yet navigate to a dedicated screen. The backend already exposes
document listing and deletion endpoints; frontend navigation remains
future work.

## Security and configuration

* Keep `.env`, API keys, database URLs, and Tigris credentials
private.
* Do not commit local databases, uploaded private documents,
vector-store data, or runtime files.
* Review screenshots and sample documents for personal or confidential
information before publishing.
* Configure CORS for the actual frontend origin rather than allowing
untrusted origins.

## Contributing

Issues and suggestions are welcome. Before submitting changes, please
describe the problem, the proposed change, and how it was tested.

[![Architecture diagram of bhuvan0603/lura.ai](https://gitdiagram.com/bhuvan0603/lura.ai/diagram.png)](https://gitdiagram.com/bhuvan0603/lura.ai?utm_source=readme&utm_medium=picture)
## License

No license file was present in the inspected project files. Unless a
license is added to the repository, all rights remain with the copyright
holder and reuse should not be assumed to be permitted.

