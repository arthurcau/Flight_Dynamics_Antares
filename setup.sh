#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
if [ ! -x .venv/bin/python ]; then
    python3 -m venv .venv
fi
.venv/bin/python -m pip install --require-hashes -r requirements.lock
echo "Pronto. Execute: .venv/bin/python Projetos/simular.py --help"
