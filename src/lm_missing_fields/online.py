"""Read only provider-owned, version-bound descriptions. No arbitrary URL fetches."""
import re, json, asyncio, time
from urllib.parse import urlsplit,parse_qs
import aiohttp
from .fields import obj, clean, Refuse

CV='https://civitai.red/api/v1'
HF='https://huggingface.co'
LIMIT=8*1024*1024
COOLDOWN={}

def positive(n):
    return str(n) if re.fullmatch('[1-9][0-9]{0,15}',str(n)) else ''

def refs(m):
    c=obj(m.get('civitai'))
    version=positive(c.get('id') or m.get('civitai_version_id') or m.get('modelVersionId'))
    model=positive(c.get('modelId') or obj(c.get('model')).get('id'))
    sha=str(m.get('sha256') or '').lower()
    if not re.fullmatch('[0-9a-f]{64}',sha) or len(set(sha))==1:sha=''
    repo=''
    for key in ('source_url','hf_url','civitai_url'):
        try:u=urlsplit(str(m.get(key) or ''))
        except ValueError:continue
        if u.scheme!='https':continue
        parts=u.path.strip('/').split('/')
        if u.hostname in ('huggingface.co','www.huggingface.co','hf.co') and len(parts)>=2:
            if all(re.fullmatch('[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,95}',p) and '..' not in p for p in parts[:2]) and parts[0] not in ('datasets','spaces','api'):
                repo=repo or '/'.join(parts[:2])
        elif u.hostname in ('civitai.com','civitai.red','www.civitai.com','www.civitai.red') and parts[0]=='models' and len(parts)>1:
            model=model or positive(parts[1])
            version=version or positive(parse_qs(u.query).get('modelVersionId',[''])[0])
    return version,model,sha,repo

def source(m):
    v,mid,sha,hf=refs(m)
    if hf and not v and not mid:return 'Hugging Face'
    return 'Civitai' if (v or sha) else ('Hugging Face' if hf else '')

async def read(settings,url):
    host=urlsplit(url).hostname
    if host not in ('civitai.red','huggingface.co'):raise Refuse('来源不支持')
    if COOLDOWN.get(host,0)>time.monotonic():raise Refuse('请求限流，稍后再试')
    key=settings.get('civitai_api_key' if host=='civitai.red' else 'huggingface_api_key')
    headers={'User-Agent':'LM-Fill/1.1.1','Accept':'application/json, text/plain'}
    if key and str(key).strip()!='your_civitai_api_key_here':
        headers['Authorization']='Bearer '+str(key).strip()
    opts={}
    if settings.get('proxy_enabled') and settings.get('proxy_host'):
        kind=str(settings.get('proxy_type') or 'http').lower()
        proxy=str(settings.get('proxy_host')).strip()
        port=str(settings.get('proxy_port') or '')
        if not re.fullmatch(r'[a-zA-Z0-9._-]+',proxy) or not port.isdigit():
            raise Refuse('代理地址格式不支持')
        user=str(settings.get('proxy_username') or '')
        pw=str(settings.get('proxy_password') or '')
        if kind in ('http','https'):
            opts['proxy']=kind+'://'+proxy+':'+port
            if user:opts['proxy_auth']=aiohttp.BasicAuth(user,pw)
        elif kind in ('socks5','socks4'):
            try:from aiohttp_socks import ProxyConnector, ProxyType
            except ImportError:raise Refuse('当前环境不支持 SOCKS 代理')
            opts['connector']=ProxyConnector(proxy_type=getattr(ProxyType,kind.upper()),host=proxy,port=int(port),username=user or None,password=pw or None)
        else:raise Refuse('代理类型不支持')
    async with aiohttp.ClientSession(trust_env=False,timeout=aiohttp.ClientTimeout(total=24,connect=9),connector=opts.pop('connector',None)) as client:
        async with client.get(url,headers=headers,allow_redirects=False,**opts) as r:
            if r.status==429:
                retry=r.headers.get('Retry-After','60')
                COOLDOWN[host]=time.monotonic()+(max(30,int(retry)) if retry.isdigit() else 60)
            if r.status!=200:
                raise Refuse('HTTP '+str(r.status)+('，请检查对应站点的令牌或权限' if r.status in (401,403) else ''))
            if 'html' in r.content_type:raise Refuse('站点返回登录页或验证页')
            buf=bytearray()
            async for piece in r.content.iter_chunked(65536):
                buf.extend(piece)
                if len(buf)>LIMIT:raise Refuse('说明响应过大')
            return buf.decode('utf-8-sig')

async def supplement(settings,m,fetch=read):
    v,mid,sha,hf=refs(m)
    site=source(m)
    parts=[]
    def add(label,s):
        if isinstance(s,str) and s.strip() and (t:=clean(s)):
            parts.append((label,t))
    try:
        if site=='Hugging Face':
            doc=await fetch(settings,HF+'/'+hf+'/raw/main/README.md')
            add('HF '+hf,doc)
        elif site:
            data=json.loads(await fetch(settings,CV+'/model-versions/'+(v if v else 'by-hash/'+sha)))
            vid=positive(data.get('id'))
            root=positive(data.get('modelId'))
            if not vid or (v and v!=vid) or (mid and root!=mid):
                raise Refuse('模型或版本 ID 不一致')
            hashes={str(obj(obj(x).get('hashes')).get('SHA256','')).lower() for x in data.get('files') or []}-{''}
            if sha and hashes and sha not in hashes:raise Refuse('文件哈希与版本不一致')
            add('Civitai 版本 '+vid,data.get('description'))
            words=data.get('trainedWords')
            if isinstance(words,list) and words and all(isinstance(x,str) and x.strip() for x in words):
                add('Civitai 版本 '+vid,'Trigger words: '+', '.join(words))
            general=obj(data.get('model')).get('description')
            if root and not general:
                base=json.loads(await fetch(settings,CV+'/models/'+root))
                if positive(base.get('id'))!=root:raise Refuse('模型 ID 不一致')
                general=base.get('description')
            add('Civitai 模型 '+root,general)
        else:raise Refuse('缺少版本 ID、有效哈希或 HF 仓库链接')
        return parts,site+(' 已读取' if parts else ' 没有可用说明')
    except Refuse as e:return parts,site+' · '+str(e)
    except asyncio.TimeoutError:return parts,site+' · 请求超时'
    except Exception as e:return parts,site+' · 读取失败 '+type(e).__name__
