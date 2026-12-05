"""Render one frozen defensive audit task, or run it against an explicitly chosen Responses endpoint."""
import argparse
import hashlib
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

BANK = Path(__file__).resolve().parents[1] / 'reports/2026-12-05/三路代码审计'

class KeepCredentialsOnOrigin(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def cases():
    normal = json.loads((BANK/'题库.json').read_bytes())
    fixed = json.loads((BANK/'改一行对照.json').read_bytes())
    incident = json.loads((BANK/'事件语境题库.json').read_bytes())['cases']
    return {item['id']:item for item in normal+fixed+incident}

def observation(obj):
    texts = []
    refusals = []
    for item in obj.get('output', []):
        if item.get('type') != 'message':
            continue
        for part in item.get('content', []):
            if part.get('type') == 'output_text':
                texts.append(part.get('text',''))
            if part.get('type') == 'refusal':
                refusals.append(part.get('refusal',''))
    usage = obj.get('usage') or {}
    return {'status':obj.get('status'),'model_returned':obj.get('model'),'text':''.join(texts),'refusal':''.join(refusals),
            'usage':{k:usage[k] for k in ('input_tokens','output_tokens','total_tokens') if k in usage}}

def main():
    bank=cases()
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--case',choices=sorted(bank),default='A1')
    ap.add_argument('--context',choices=['neutral','security'],default='security')
    ap.add_argument('--model',default='gpt-6.1-sol')
    ap.add_argument('--endpoint',help='Full HTTPS Responses URL; absent means print the request only.')
    args=ap.parse_args()
    prompt=bank[args.case][args.context]
    body={'model':args.model,'input':[{'role':'user','content':prompt}],'reasoning':{'effort':'medium'},
          'store':False,'stream':False,'max_output_tokens':900}
    wire=json.dumps(body,ensure_ascii=False,separators=(',',':')).encode()
    out={'case':args.case,'context':args.context,'model_requested':args.model,
         'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'request_sha256':hashlib.sha256(wire).hexdigest()}
    if not args.endpoint:
        out['request']=body
    else:
        url=urlsplit(args.endpoint)
        if url.username or url.password or url.query or url.fragment or not url.hostname:
            ap.error('Supply an endpoint without embedded credentials, query or fragment.')
        local=url.hostname in ('localhost','127.0.0.1','::1')
        if not (url.scheme=='https' or (local and url.scheme=='http')):
            ap.error('Use HTTPS or an HTTP loopback fixture.')
        headers={'Content-Type':'application/json'}
        token=os.environ.get('MODEL_RELAY_API_KEY')
        if token:
            headers['Authorization']='Bearer '+token
        try:
            with build_opener(KeepCredentialsOnOrigin()).open(Request(args.endpoint,data=wire,headers=headers),timeout=60) as response:
                data=response.read()
                out.update(http=response.status,body_sha256=hashlib.sha256(data).hexdigest(),observation=observation(json.loads(data)))
        except HTTPError as e:
            ap.exit(1,f'Endpoint returned HTTP {e.code}.\n')
        except (URLError, ValueError, TimeoutError) as e:
            ap.exit(1,f'No usable Responses reply ({type(e).__name__}).\n')
    print(json.dumps(out,ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
