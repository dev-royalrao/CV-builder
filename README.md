# CV-builder: Job Resume Creator

Created by royal-rao.

A website where customers sign up, add a job (paste the description or a link), and get a resume and cover letter tailored to that job. Resume bullets follow Google's XYZ format: accomplished X, as measured by Y, by doing Z.

## What's inside

| Part | Where | Stack |
|------|-------|-------|
| Backend API | `backend/` | FastAPI, Python 3.14, SQLite or PostgreSQL |
| Website | `frontend/` | Next.js 16, React 19, Tailwind CSS |
| PDFs | backend | Headless Chromium (Playwright) |

- **Customers** sign up at `/signup`, log in at `/login`, and see only their own resumes and jobs.
- **Admin** logs in at `/admin/login` (credentials from `.env`) and gets a dashboard with customers, logins, revenue, payments, feature switches and the AI choice.
- **AI**: Google Gemini, Groq, OmniRoute or FreeLLMAPI, set in `.env` and switched in the admin dashboard.

## Run it locally

Needs Python 3.14+ with [uv](https://docs.astral.sh/uv/) and Node.js (see `frontend/.nvmrc`).

```bash
cd backend
cp .env.example .env        # then fill in ADMIN_*, SECRET_KEY and one AI provider
uv sync
uv run playwright install chromium
uv run app                  # API on PORT from .env
```

```bash
cd frontend
npm install
BACKEND_ORIGIN=http://127.0.0.1:8100 npx next dev -H 127.0.0.1 -p 3100
```

On macOS you can also double-click `Start Job Resume Creator.command`.

Generated job folders are saved in `backend/Job Applications/`; job descriptions for a coding agent go in `backend/jobs/`. Both are gitignored.

## Tests

```bash
cd backend && uv run pytest
cd frontend && npm run test && npm run lint
```

## Licence

Built on [Resume Matcher](https://github.com/srbhr/Resume-Matcher) (Apache-2.0). See `LICENSE`.
