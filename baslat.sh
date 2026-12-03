#!/bin/sh
# Uygulamayı kurar ve demo veriyle açar (macOS / Linux). İlk çalıştırma birkaç dakika sürer.
cd "$(dirname "$0")" || exit 1
PORT="${EGZERSIZ_PORT:-8501}"

PYTHON=""
for aday in python3.10 /opt/homebrew/bin/python3.10 /usr/local/bin/python3.10; do
    if command -v "$aday" >/dev/null 2>&1; then PYTHON="$aday"; break; fi
done
if [ -z "$PYTHON" ]; then
    echo "Python 3.10 bulunamadı."
    echo "macOS: brew install python@3.10"
    echo "Linux: sudo apt install python3.10 python3.10-venv"
    exit 1
fi

if [ ! -x .venv/bin/python ]; then
    echo "Sanal ortam oluşturuluyor..."
    "$PYTHON" -m venv .venv || exit 1
fi
if ! .venv/bin/python -c 'import sys; sys.exit(sys.version_info[:2] != (3, 10))'; then
    echo ".venv klasörü Python 3.10 ile kurulmamış. Klasörü silip yeniden çalıştırın."
    exit 1
fi
if ! cmp -s requirements.txt .venv/.kurulu; then
    echo "Paketler kuruluyor (birkaç dakika sürebilir)..."
    .venv/bin/python -m pip install --only-binary :all: -r requirements.txt || exit 1
    cp requirements.txt .venv/.kurulu
fi
.venv/bin/python -c "from egzersiz import model_indir; model_indir()" || exit 1
[ -d demo_calisma ] || cp -R demo_veri demo_calisma

export EGZERSIZ_VERI=demo_calisma FIZYOTERAPIST_KODU=demo
if [ "${EGZERSIZ_TARAYICI:-1}" = "1" ]; then
    ( sleep 4; if command -v open >/dev/null 2>&1; then open "http://localhost:$PORT"; else xdg-open "http://localhost:$PORT"; fi ) >/dev/null 2>&1 &
fi
echo "Uygulama açılıyor: http://localhost:$PORT  (kapatmak için bu pencerede Ctrl+C)"
exec .venv/bin/python -m streamlit run app.py --server.port "$PORT" --server.address localhost --server.headless true
