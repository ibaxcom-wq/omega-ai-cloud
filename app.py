import os, sqlite3, hmac, json, urllib.request, threading, time, uuid
from flask import Flask, request, jsonify, send_from_directory
app=Flask(__name__)
DB='omega.db'
def db():
 c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row;return c
with db() as c:
 c.executescript("CREATE TABLE IF NOT EXISTS bots(name TEXT PRIMARY KEY,role TEXT);CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,bot TEXT,task TEXT,status TEXT,result TEXT);INSERT OR IGNORE INTO bots VALUES('OMEGA','Türkçe yazılım asistanı');UPDATE jobs SET status='bekliyor' WHERE status='çalışıyor';")
@app.before_request
def auth():
 if request.path.startswith('/api/') and request.path!='/api/health':
  p=os.getenv('OMEGA_PASSWORD','')
  if not p or not hmac.compare_digest(request.headers.get('Authorization',''),'Bearer '+p):return jsonify(error='Şifre gerekli'),401
@app.get('/')
def home():return send_from_directory('.', 'index.html')
@app.get('/api/health')
def health():return jsonify(ok=True,model=bool(os.getenv('OMEGA_LLM_URL')),storage='temporary')
@app.get('/api/state')
def state():
 with db() as c:return jsonify(bots=[dict(r) for r in c.execute('SELECT * FROM bots')],jobs=[dict(r) for r in c.execute('SELECT * FROM jobs ORDER BY rowid DESC LIMIT 40')])
@app.post('/api/bot')
def bot():
 d=request.json
 with db() as c:c.execute('INSERT OR REPLACE INTO bots VALUES (?,?)',(str(d['name'])[:60],str(d['role'])[:500]))
 return jsonify(ok=True)
@app.post('/api/job')
def job():
 d=request.json
 with db() as c:c.execute('INSERT INTO jobs VALUES(?,?,?,?,?)',(uuid.uuid4().hex,str(d.get('bot','OMEGA'))[:60],str(d['task'])[:8000],'bekliyor',''))
 return jsonify(ok=True)
def answer(task,role):
 if task=='/kaynak':
  out=[]
  for url in ['https://render.com/pricing','https://supabase.com/pricing','https://developers.cloudflare.com/r2/pricing/','https://huggingface.co/pricing']:
   try:
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'OMEGA/1.0'}),timeout=10) as r:out.append(url+' — HTTP '+str(r.status))
   except Exception:out.append(url+' — erişilemedi')
  return '\n'.join(out)+'\nÜcretsiz kotalar ayrıca doğrulanmalıdır.'
 url=os.getenv('OMEGA_LLM_URL','')
 if not url:return 'Merhaba! OMEGA sunucusu çalışıyor. Üretken yapay zekâ modeli henüz bağlı değil; bu otomatik durum mesajıdır.'
 with db() as c:mem=[dict(r) for r in c.execute("SELECT task,result FROM jobs WHERE status='tamam' ORDER BY rowid DESC LIMIT 4")]
 data={'model':os.getenv('OMEGA_MODEL','Qwen/Qwen2.5-7B-Instruct'),'messages':[{'role':'system','content':'Türkçe cevap ver. Rol: '+role+' Geçmiş veri: '+json.dumps(mem,ensure_ascii=False)[:3000]},{'role':'user','content':task}],'max_tokens':1000}
 req=urllib.request.Request(url,data=json.dumps(data).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+os.getenv('OMEGA_LLM_KEY','')})
 with urllib.request.urlopen(req,timeout=90) as r:return json.load(r)['choices'][0]['message']['content']
def worker():
 while True:
  try:
   with db() as c:
    r=c.execute("SELECT * FROM jobs WHERE status='bekliyor' ORDER BY rowid LIMIT 1").fetchone()
    if r:c.execute("UPDATE jobs SET status='çalışıyor' WHERE id=?",(r['id'],))
   if not r:time.sleep(1);continue
   try:
    with db() as c:b=c.execute('SELECT role FROM bots WHERE name=?',(r['bot'],)).fetchone()
    result=answer(r['task'],b['role'] if b else 'Asistan');status='tamam'
   except Exception:result='Görev başarısız; model veya ağ bağlantısını kontrol edin.';status='hata'
   with db() as c:c.execute('UPDATE jobs SET status=?,result=? WHERE id=?',(status,result[:20000],r['id']))
  except Exception:time.sleep(3)
threading.Thread(target=worker,daemon=True).start()
