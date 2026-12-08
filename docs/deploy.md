# Deploying

The app ships as one container: the API, the web page and the frozen model. Nothing here
needs a database. Deploying needs **your own hosting account**; Claude prepared the files but
created no account and started nothing that costs money (D19).

## 1. Try the image locally (needs Docker)

```powershell
docker build -t imaginary .
docker run --rm -p 8000:8000 -e API_KEY=<at least 16 random characters> imaginary
```

Open http://127.0.0.1:8000. The page shows an **API key** field; paste the same value.
Generate a strong key with:

```powershell
.\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

CI builds this image on every change and smoke-tests it (`.github/workflows/container.yml`):
the model loads, `/predict` answers with the key and returns 401 without it, feedback is stored,
and the process runs as an unprivileged user.

## 2. Put it on a host

Any host that runs a Dockerfile works. It must set `PORT` or route to 8000, and use `/health`
as the health check (it returns `"model_loaded": true` when ready).

**Render (blueprint included):** in the Render dashboard choose *New → Blueprint*, pick this
repository, and confirm. `render.yaml` creates one free web service, generates `API_KEY` for you
(copy it from the service's *Environment* tab) and turns feedback off. Auto-deploy is off, so
you choose when to redeploy.

**Others** (Fly.io, Google Cloud Run, Azure Container Apps, a VM): build from the `Dockerfile`
and set the variables below. Check the provider's current pricing before you create anything.

## 3. Settings for a public deployment

| Variable | Recommended | Why |
|---|---|---|
| `API_KEY` | always set (16+ chars) | otherwise anyone with the URL can use the API |
| `FEEDBACK_PATH` | `""` unless you attach a persistent disk | container files vanish on redeploy |
| `FEEDBACK_STORE_TEXT` | leave unset (`0`) | storing customer messages is personal data (D19) |
| `CORS_ORIGINS` | leave empty | the page is same-origin |
| `LOG_LEVEL` | `INFO` | logs never contain message text or the key |

To keep feedback, attach a persistent disk, point `FEEDBACK_PATH` at a file on it, and back it up.

## 4. Known limits

- **One shared key**, not per-user accounts. Rotate it by changing `API_KEY` and redeploying.
- **No rate limiting** in the app. Use your host's or a proxy's limits if the URL is public.
- **HTTPS** comes from the host (Render, Cloud Run and Fly terminate TLS for you). Don't send
  the key over plain HTTP.
- The model is English-only and has no "none of these" class; low-confidence messages are flagged
  for human review (see the README).
