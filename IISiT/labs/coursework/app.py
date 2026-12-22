import argparse
import json
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from engine import load, infer
from modules import weighted, fuzzy, semantic
from modules.dialogue.app import Dialogue

ROOT = Path(__file__).resolve().parent
KB = load()
GRAPH = weighted.read_json(ROOT/'modules/graph.json')
WEIGHT_SCENARIOS = weighted.read_json(ROOT/'modules/scenarios.json')
FUZZY = fuzzy.load_model(ROOT/'modules/model.json')
SEM = semantic.SemanticNetwork(json.loads((ROOT/'modules/network.json').read_text(encoding='utf-8')))


def dispatch(path, body):
    if not isinstance(body, dict):
        raise ValueError('Ожидается объект JSON')
    if path == '/api/infer':
        return infer(KB, body['answers'])
    if path == '/api/weighted':
        q = weighted.evaluate(GRAPH, body['inputs'])
        return {'values':q,'ranking':weighted.ranking(GRAPH,q),'leaders':weighted.leaders(GRAPH,q)}
    if path == '/api/fuzzy':
        return fuzzy.infer(FUZZY,body['x'],body['y'])
    if path == '/api/semantic':
        result = SEM.query(body)
        return {'result':result,'description':SEM.describe(result,body['kind'])}
    if path == '/api/chat':
        messages = body['messages']
        if not isinstance(messages,list) or len(messages)>100 or any(not isinstance(x,str) or len(x)>1000 for x in messages):
            raise ValueError('Допустимо до 100 реплик длиной до 1000 символов')
        c = Dialogue()
        history = [{'role':'assistant','text':c.greeting()}]
        for msg in messages:
            history.extend([{'role':'user','text':msg},{'role':'assistant','text':c.respond(msg)}])
        return {'history':history,'facts':c.facts,'pending':c.pending}
    raise ValueError('Неизвестная операция')


class Handler(BaseHTTPRequestHandler):
    def send(self,status,data,mime='application/json; charset=utf-8'):
        if isinstance(data,dict):
            data = json.dumps(data,ensure_ascii=False,allow_nan=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'self'; style-src 'self'; script-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        p=urlsplit(self.path).path
        files={'/':('index.html','text/html; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8'),'/app.js':('app.js','application/javascript; charset=utf-8')}
        if p in files:
            f,m=files[p]; self.send(200,(ROOT/'web'/f).read_bytes(),m)
        elif p=='/api/model':
            self.send(200,{'knowledge':KB,'weighted':GRAPH,'scenarios':WEIGHT_SCENARIOS,'semantic':SEM.data,'fuzzy':FUZZY})
        else: self.send(404,{'error':'Ресурс не найден'})
    def do_POST(self):
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0 < length <= 256000: raise ValueError('Недопустимый размер запроса')
            body=json.loads(self.rfile.read(length),parse_constant=lambda s: (_ for _ in ()).throw(ValueError('Неконечное число')))
            result=dispatch(urlsplit(self.path).path,body)
            self.send(200,result)
        except (ValueError,KeyError,TypeError,AttributeError) as exc:
            self.send(400,{'error':str(exc)})


def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=8080);a=p.parse_args()
    server=ThreadingHTTPServer(('127.0.0.1',a.port),Handler)
    print(f'JARV Expert: http://127.0.0.1:{a.port}',flush=True)
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
if __name__=='__main__': main()
