#!/bin/sh
set -eu
umask 077
cd "$(dirname "$0")"
target="$HOME/.local/share/cyberlib"
bin="$HOME/.local/bin/cyberlib"
if [ -e "$bin" ] || [ -L "$bin" ]; then
    if ! grep -q '^# CyberLib user launcher$' "$bin"; then
        echo "Existing launcher: $bin. Installation cancelled." >&2
        exit 1
    fi
fi
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else "Python 3.10+ required")'
mkdir -p "$target" "$HOME/.local/bin"
python3 -m venv "$target/venv"
"$target/venv/bin/python" -m pip install --disable-pip-version-check 'textual==8.2.8'
for file in cyberlib.py study.py yangila.py lugat.txt; do
    install -m 600 "$file" "$target/$file"
done
cat > "$bin" <<'EOF'
#!/bin/sh
# CyberLib user launcher
dir="$HOME/.local/share/cyberlib"
exec "$dir/venv/bin/python" "$dir/cyberlib.py" "$@"
EOF
chmod 700 "$bin"
echo "CyberLib: $bin"
