#!/usr/bin/env bash
# Recreate the PokeLDN setup in the home folder (no root, no system files changed).
#   ./install.sh              clone upstream at the tested commit and install everything
#   ./install.sh --offline-source   use the bundled source copy instead of GitHub
set -euo pipefail
COMMIT=dcdcfe2ce8dd4ba0edf41d63ed1c0b1317b3f4b8
UV=0.14.0 PY=3.13.18 DOTNET=10.0.405
here=$(dirname "$(readlink -f "$0")")
P=$HOME/pokeldn T=$HOME/.local/share/pokeldn-toolchain
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
say() { echo "[install] $*"; }

if [[ -e $P ]]; then say "$P exists: keeping its source as it is"
elif [[ ${1:-} != --offline-source ]] && git clone -q https://github.com/Decryptu/pokeldn "$P" &&
     git -C "$P" checkout -q --detach "$COMMIT"; then say "cloned PokeLDN at ${COMMIT:0:8}"
else
    [[ ! -e $P ]] || { echo "$P was cloned but the tested commit is missing; remove it and use --offline-source" >&2; exit 1; }
    say "using the bundled source copy"; tar xJf "$here/upstream/pokeldn-${COMMIT:0:8}.tar.xz" -C "$HOME"
fi

mkdir -p "$T"/{bin,python,dotnet}
if [[ ! -x $T/bin/uv ]]; then
    F=uv-x86_64-unknown-linux-gnu.tar.gz; B=https://github.com/astral-sh/uv/releases/download/$UV
    (cd "$tmp" && curl -fsSLO "$B/$F" && curl -fsSLO "$B/$F.sha256" && sha256sum -c "$F.sha256" && tar xzf "$F" --strip-components=1)
    install -m755 "$tmp/uv" "$T/bin/uv"
fi
export UV_PYTHON_INSTALL_DIR=$T/python UV_CACHE_DIR=$tmp/uvcache
"$T/bin/uv" python install "$PY" --no-bin
[[ -x $P/.venv/bin/python ]] || "$T/bin/uv" venv -q --python "$PY" --managed-python --seed "$P/.venv"
(cd "$P" && .venv/bin/python -m pip install -q -r requirements.txt -r requirements-dev.txt -c "$here/constraints.txt")

export DOTNET_ROOT=$T/dotnet DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1
if [[ ! -x $T/dotnet/dotnet ]]; then
    curl -fsSL https://dot.net/v1/dotnet-install.sh -o "$tmp/dotnet-install.sh"
    bash "$tmp/dotnet-install.sh" --version "$DOTNET" --install-dir "$T/dotnet" --no-path >/dev/null
fi
(cd "$P" && "$T/dotnet/dotnet" build -c Release services/pkhex 2>&1 | tail -4)

mkdir -p "$P/steamos" "$HOME/PokemonTrades"/{Outgoing,Incoming,Backups,Logs} "$HOME/Desktop" "$HOME/.local/share/applications"
cp -p "$here"/steamos/* "$P/steamos/"
[[ -e $P/config/host.local.toml ]] || sed "s#@HOME@#$HOME#g" "$here/config/host.local.toml.in" >"$P/config/host.local.toml"
if [[ -d $P/.git ]]; then grep -qxF '/steamos/' "$P/.git/info/exclude" || echo '/steamos/' >>"$P/.git/info/exclude"; fi
for f in "$here"/desktop/*.in; do
    n=$(basename "$f" .in)
    sed "s#@HOME@#$HOME#g" "$f" | tee "$HOME/Desktop/$n" >"$HOME/.local/share/applications/$n"
    chmod +x "$HOME/Desktop/$n"
done
say "done. Next: $P/scripts/install_switch_keys.sh --source /path/to/your/prod.keys"
say "then check with: $here/selftest.py   and   $P/steamos/pokeldn-trade preflight"
