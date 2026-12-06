#!/usr/bin/env bash
# Launch Mirth Connect Java Administrator without IcedTea/javaws.
# IcedTea JNLPClassLoader breaks Reflections (zip file closed) on modern JDKs;
# this script loads client-lib + extension jars from the filesystem instead.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
OUT="${MIRTH_ADMIN_HOME:-$ROOT/admin-client}"
BASE="${MIRTH_ADMIN_URL:-https://127.0.0.1:19443}"
SERVER="${MIRTH_SERVER_URL:-https://127.0.0.1:8443}"
VERSION="${MIRTH_VERSION:-4.5.2}"
JFX_HOME="${JAVAFX_HOME:-/tmp/javafx-sdk/javafx-sdk-21.0.5}"
# HiDPI (this lab host is ~193 DPI / 4K). Override: MIRTH_UI_SCALE=1.5 make mirthoss-admin
UI_SCALE="${MIRTH_UI_SCALE:-2}"

download_jars() {
  mkdir -p "$OUT/client-lib" "$OUT/extensions"
  echo "Syncing Admin jars from $BASE ..."
  curl -sk "$BASE/webstart.jnlp" -o "$OUT/webstart.jnlp"
  grep -oE 'webstart/client-lib/[^"]+\.jar' "$OUT/webstart.jnlp" | while read -r rel; do
    bn=$(basename "$rel")
    [[ -s "$OUT/client-lib/$bn" ]] && continue
    curl -sk "$BASE/$rel" -o "$OUT/client-lib/$bn"
  done
  grep -oE 'webstart/extensions/[^"]+\.jnlp' "$OUT/webstart.jnlp" | while read -r ej; do
    name=$(basename "$ej" .jnlp)
    mkdir -p "$OUT/extensions/$name"
    curl -sk "$BASE/$ej" -o "$OUT/extensions/$name.jnlp"
    grep -oE 'href="[^"]+\.jar"' "$OUT/extensions/$name.jnlp" | sed 's/href="//;s/"$//' | while read -r hj; do
      bn=$(basename "$hj")
      dest="$OUT/extensions/$name/$bn"
      [[ -s "$dest" ]] && continue
      case "$hj" in
        webstart/*) url="$BASE/$hj" ;;
        *) url="$BASE/$(dirname "$ej")/$hj" ;;
      esac
      curl -sk "$url" -o "$dest"
    done
  done
}

ensure_javafx() {
  if [[ -d "$JFX_HOME/lib" ]]; then
    return 0
  fi
  echo "Downloading OpenJFX 21 SDK to /tmp/javafx-sdk ..."
  mkdir -p /tmp/javafx-sdk
  curl -fsSL -o /tmp/javafx-sdk/javafx.zip \
    'https://download2.gluonhq.com/openjfx/21.0.5/openjfx-21.0.5_linux-x64_bin-sdk.zip'
  unzip -qo /tmp/javafx-sdk/javafx.zip -d /tmp/javafx-sdk
  rm -f /tmp/javafx-sdk/javafx.zip
  JFX_HOME=/tmp/javafx-sdk/javafx-sdk-21.0.5
}

if [[ "${1:-}" == "--sync" ]] || [[ ! -f "$OUT/client-lib/mirth-client.jar" ]]; then
  download_jars
  shift || true
fi

ensure_javafx

# Exclude Mirth-bundled openjfx.jar (no natives); use Gluon module path instead.
mapfile -t JARS < <(find "$OUT/client-lib" "$OUT/extensions" -name '*.jar' ! -name 'openjfx.jar' | sort)
CP=$(IFS=:; echo "${JARS[*]}")

exec java -Xmx512m \
  --module-path "$JFX_HOME/lib" \
  --add-modules=javafx.controls,javafx.swing,javafx.web,java.sql.rowset \
  --add-exports=java.base/com.sun.crypto.provider=ALL-UNNAMED \
  --add-exports=java.base/sun.security.provider=ALL-UNNAMED \
  --add-exports=java.base/sun.security.action=ALL-UNNAMED \
  --add-opens=java.base/java.lang=ALL-UNNAMED \
  --add-opens=java.base/java.lang.reflect=ALL-UNNAMED \
  --add-opens=java.base/java.math=ALL-UNNAMED \
  --add-opens=java.base/java.net=ALL-UNNAMED \
  --add-opens=java.base/java.security=ALL-UNNAMED \
  --add-opens=java.base/java.security.cert=ALL-UNNAMED \
  --add-opens=java.base/java.text=ALL-UNNAMED \
  --add-opens=java.base/java.util=ALL-UNNAMED \
  --add-opens=java.base/sun.security.pkcs=ALL-UNNAMED \
  --add-opens=java.base/sun.security.rsa=ALL-UNNAMED \
  --add-opens=java.base/sun.security.x509=ALL-UNNAMED \
  --add-opens=java.desktop/java.awt=ALL-UNNAMED \
  --add-opens=java.desktop/java.awt.color=ALL-UNNAMED \
  --add-opens=java.desktop/java.awt.font=ALL-UNNAMED \
  --add-opens=java.desktop/javax.swing=ALL-UNNAMED \
  --add-opens=java.xml/com.sun.org.apache.xalan.internal.xsltc.trax=ALL-UNNAMED \
  -Dprism.order=sw \
  -Dsun.java2d.uiScale="${UI_SCALE}" \
  -Dglass.gtk.uiScale="${UI_SCALE}" \
  -Dprism.allowhidpi=true \
  -cp "$CP" \
  com.mirth.connect.client.ui.Mirth \
  "$SERVER" \
  "$VERSION" \
  "$@"
