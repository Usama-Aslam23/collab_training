# Web app (`apps/web`)

The Next.js UI lives at [`opening-trainer/`](../opening-trainer/) during the strangler migration. Run it from there:

```bash
cd opening-trainer
npm install
npm run dev
```

Point env at the **platform API** (single process on port 8000):

```env
OPENING_API_URL=http://127.0.0.1:8000
ANALYSIS_API_URL=http://127.0.0.1:8000
```

Start the API from `platform/` with `./scripts/run-api.sh`.
