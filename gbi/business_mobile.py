"""Private dashboard forms for explicitly operator-recorded business data.
No network, inference, or external authorization.
"""
import json
import secrets
from html import escape
import business
import business_bridge

def esc(v): return escape(str(v),quote=True)
def hidden(name,value):return '<input type="hidden" name="'+esc(name)+'" value="'+esc(value)+'">'
def field(name,title,options=None,kind='text',maxlen=300):
    if options:
        control='<select name="'+name+'">'+''.join('<option value="'+esc(x)+'">'+esc(x)+'</option>' for x in options)+'</select>'
    elif kind=='textarea':
        control='<textarea name="'+name+'" maxlength="'+str(maxlen)+'" required></textarea>'
    else:
        control='<input type="'+kind+'" name="'+name+'" maxlength="'+str(maxlen)+'" required>'
    return '<label>'+esc(title)+control+'</label>'
FIELDS={
    'project':[('name','事業名'),('state','状態',sorted(business.STATES['project'])),('goal','目標')],
    'lead':[('project','事業ID'),('label','営業候補（匿名ID推奨）'),('state','状態',sorted(business.STATES['lead']))],
    'work':[('project','事業ID'),('title','作業名'),('state','状態',sorted(business.STATES['work'])),('due','期限',None,'date'),('role','担当',sorted(business.ROLES))],
    'money':[('project','事業ID'),('category','記録区分',sorted(business.MONEY)),('yen','金額（円）',None,'number'),('date','日付',None,'date')],
    'proposal':[('project','事業ID'),('title','提案名'),('body','内部助言の依頼',None,'textarea',600),('route','AI構成',sorted(business.ROUTES))],
}
TITLES={'project':'事業','lead':'営業候補','work':'作業','money':'金額記録','proposal':'内部提案'}

def form(token,action):
    return '<form method="post" action="/">'+hidden('csrf',token)+hidden('action',action)
def panel(db,token):
    parts=['<section><h2>事業記録・内部レビュー</h2><p>事実を確認してから入力。個人情報・秘密は登録しない。記録・内部助言のみで外部の実行は許可しません。</p>']
    for kind,fields in FIELDS.items():
        parts.append('<details><summary>'+TITLES[kind]+'の登録・確認</summary>')
        for row in business.current(db,kind)[-30:]:
            parts.append('<p>ID: '+esc(row['entity_id'])+' / 版: '+str(row['revision'])+'｜'+esc(json.dumps(row['payload'],ensure_ascii=False))+'</p>')
            if kind=='proposal':
                decision=business.latest(db,'decision',row['entity_id'])
                if not decision:
                    parts.append(form(token,'biz_review')+hidden('entity',row['entity_id'])+hidden('digest',row['event_hash'])+
                        '<button name="decision" value="accept_advice">内部助言として採用</button><button name="decision" value="reject_advice">却下</button></form>')
                elif json.loads(decision['payload'])['decision']=='accept_advice':
                    parts.append('<p>採用済み（外部許可なし）</p>'+form(token,'biz_queue')+hidden('entity',row['entity_id'])+
                        hidden('digest',row['event_hash'])+'<button>AIタスクに登録（実行なし）</button></form>')
                else: parts.append('<p>却下済み</p>')
        parts.append(form(token,'biz_append')+hidden('kind',kind)+hidden('event',secrets.token_hex(16))+
            field('entity','記録ID（英数字・ハイフン）',maxlen=40)+
            '<label>現在の版（新規は0）<input type="number" name="revision" value="0" min="0" required></label>'+
            ''.join(field(*f) for f in fields)+field('source','出典・確認根拠',maxlen=300)+
            '<button>記録を保存（外部操作なし）</button></form></details>')
    return ''.join(parts)+'</section>'

def handle(db,biz,action,get):
    business.verify(biz)
    if action=='biz_append':
        kind=get('kind')
        if kind not in FIELDS: raise ValueError('Unsupported kind')
        payload={f[0]:get(f[0]) for f in FIELDS[kind]}
        if kind=='money': payload['yen']=int(payload['yen'])
        if kind=='proposal' and len(payload['body'])>600: raise ValueError('proposal exceeds queue limit')
        business.append(biz,get('event'),kind,get('entity'),int(get('revision')),payload,get('source'))
    elif action=='biz_review':
        entity=get('entity'); digest=get('digest')
        business.append(biz,'review-'+digest[:40],'decision',entity,0,
            {'proposal':entity,'digest':digest,'decision':get('decision')},'private dashboard operator review; identity not independently verified')
    elif action=='biz_queue':
        proposal=business.latest(biz,'proposal',get('entity'))
        if not proposal or proposal['event_hash']!=get('digest'): raise ValueError('proposal changed')
        business_bridge.enqueue(db,biz,get('entity'))
    else: raise ValueError('Unknown action')
