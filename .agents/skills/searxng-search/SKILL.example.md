---
name: searxng-search
description: Search the web via the local SearXNG instance with curl. Use when you need current information or web results.
---

# SearXNG Search

Base URL: `http://localhost:8086`

## Command

```bash
curl -s "http://localhost:8086/search?q=QUERY&format=json" | jq '.results[:5] | .[] | {title, url, content}'
```

## Rules

1. Endpoint is always `/search`.
2. Search term goes in `q=`. Replace spaces with `+`.
3. Wrap the whole URL in double quotes.
4. Use `format=json` and pipe to `jq` to keep output short. If `jq` prints a parse error, the reply is not JSON (403, 404, 500, or an HTML page). Use the HTML fallback below.
5. Keep queries short (2-6 keywords).
6. If results are poor, rephrase and retry once. Then say you could not find it.

## HTML fallback

```bash
curl -s "http://localhost:8086/search?q=QUERY" | grep -o '<h3><a href="[^"]*"' | head -5
```

Prints one result URL per line. If it prints nothing, say search is unavailable.

## Optional parameters

- `&categories=news` (also: `general`, `images`, `science`, `it`)
- `&time_range=day` (also: `week`, `month`, `year`)
- `&pageno=2`
