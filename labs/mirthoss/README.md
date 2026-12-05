# mirthoss lab scaffold

Compose definition for the open-source Mirth Connect lab (see [docs/lab/MIRTH_OSS.md](../../docs/lab/MIRTH_OSS.md) and [ADR-0009](../../docs/adr/0009-mirth-oss-lab.md)).

```bash
cd labs/mirthoss
docker compose up -d
# Wait for HTTPS on 127.0.0.1:19443, then set admin password in Administrator.
```

Do **not** commit real passwords. Local test default is `admin` (also written to gitignored `secrets/admin_password` for `MIRTHCRAFT_MIRTH_PASSWORD_FILE`). Rotation is optional for this throwaway lab.
