<!-- Keep this document in sync with README.pt-BR.md. -->

# JobScouter Web

**English** | [Português (pt-BR)](README.pt-BR.md)

JobScouter frontend built with Next.js (App Router) to browse jobs, trigger sync runs, and follow AI analysis.

## Requirements

- Node.js LTS
- JobScouter API available (locally or via Docker Compose)

## Configuration

Environment variables used by the frontend:

- `NEXT_PUBLIC_API_BASE_PATH` (default: `/api/v1`)
- `NEXT_PUBLIC_API_BASE_URL` (optional, useful for local development without proxy)

Example `.env.local`:

```bash
NEXT_PUBLIC_API_BASE_PATH=/api/v1
# NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

## Development

```bash
npm install
npm run dev
```

Application available at `http://localhost:3000`.

## Dashboard Pagination

The job list uses backend pagination (`GET /jobs?page=&size=`) and syncs with the URL.

- The current page is controlled by query param, e.g. `/?page=2`.
- Navigating pages updates the URL and triggers a new fetch.
- Loading state is shown while switching pages to signal an update.
- Expected API contract:

```json
{
	"items": [],
	"total": 0,
	"page": 1,
	"size": 50
}
```

## Activity streaming (SSE)

The `GET /api/v1/control/stream` endpoint opens a Server-Sent Events connection with API activity. It is disabled when `APP_ENV` is `production` or `prod` (returns 403) and remains available in other environments (default `development`).

Emitted events:

- `log`: new application log lines, with secret redaction.
- `tasks`: snapshot of background task state (`ingest`, `analyze`, `cleanup`).

```bash
curl -N http://localhost/api/v1/control/stream
```

The `ActivityPanel` component consumes the stream; the `useTaskStream` hook keeps at most 500 lines in memory.

The response uses `Cache-Control: no-cache, no-transform` and `X-Accel-Buffering: no` headers to prevent proxy buffering.

## Useful scripts

```bash
npm run lint
npm run build
```
