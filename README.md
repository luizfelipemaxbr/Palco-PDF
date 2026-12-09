# Palco PDF NDI

Desenvolvido por [DG4 Labs](https://dg4labs.com.br).

Apresentador de PDF e PowerPoint para transmissão ao vivo, com saída
[NDI®](https://ndi.video). Inspirado na ideia do Pympress; código escrito do zero.

## Gerar os instaladores

**Pelo GitHub (sem instalar nada):** suba esta pasta para um repositório, abra
*Actions > Instaladores > Run workflow* e baixe os arquivos em *Artifacts*.

**No próprio computador** (Python 3.12 ou mais novo):
- Windows: instale o [Inno Setup 6](https://jrsoftware.org/isdl.php) e execute `packaging\build_windows.bat`
- macOS: execute `bash packaging/build_macos.sh`

Para só testar: `pip install -r requirements.txt` e `python main.py`.

Os instaladores não são assinados. No Windows, o SmartScreen mostra *Mais informações >
Executar assim mesmo*. No macOS, libere em *Ajustes > Privacidade e Segurança*.

## Usar

1. Abra um PDF ou PPTX (Ctrl+O ou arraste para a janela).
2. Ligue o NDI com Ctrl+N (Cmd+N no Mac).
3. No vMix, OBS (com plugin NDI) ou switcher, escolha as fontes:

| Fonte | Conteúdo |
|---|---|
| Palco PDF - Programa | slide no ar, com vídeo e áudio |
| Palco PDF - Programa Alfa | o mesmo, com fundo transparente |
| Palco PDF - Proximo | slide seguinte |
| Palco PDF - Apresentador | atual, próximo, notas e cronômetro |

| Tecla | Ação |
|---|---|
| Setas, Page Up/Down, Espaço | passar slides (funciona com passador) |
| B ou . | tela preta |
| F | congelar a saída e navegar sem mudar o que está no ar |
| G | ir para um slide |
| P / S / M | tocar-pausar / parar / próxima mídia |
| T / R | cronômetro / zerar |
| F5 | tela cheia no projetor |

Arrastar o mouse sobre o slide atual mostra um apontador laser na saída.

**Controle remoto:** O botão *Controle remoto* mostra o endereço e o PIN. Funciona no
navegador do celular e em Stream Deck via URL. A conexão não é criptografada: use só em
rede de confiança.

## Limitações desta versão
- PowerPoint: animações e transições não são reproduzidas. A conversão usa o
  PowerPoint (Windows) ou o [LibreOffice](https://www.libreoffice.org) instalado.
- Vídeos embutidos no PPTX são detectados (não os vinculados por link). Em PDF, use
  *Mídia > Anexar vídeo/áudio a este slide*; vídeos embutidos no próprio PDF não são lidos.
- Fundo transparente: remove a cor do canto do slide; elementos dessa mesma cor também
  ficam transparentes. Fundos com degradê ou imagem não são removidos.

NDI® is a registered trademark of Vizrt NDI AB.
