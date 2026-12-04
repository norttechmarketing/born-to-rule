import json, sqlite3, time, secrets, math, pathlib, threading
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
root=pathlib.Path(__file__).parent
db=sqlite3.connect(root/'reino.sqlite',check_same_thread=False)
db.execute('create table if not exists heroes(token text primary key,name text unique,x int,y int,seen real,free int,vip int,mission int,pending int)')
db.execute('create table if not exists messages(name text,msg text,t real)')
lock=threading.Lock()
places=[(3,3),(14,3),(14,10),(3,10)]
class Game(BaseHTTPRequestHandler):
 def send(self,data,status=200,cookie=None):
  self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store')
  if cookie:self.send_header('Set-Cookie','realm='+cookie+'; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000')
  self.end_headers();self.wfile.write(json.dumps(data).encode())
 def do_GET(self):
  if self.path=='/auren.webp':
   self.send_response(200);self.send_header('Content-Type','image/webp');self.end_headers();self.wfile.write((root/'auren.webp').read_bytes());return
  if self.path=='/':
   self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write((root/'index.html').read_bytes());return
  with lock:
   now=time.time();online=db.execute('select name,x,y from heroes where seen>?',(now-15,)).fetchall()
   if self.path=='/status':return self.send(len(online))
   h=self.hero()
   if not h:return self.send({},401)
   if self.path!='/world':return self.send({},404)
   with db:db.execute('update heroes set seen=? where token=?',(now,h[0]))
   self.send(dict(name=h[1],x=h[2],y=h[3],free=h[5],vip=h[6],mission=h[7],pending=h[8],players=online,chat=db.execute('select name,msg from messages order by rowid desc limit 12').fetchall()))
 def hero(self):
  token=self.headers.get('Cookie','').split('realm=')[-1].split(';')[0]
  return db.execute('select * from heroes where token=?',(token,)).fetchone()
 def do_POST(self):
  try:
   if self.headers.get('Content-Type')!='application/json':return self.send({},415)
   size=int(self.headers.get('Content-Length',0));assert 0<size<2048
   b=json.loads(self.rfile.read(size));now=time.time()
   with lock,db:
    h=self.hero()
    if self.path=='/join':
     if h:return self.send(True)
     n=b['name'].strip();assert 2<=len(n)<=20 and all(c.isalnum() or c==' ' for c in n)
     token=secrets.token_hex(32);db.execute('insert into heroes values(?,?,?,?,?,?,?,?,?)',(token,n,8,7,now,20000,120,0,0));return self.send(True,cookie=token)
    if not h:return self.send({},401)
    if self.path=='/move':
     dx,dy=b['step'];assert abs(dx)+abs(dy)==1 and type(dx)==type(dy)==int
     db.execute('update heroes set x=?,y=? where token=?',(max(0,min(17,h[2]+dx)),max(0,min(13,h[3]+dy)),h[0]))
    elif self.path=='/mission':
     target=places[h[7]%4];assert b['index']==h[7] and math.dist(h[2:4],target)<=1.5
     premium=b['mode']=='vip';assert (h[6]>=20 if premium else h[5]>=2000)
     db.execute('update heroes set free=free-?,vip=vip-?,pending=pending+?,mission=mission+1 where token=?',(0 if premium else 2000,20 if premium else 0,100 if premium else 0,h[0]))
    elif self.path=='/chat':
     msg=b['text'].strip();assert 0<len(msg)<=160 and not db.execute('select 1 from messages where name=? and t>?',(h[1],now-2)).fetchone();db.execute('insert into messages values(?,?,?)',(h[1],msg,now))
    else:return self.send({},404)
   self.send(True)
  except (AssertionError,KeyError,TypeError,ValueError,sqlite3.IntegrityError):self.send({'error':'Confira o nome, o destino, o saldo ou aguarde para tentar novamente.'},400)
if __name__=='__main__':ThreadingHTTPServer(('0.0.0.0',8080),Game).serve_forever()
