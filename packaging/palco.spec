# PyInstaller: pyinstaller packaging/palco.spec
import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

root = Path(SPECPATH).parent
datas, binaries, hidden = [], [], []
for package in ("cyndilib", "pypdfium2", "pypdfium2_raw", "pptx"):
    d, b, h = collect_all(package)
    datas += d; binaries += b; hidden += h
# Filtros NDI que o app não usa
unused = ("DirectShow", "UWP", "ndi-discovery-server", "ndi-benchmark", "ndi-record")
datas = [x for x in datas if not any(u in x[0] for u in unused)]
binaries = [x for x in binaries if not any(u in x[0] for u in unused)]
datas += [(str(root / "palco" / "assets"), "palco/assets")]
datas += [(str(root / "packaging" / "LICENCAS.txt"), "."), (str(root / "packaging" / "EULA.txt"), ".")]

mac = sys.platform == "darwin"
icon = str(root / "packaging" / ("icon.icns" if mac else "icon.ico"))
a = Analysis([str(root / "main.py")], pathex=[str(root)], datas=datas, binaries=binaries,
             hiddenimports=hidden)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="PalcoPDF", console=False, icon=icon)
coll = COLLECT(exe, a.binaries, a.datas, name="PalcoPDF")
if mac:
    app = BUNDLE(coll, name="Palco PDF NDI.app", icon=icon, bundle_identifier="br.palcopdf.app",
                 info_plist={
                     "NSHighResolutionCapable": True,
                     "NSLocalNetworkUsageDescription":
                         "Necessário para enviar vídeo NDI e receber o controle remoto.",
                     "NSBonjourServices": ["_ndi._tcp"],
                 })
