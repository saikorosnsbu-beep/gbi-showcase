"""Short-lived, loopback-only GBI task dashboard. Private forwarding only."""
import argparse
import hmac
import secrets
import time
from html import escape
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlsplit
import office
import scheduler
import business
import business_mobile

STATES={'awaiting_manual':'Gemini回答待ち','queued':'待機','running':'実行中','review_required':'要レビュー','closed':'確認済','failed':'失敗','cancelled':'取消済'}
ACTIONS={'retry':(('failed',),'queued','再試行を登録'),'cancel':(('queued','failed','awaiting_manual'),'cancelled','取り消す'),'accept_advice':(('review_required',),'closed','助言を採用（外部実行なし）'),'reject_advice':(('review_required',),'closed','助言を却下')}

def esc(v): return escape(str(v or ''),quote=True)

def page(db, token, selected=None, business_panel=""):
    counts=''.join('<span class="pill">'+esc(STATES.get(r[0],r[0]))+' '+str(r[1])+'</span>' for r in db.execute('SELECT state,count(*) FROM task GROUP BY state'))
    daily=scheduler.report(db)
    counts+='<p>JST '+esc(daily['day_jst'])+'｜本日の自動実行枠：'+('使用済' if daily['dispatch'] else '未予約')+' / 1件</p><p>レビュー待ち：'+str(daily['states'].get('review_required',0))+'件｜外部実行許可：なし</p>'
    sync_exists=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='drive_sync'").fetchone()
    sources=db.execute('SELECT count(*) FROM drive_sync').fetchone()[0] if sync_exists else 0
    hidden='<input type="hidden" name="csrf" value="'+esc(token)+'">'
    tasks=''.join('<article><a href="/?task='+str(r['id'])+'">#'+str(r['id'])+' '+esc(r['project'])+'</a> <span class="pill">'+esc(STATES.get(r['state'],r['state']))+'</span><p>'+esc(r['body'][:120])+'</p></article>' for r in db.execute('SELECT * FROM task ORDER BY id DESC LIMIT 50'))
    detail=''
    if selected is not None:
        r=office.lookup(db,selected)
        detail='<article><h2>タスク #'+str(selected)+'</h2><p>'+esc(r['body'])+'</p><pre>'+esc(r['result'] or r['error'] or '結果なし')+'</pre>'
        if r['route']=='manual' and r['state']=='awaiting_manual':
            detail+='<h3>Geminiへ送るプロンプト</h3><p>秘密・個人情報が含まれないことを確認し、以下をコピーしてGeminiへ送信。</p><textarea readonly>'+esc(office.manual_prompt(db,selected))+'</textarea>'
            detail+='<form method="post" action="/">'+hidden+'<input type="hidden" name="id" value="'+str(selected)+'"><input type="hidden" name="action" value="manual_submit"><label>Geminiの回答（未検証・1800文字以内）<textarea name="answer" maxlength="1800" required></textarea></label><button>回答を登録（AI実行なし）</button></form>'
        if r['route']=='manual' and r['state']!='awaiting_manual':
            stored=db.execute('SELECT answer FROM manual_research WHERE task_id=?',(selected,)).fetchone()
            if stored: detail+='<h3>手動Gemini回答（未検証）</h3><pre>'+esc(stored[0])+'</pre>'
        decision=db.execute('SELECT decision FROM review WHERE task_id=? AND attempt=?',(selected,r['attempt'])).fetchone()
        if decision: detail+='<p>レビュー結果：'+esc({'accept_advice':'採用','reject_advice':'却下'}[decision[0]])+'</p>'
        for action,(allowed,state,label) in ACTIONS.items():
            if r['state'] in allowed:
                detail+='<form method="post" action="/">'+hidden+'<input type="hidden" name="id" value="'+str(selected)+'"><button name="action" value="'+action+'">'+label+'</button></form>'
        detail+='</article>'
    return '''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>GBI Office</title><style>
*{box-sizing:border-box}body{background:#101827;color:#e9edf4;font:16px system-ui;margin:0}main{max-width:760px;margin:auto;padding:18px}article,section{background:#1e293b;border:1px solid #34445a;border-radius:14px;padding:16px;margin:12px 0}h1{font-size:28px}h2{font-size:19px}a{color:#93c5fd}label{display:block;margin:10px 0}input,textarea,select,button{font:inherit;width:100%;padding:12px;border-radius:8px;border:1px solid #607088;background:#111827;color:#fff}button{background:#2563eb;border:0;margin-top:10px;font-weight:600}textarea{min-height:110px}pre,p{white-space:pre-wrap;overflow-wrap:anywhere}pre{font:inherit} .pill{display:inline-block;padding:5px 9px;background:#334155;border-radius:20px;margin:3px}small{color:#cbd5e1}</style><main><small>GLOBAL BUSINESS INTELLIGENCE</small><h1>GBI Office</h1><p>登録・確認・レビュー専用。外部送信・購入・AI実行は行いません。</p><section><h2>稼働状況</h2>'''+counts+'<p>Drive取込済み資料：'+str(sources)+'''件（履歴）</p></section>'''+business_panel+detail+'''<section><h2>新規タスク</h2><form method="post" action="/">'''+hidden+'''<input type="hidden" name="action" value="add"><label>案件ID（英数字）<input name="project" maxlength="40" required></label><label>依頼内容<textarea name="body" maxlength="600" required></textarea></label><label>優先度（1〜9）<input type="number" name="priority" min="1" max="9" value="5" required></label><label>AI構成<select name="route"><option value="qwen">Qwen + Claude + Codex</option><option value="manual">手動Gemini → Claude + Codex</option><option value="two">Claude + Codex</option><option value="gemini">Gemini + Claude + Codex</option></select></label><label>討議回数<select name="rounds"><option value="1">1回</option><option value="2">2回</option></select></label><button>タスクを登録</button></form></section><h2>最近のタスク（最大50件）</h2>'''+(tasks or '<p>なし</p>')+'</main></html>'

class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)
    def log_message(self,*args): pass
    def respond(self, status, body, location=None):
        data=body.encode()
        self.send_response(status)
        self.send_header('Content-Type','text/html; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'")
        if location: self.send_header('Location',location)
        self.end_headers(); self.wfile.write(data)
    def do_GET(self):
        try:
            u=urlsplit(self.path)
            if u.path!='/': return self.respond(404,'Not found')
            q=parse_qs(u.query)
            selected=int(q['task'][0]) if 'task' in q else None
            with office.opened(self.server.root) as db:
                with business.opened(self.server.root / "business.sqlite3") as biz:
                    business.verify(biz)
                    panel=business.render_panel(biz)+business_mobile.panel(biz,self.server.csrf)
                body=page(db,self.server.csrf,selected,panel)
            self.respond(200,body)
        except (ValueError,KeyError,business.sqlite3.Error,OSError): self.respond(400,'タスク不明または実行中。後で再読込してください。')
    def do_POST(self):
        try:
            if self.path!='/' or self.headers.get_content_type()!='application/x-www-form-urlencoded': return self.respond(400,'Invalid request')
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=24576: return self.respond(400,'Invalid size')
            f=parse_qs(self.rfile.read(n).decode(),max_num_fields=20)
            get=lambda k:f[k][0]
            if not hmac.compare_digest(get('csrf'),self.server.csrf): return self.respond(403,'Invalid token')
            action=get('action')
            with office.opened(self.server.root) as db:
                if action=='add': office.add(db,get('project'),get('body'),int(get('priority')),get('route'),int(get('rounds')))
                elif action in ('biz_append','biz_review','biz_queue'):
                    with business.opened(self.server.root/"business.sqlite3") as biz:
                        business_mobile.handle(db,biz,action,get)
                elif action=='manual_submit': office.submit_manual(db,int(get('id')),get('answer'))
                elif action in ('accept_advice','reject_advice'): scheduler.decide(db,int(get('id')),action)
                elif action in ACTIONS:
                    allowed,state,label=ACTIONS[action]
                    office.transition(db,int(get('id')),allowed,state,'dashboard review; no external authorization')
                else: raise ValueError('invalid action')
            self.respond(303,'OK','/')
        except (ValueError,KeyError,UnicodeError,business.sqlite3.Error,OSError): self.respond(400,'登録不可。入力または現在の状態を確認してください。')

def server(root=office.ROOT,port=8765):
    s=HTTPServer(('127.0.0.1',port),Handler)
    s.root=root; s.csrf=secrets.token_urlsafe(32); s.timeout=1
    return s

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port',type=int,default=8765)
    p.add_argument('--minutes',type=int,choices=range(1,16),default=15)
    a=p.parse_args()
    with server(port=a.port) as s:
        print('GBI dashboard: private forwarding only; auto-stop in',a.minutes,'minutes',flush=True)
        deadline=time.monotonic()+60*a.minutes
        while time.monotonic()<deadline: s.handle_request()

