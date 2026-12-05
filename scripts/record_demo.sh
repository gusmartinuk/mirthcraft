#!/usr/bin/env bash
# Render docs/assets/mirthcraft-demo.gif via vhs (MC-105).
# Offline by default (bundled demo fixture). No live Mirth/OIE required.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS="$ROOT/.tools"
OUT="$ROOT/docs/assets/mirthcraft-demo.gif"
VHS_VER="2.0.0"
TTYD_VER="1.7.7"

mkdir -p "$TOOLS" "$ROOT/docs/assets"

need_cmd() {
  command -v "$1" >/dev/null 2>&1
}

ensure_ffmpeg() {
  if ! need_cmd ffmpeg; then
    echo "record-demo: ffmpeg is required (install system ffmpeg)." >&2
    exit 1
  fi
}

ensure_vhs() {
  if [[ -x "$TOOLS/vhs" ]]; then
    return 0
  fi
  local arch url tmp
  case "$(uname -m)" in
    x86_64|amd64) arch="x86_64" ;;
    aarch64|arm64) arch="arm64" ;;
    *)
      echo "record-demo: unsupported arch $(uname -m)" >&2
      exit 1
      ;;
  esac
  url="https://github.com/charmbracelet/vhs/releases/download/v${VHS_VER}/vhs_${VHS_VER}_Linux_${arch}.tar.gz"
  tmp="$(mktemp -d)"
  echo "record-demo: downloading vhs v${VHS_VER}…"
  curl -fsSL "$url" -o "$tmp/vhs.tgz"
  tar -xzf "$tmp/vhs.tgz" -C "$tmp"
  cp "$tmp"/vhs_*/vhs "$TOOLS/vhs"
  chmod +x "$TOOLS/vhs"
  rm -rf "$tmp"
}

ensure_ttyd() {
  if [[ -x "$TOOLS/ttyd" ]]; then
    return 0
  fi
  local arch url
  case "$(uname -m)" in
    x86_64|amd64) arch="x86_64" ;;
    aarch64|arm64) arch="aarch64" ;;
    *)
      echo "record-demo: unsupported arch $(uname -m)" >&2
      exit 1
      ;;
  esac
  url="https://github.com/tsl0922/ttyd/releases/download/${TTYD_VER}/ttyd.${arch}"
  echo "record-demo: downloading ttyd ${TTYD_VER}…"
  curl -fsSL "$url" -o "$TOOLS/ttyd"
  chmod +x "$TOOLS/ttyd"
}

ensure_venv() {
  if [[ ! -x "$ROOT/.venv/bin/mirthcraft" ]]; then
    echo "record-demo: missing .venv; run: make install" >&2
    exit 1
  fi
}

ensure_ffmpeg
ensure_vhs
ensure_ttyd
ensure_venv

HOME_DIR="$(mktemp -d "${TMPDIR:-/tmp}/mirthcraft-record-home.XXXXXX")"
WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/mirthcraft-record-work.XXXXXX")"
TAPE="$WORK_DIR/readme-demo.tape"
cleanup() {
  rm -rf "$HOME_DIR" "$WORK_DIR" "$ROOT/mirthcraft-demo"
}
trap cleanup EXIT

export PATH="$TOOLS:$ROOT/.venv/bin:$PATH"

# Copy a self-contained runner into the temp work dir (vhs cwd).
cat >"$WORK_DIR/run.sh" <<EOF
#!/usr/bin/env bash
set -euo pipefail
export PATH="$ROOT/.venv/bin:\$PATH"
unset MIRTHCRAFT_VERIFY_SSL MIRTHCRAFT_TARGET MIRTHCRAFT_PASSWORD_FILE
unset MIRTHCRAFT_WORKSPACE MIRTHCRAFT_ENV
export MIRTHCRAFT_HOME="$HOME_DIR"
mkdir -p "\$MIRTHCRAFT_HOME"
cd "$ROOT"

echo "# MirthCraft: safe MCP bridge for Mirth Connect / OIE"
sleep 0.7

mkdir -p "\$MIRTHCRAFT_HOME/secrets"
printf '%s\n' 'demo-password-not-used-offline' >"\$MIRTHCRAFT_HOME/secrets/admin_password"
chmod 600 "\$MIRTHCRAFT_HOME/secrets/admin_password"

printf '\$ %s\n' 'mirthcraft init --non-interactive --preset custom --url https://127.0.0.1:18443 --username admin --password-file ~/.mirthcraft/secrets/admin_password --insecure --workspace ./mirthcraft-demo/workspace --no-test'
# init writes under MIRTHCRAFT_HOME; keep password file path relative to that home.
mirthcraft init --non-interactive --preset custom \
  --url https://127.0.0.1:18443 --username admin \
  --password-file "\$MIRTHCRAFT_HOME/secrets/admin_password" \
  --insecure --workspace "$ROOT/mirthcraft-demo/workspace" --no-test
sleep 1.0

printf '\$ %s\n' 'mirthcraft demo --out ./mirthcraft-demo --force'
mirthcraft demo --out ./mirthcraft-demo --force
sleep 1.0

export MIRTHCRAFT_WORKSPACE="$ROOT/mirthcraft-demo/workspace"
printf '\$ %s\n' 'export MIRTHCRAFT_WORKSPACE=\$PWD/mirthcraft-demo/workspace'

printf '\$ %s\n' 'mirthcraft doctor --offline'
mirthcraft doctor --offline || true
sleep 1.0

printf '\$ %s\n' 'mirthcraft validate'
mirthcraft validate
sleep 1.0

printf '\$ %s\n' 'mirthcraft diff --base sample-adt-inbound-11111111'
mirthcraft diff --base sample-adt-inbound-11111111
sleep 1.0

echo "# PROD never registers write / deploy / test-inject tools"
sleep 0.5

printf '\$ %s\n' 'mirthcraft --target prod info'
mirthcraft --target prod info
sleep 1.2

printf '\$ %s\n' "echo 'Try it: uvx mirthcraft demo'"
echo "Try it: uvx mirthcraft demo"
sleep 2.0
EOF
chmod +x "$WORK_DIR/run.sh"

# Keep a checked-in template in sync for humans; render uses the temp tape.
cat >"$ROOT/docs/demo/readme-demo.tape" <<'TEMPLATE'
# MirthCraft README demo GIF (MC-105): offline, no live Mirth/OIE required.
# Render: make record-demo (scripts/record_demo.sh generates a temp tape at runtime)

Output "docs/assets/mirthcraft-demo.gif"
Set Shell "bash"
Set FontSize 15
Set Width 1100
Set Height 620
Set Theme "Catppuccin Mocha"
Set TypingSpeed 1ms
Set Framerate 12
TEMPLATE

cat >"$TAPE" <<EOF
Output "$OUT"
Set Shell "bash"
Set FontSize 15
Set Width 1100
Set Height 620
Set Theme "Catppuccin Mocha"
Set TypingSpeed 1ms
Set Framerate 12
Set PlaybackSpeed 1.0

Type "./run.sh"
Enter
Sleep 28s
EOF

echo "record-demo: rendering $OUT"
cd "$WORK_DIR"
env -u MIRTHCRAFT_VERIFY_SSL -u MIRTHCRAFT_TARGET -u MIRTHCRAFT_PASSWORD_FILE \
  -u MIRTHCRAFT_WORKSPACE -u MIRTHCRAFT_ENV \
  PATH="$TOOLS:$ROOT/.venv/bin:$PATH" \
  "$TOOLS/vhs" "$TAPE"

if [[ ! -f "$OUT" ]]; then
  echo "record-demo: GIF not created at $OUT" >&2
  exit 1
fi

bytes="$(wc -c <"$OUT" | tr -d ' ')"
if [[ "$bytes" -lt 50000 ]]; then
  echo "record-demo: GIF looks too small ($bytes bytes); capture may be incomplete" >&2
  exit 1
fi
echo "record-demo: ok ($bytes bytes) → $OUT"
