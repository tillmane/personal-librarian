# Test data (your real samples)

Put real content here to check the fetchers against what you actually read:

- `urls.txt`: one URL per line (web pages, PDF links, YouTube links). Lines starting with `#` are comments. See `urls.example.txt`.
- Any `*.pdf` files: each one is checked as if it were uploaded.

**Nothing in this folder is committed except this README and `urls.example.txt`.** The repo is public, and these samples may be copyrighted or private. The folder is also kept out of Docker images; the containers see it through the `./backend` mount.

Run the live check (it makes real network requests; never part of the test suite):

```bash
docker compose exec worker python -m scripts.check_fetch
docker compose exec worker python -m scripts.check_fetch --show-segments 5
```

Use the worker container so the headless-browser fallback works. The automated tests use synthetic fixtures in `tests/fixtures/ingest/` instead. When a real page extracts badly, turn it into a small synthetic fixture and a test.
