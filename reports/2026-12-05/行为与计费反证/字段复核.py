"""从保存的请求与响应验证传输等价、输出字段、双通道交付以及原始 HTTP 正文字节。无需联网。"""
from pathlib import Path
import json,hashlib
from collections import defaultdict,Counter
D=Path(__file__).resolve().parent
def read(n):return [json.loads(s) for s in (D/(n+'.jsonl')).read_text().splitlines()]
def digest(v):return hashlib.sha256(v).hexdigest()
def parse(s):
 try:return json.loads(s)
 except (TypeError,ValueError):return None
def canonical(body):return json.dumps(body,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
def reversed_keys(o):
 if isinstance(o,dict):return {k:reversed_keys(o[k]) for k in reversed(o)}
 if isinstance(o,list):return [reversed_keys(i) for i in o]
 return o
def main():
 data=read('编码与行为回执')
 enc=[r for r in data if r['case'] in {'U1','U2','K1','K2','E1','E2'}]
 groups=defaultdict(list)
 for r in enc:
  wire=r['wire']
  # JSONL 存档按键排序。这里恢复当时构建测试请求所用的插入顺序，再校验实际发送字节的哈希。
  body=r['body']
  ordered={'model':body['model'],'messages':[{'role':m['role'],'content':m['content']} for m in body['messages']],'temperature':body['temperature'],'stream':body['stream'],'max_completion_tokens':body['max_completion_tokens']}
  v=reversed_keys(ordered) if wire=='reordered' else ordered
  raw=json.dumps(v,ensure_ascii=(wire=='escaped'),separators=(',',':')).encode()
  assert digest(raw)==r['wire_sha256'] and json.loads(raw)==r['body']
  assert digest(canonical(r['body']))==r['semantic_sha256']
  groups[r['group']].append(r)
 assert len(enc)==12 and len({r['semantic_sha256'] for r in enc})==1
 for g,rs in groups.items():assert len(rs)==6 and len({r['wire_sha256'] for r in rs})==3
 modes=defaultdict(dict)
 for r in read('盲回执单双流'):
  modes[(r['group'],r['pair'])][r['body']['stream']]=r
 pairs=[]
 for (g,p),pair in sorted(modes.items()):
  a,b=pair[False],pair[True]
  body=dict(a['body'],stream=True);assert body==b['body'] and a['expected']==b['expected']
  valid_a=parse(a.get('visible'))==a['expected'];valid_b=parse(b.get('visible'))==b['expected']
  pairs.append({'group':g,'pair':p,'nonstream_status':a.get('status'),'stream_status':b.get('status'),'nonstream_text':a.get('visible'),'stream_text':b.get('visible'),'nonstream_correct':valid_a,'stream_correct':valid_b,'input_N':a.get('usage',{}).get('prompt_tokens'),'input_S':b.get('usage',{}).get('prompt_tokens'),'output_N':a.get('usage',{}).get('completion_tokens'),'output_S':b.get('usage',{}).get('completion_tokens')})
 assert len(pairs)==6 and all(x['stream_correct'] for x in pairs)
 independent=read('独立原包回执');raw_n=0
 before=read('逐笔计量回执');matched={}
 for r in independent:
  if r['case']=='EXACT':
   ref=next(x for x in before if x['group']==r['group'] and x['case']=='业务复现1')
   assert r['wire_sha256']==ref['wire_sha256'];matched[r['group']]=r['wire_sha256']
  if 'packet' in r:
   raw=(D/r['packet']).read_bytes();j=json.loads(raw);assert digest(raw)==r.get('release_response_sha256', r['response_sha256'])
   assert j['choices'][0]['message']['content']==r['visible'];raw_n+=1
 strict=[{'group':r['group'],'schema':r['case'],'status':r.get('status'),'value':r.get('visible'),'refusal':r.get('refusal'),'finish':r.get('finish')} for r in data if r['case'] in ('SCHEMA','ENUM')]
 out={'equivalent_inputs':len(enc),'wire_encodings_per_group':3,'semantic_hash':enc[0]['semantic_sha256'],'visible_histogram':dict(Counter(r.get('visible') for r in enc)),'all_prompt_tokens':sorted({r['usage']['prompt_tokens'] for r in enc}),'pairs':pairs,'checked_complete_raw_bodies':raw_n,'identical_wire_cross_client':matched,'schema_controls':strict}
 (D/'字段复核.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
 print(f'等义请求 {len(enc)}；成对请求 {len(pairs)}；可比两侧均成功 {sum(x["nonstream_status"]==200 and x["stream_status"]==200 for x in pairs)}；HTTP原始正文 {raw_n}；异客户端同包 {len(matched)}')
if __name__=='__main__': main()

