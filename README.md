# CareerPilot

A student career assistant for the [Alumnx FDE Talent Hunt](https://docs.google.com/document/d/1A3hEAn0YzPu7wB-AS7Zqxe4izVH5P_uM_ogwtZ5ykTE/edit). FastAPI serves both the React build and the API.

## Run locally

On the prepared Windows machine, open PowerShell in the project folder and run `.\careerpilot.cmd`. Open http://127.0.0.1:8001. The launcher reuses an existing server. After frontend edits run `.\careerpilot.cmd build` and refresh the browser. Restart the server after editing .env.

For manual npm commands in this PowerShell session, use the bundled runtime:

```powershell
$env:Path = "$PWD\.tools\node-v22.16.0-win-x64;$env:Path"
npm.cmd ci
npm.cmd run build
```

For a fresh checkout use Python 3.12 and Node 22.16+ with npm.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r semantic.txt
npm ci
npm run build
if (!(Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m pytest test_app.py
.\.venv\Scripts\python.exe -m uvicorn server:app --port 8001
```

## Configuration

- GEMINI_FDE_TALENT_HUNT_KEY uses Gemini 3.5 Flash-Lite through the [event gateway](https://github.com/alumnx-ai-labs/fde-talent-hunt-key-instructions). Without it the app displays local sources and uses keyword rules. AI sentiment is unavailable in that mode.
- MCP_URL is your private Streamable HTTP link from [Alumnx Jobs](https://alumnx.com/jobs). Keep it server-side. Use the two job searches with a synthetic résumé before a demo. The adapter expects a single text argument and Markdown or JSON listings with HTTPS links. Check the live schemas if results cannot be parsed.
- [Gemini 3.5 Flash-Lite standard pricing](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) in USD per million tokens uses INPUT_RATE=0.30, CACHED_INPUT_RATE=0.03 and OUTPUT_RATE=2.50 including thinking. Earlier unpriced turns use current rates and assume uncached prompts where cache counts are missing. Estimates exclude storage, credits and gateway adjustments.
- DATABASE_URL defaults to SQLite for one local instance. For PostgreSQL use postgresql+psycopg://user:password@host/database with a dedicated database. Tables are created at startup.
- SEMANTIC=1 enables normalized MiniLM embeddings and FAISS. Set HF_HUB_OFFLINE=0 on a new machine to allow the first model download. With the model cached use HF_HUB_OFFLINE=1. SEMANTIC=0 uses lightweight word matching.

## Request flow

1. main.jsx submits a conversation ID, question and optional location or résumé. server.py scopes conversation history and analytics to a random browser cookie. Clearing cookies loses access to previous chats.
2. jobs.py extracts only recognized skills, qualifications and explicit years from PDF or DOCX. Scans need OCR before upload. Dates and implied experience are not inferred. The raw upload is closed after parsing. Never paste contact information into chat.
3. assistant_core.py sends up to five prior exchanges to Gemini for routing, topic classification and tone estimation. Each explicit rating supersedes the estimate in the dashboard. User-entered text, retrieved passages and matching evidence may reach Gemini. The MCP service receives the search terms or extracted profile and location.
4. knowledge.py splits the [knowledge document](https://docs.google.com/document/d/12lz4L7rbOod86ouZ_ir5pd_uwySbnuw6uUKwNaZcd84/edit) by section. Replace kb.txt with a fresh plain-text export and restart to rebuild. The three best qualifying passages are available for inspection.
5. jobs.py calls only search_jobs_by_keyword or search_jobs_by_resume. It deduplicates links and ranks by skill coverage (70 points), experience (20) and location (10). Missing skills mean absent from the extracted profile. Check the listing before applying.
6. server.py saves the turn, extracted profile, job cards, sources, stage usage and ratings. Analytics summarizes the current browser's conversations. No cross-user administrator view is exposed.

## Verification and hosting

The offline tests use an isolated SQLite database, synthetic DOCX and mocked job transport. Try a program question, follow up about eligibility, rate a response and inspect Analytics. Verify both MCP searches and Gemini with real credentials before publishing.

For a single-service host, install Python dependencies, build the frontend with npm ci and npm run build, and run `uvicorn server:app --host 0.0.0.0 --port $PORT`. Use persistent PostgreSQL and HTTPS. For a public deployment add access controls, request limits, upload limits at the proxy and a retention policy. The local cookie is not an account login. Do not commit .env or database files.


## Vercel and GitHub

Import the repository as a Vite project. The production build serves dist, and vercel.json routes API calls to api/index.py. Connect a pooled Neon PostgreSQL DATABASE_URL. Configure GEMINI_FDE_TALENT_HUNT_KEY and MCP_URL as production secrets plus the three pricing rates in .env.example. Keep credentials out of Git and preview builds.

Vercel uses weighted word matching with heading bonuses to avoid packaging PyTorch and the model in a serverless function. Local development uses MiniLM and FAISS. The deployed app caps chat requests per warm worker, which does not provide a global credit limit. Set platform-level limits before broad distribution. Browser cookies provide session continuity, not authenticated accounts.

Verify with a synthetic PDF or DOCX only. Never commit real résumés, private links or database files.
