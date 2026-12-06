# mirthoss lab scaffold

Compose definition for the open-source Mirth Connect lab (see [docs/lab/MIRTH_OSS.md](../../docs/lab/MIRTH_OSS.md) and [ADR-0009](../../docs/adr/0009-mirth-oss-lab.md)).

```bash
cd labs/mirthoss
docker compose up -d
# Wait for HTTPS on 127.0.0.1:19443
# Java Admin (avoid icedtea javaws): from repo root
make mirthoss-admin SYNC=1   # first time
make mirthoss-admin
# Login https://127.0.0.1:8443 with admin / secrets/admin_password
# Complete "Welcome to Mirth Connect" on first login
```

Do **not** commit real passwords. Local test default is `admin` (also written to gitignored `secrets/admin_password` for `MIRTHCRAFT_MIRTH_PASSWORD_FILE`). Rotation is optional for this throwaway lab. Downloaded Admin jars live in gitignored `admin-client/`.
