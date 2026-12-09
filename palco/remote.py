"""Controle remoto por navegador, Stream Deck (Companion) etc. Rede local, com PIN."""
import json
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

COMMANDS = ("next", "prev", "first", "last", "black", "freeze", "play", "stop", "timer", "reset")

PAGE = """<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Palco PDF NDI</title>
<style>
body{margin:0;padding:16px;background:#101215;color:#eee;font:18px system-ui}
button,input{font:inherit;border:0;border-radius:12px;padding:18px;background:#272b31;color:#eee}
.g{display:grid;grid-template-columns:1fr 1fr;gap:10px}.big{padding:40px;font-size:26px;background:#A81616}
#n{white-space:pre-wrap;margin:14px 0}#s{text-align:center;font-size:24px}
</style>
<div id="login"><p>Digite o PIN mostrado no Palco PDF NDI</p>
<input id="pin" inputmode="numeric" autocomplete="off"> <button onclick="save()">Entrar</button></div>
<div id="app" hidden><p id="s"></p><div class="g">
<button class="big" onclick="c('prev')">Anterior</button><button class="big" onclick="c('next')">Próximo</button>
<button onclick="c('black')">Tela preta</button><button onclick="c('freeze')">Congelar</button>
<button onclick="c('play')">Vídeo: tocar/pausar</button><button onclick="c('stop')">Vídeo: parar</button>
<button onclick="c('timer')">Cronômetro: iniciar/pausar</button><button onclick="c('reset')">Zerar</button>
</div><div id="n"></div></div>
<script>
let pin=location.hash.slice(1);
const $=i=>document.getElementById(i);
function save(){pin=$('pin').value.trim();poll()}
async function call(path,method){const r=await fetch(path,{method,headers:{'X-Pin':pin}});if(!r.ok)throw 0;return r.json()}
async function c(x){await call('/cmd/'+x,'POST');poll()}
async function poll(){if(!pin)return;try{const s=await call('/state','GET');
$('login').hidden=true;$('app').hidden=false;
$('s').textContent=s.slide+' / '+s.total+'  ·  '+s.elapsed+(s.black?'  ·  PRETO':'')+(s.frozen?'  ·  CONGELADO':'');
$('n').textContent=s.notes}catch(e){$('login').hidden=false;$('app').hidden=true;pin=''}}
setInterval(poll,1000);poll();
</script></html>"""


def local_ip():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # não envia nada; só escolhe a interface
            return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"


class Remote:
    def __init__(self, on_command, get_state, port=8765, host="0.0.0.0"):
        self.pin = f"{secrets.randbelow(10**6):06d}"
        self.failures = {}  # ip -> (erros, bloqueado_até)
        remote = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, code, body, kind="application/json"):
                data = body.encode() if isinstance(body, str) else json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", f"{kind}; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(data)

            def authorized(self, query):
                ip = self.client_address[0]
                count, until = remote.failures.get(ip, (0, 0))
                if time.monotonic() < until:
                    return False
                given = self.headers.get("X-Pin") or query.get("pin", [""])[0]
                if secrets.compare_digest(given.encode(), remote.pin.encode()):
                    remote.failures.pop(ip, None)
                    return True
                count += 1
                remote.failures[ip] = (0, time.monotonic() + 60) if count >= 8 else (count, 0)
                return False

            def handle_any(self):
                url = urlsplit(self.path)
                if url.path == "/":
                    return self.reply(200, PAGE, "text/html")
                if not self.authorized(parse_qs(url.query)):
                    return self.reply(403, {"erro": "PIN inválido"})
                if url.path == "/state":
                    return self.reply(200, get_state())
                command = url.path.removeprefix("/cmd/")
                if url.path.startswith("/cmd/") and command in COMMANDS:
                    on_command(command)
                    return self.reply(200, {"ok": True})
                self.reply(404, {"erro": "não encontrado"})

            do_GET = do_POST = handle_any  # GET facilita Stream Deck/Companion

        self.server = ThreadingHTTPServer((host, port), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self):
        return f"http://{local_ip()}:{self.port}/"

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
