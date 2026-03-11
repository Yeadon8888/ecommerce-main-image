# Cloudflare Upload Worker

This worker is the shareable upload gateway for the ecommerce main image skill.

## Endpoints

- `POST /upload?key=<object-key>` uploads a file into R2.
- `GET /files/<object-key>` serves the uploaded file publicly.
- `GET /healthz` returns a simple health check.

Clients only need one application-level secret: `UPLOAD_API_KEY`.

## Deploy with Wrangler

```bash
cd cloudflare-upload-worker
npx wrangler r2 bucket create ecommerce-main-image-assets
printf '%s' 'replace-with-a-long-random-key' | npx wrangler secret put UPLOAD_API_KEY
npx wrangler deploy
```
