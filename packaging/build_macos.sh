#!/bin/bash
# Gera dist/PalcoPDF-<arquitetura>.dmg. Requer Python 3.12+.
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pyinstaller
python packaging/make_icon.py
pyinstaller --noconfirm packaging/palco.spec
"dist/Palco PDF NDI.app/Contents/MacOS/PalcoPDF" --selftest
rm -rf dist/dmg && mkdir dist/dmg
cp -R "dist/Palco PDF NDI.app" dist/dmg/
cp packaging/EULA.txt packaging/LICENCAS.txt dist/dmg/
ln -s /Applications dist/dmg/Applications
hdiutil create -volname "Palco PDF NDI" -srcfolder dist/dmg -ov -format UDZO "dist/PalcoPDF-$(uname -m).dmg"
