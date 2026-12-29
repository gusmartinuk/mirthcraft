# bridgelink lab scaffold

Compose definition for the **BridgeLink** (Innovar Healthcare) open-source lab
(see [docs/lab/BRIDGELINK.md](../../docs/lab/BRIDGELINK.md) and
[ADR-0015](../../docs/adr/0015-bridgelink-lab.md)).

```bash
cd labs/bridgelink
mkdir -p secrets && printf 'admin' > secrets/admin_password
docker compose up -d
# Wait for HTTPS on 127.0.0.1:20443
# Default login: admin / admin
```

Do **not** commit real passwords. Local test default is `admin` (also written to
gitignored `secrets/admin_password` for `MIRTHCRAFT_BRIDGELINK_PASSWORD_FILE`).

Free/OSS capabilities ship in the base image (connectors + Lookup Manager +
Version History). Drop extra free extension ZIPs under `custom-extensions/`.
Commercial plugins are not vendored.
