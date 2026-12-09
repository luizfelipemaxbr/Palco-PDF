@echo off
rem Gera dist\PalcoPDF-x.y.z-instalador.exe. Requer Python 3.12+ e Inno Setup 6.
cd /d "%~dp0\.."
python -m venv .venv || goto :erro
call .venv\Scripts\activate.bat
python -m pip install -r requirements.txt pyinstaller || goto :erro
python packaging\make_icon.py || goto :erro
pyinstaller --noconfirm packaging\palco.spec || goto :erro
start /wait "" dist\PalcoPDF\PalcoPDF.exe --selftest || goto :erro
"%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" packaging\windows.iss || goto :erro
echo Instalador pronto na pasta dist
pause
exit /b 0
:erro
echo Falhou. Veja a mensagem acima.
pause
exit /b 1
