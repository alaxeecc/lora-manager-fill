"""Read only provider-owned, version-bound descriptions. No arbitrary URL fetches."""
import re, json, asyncio, time
from urllib.parse import urlsplit,parse_qs,urljoin
import aiohttp
from .fields import obj, clean, Refuse

CV='https://civitai.red/api/v1'
HF='https://huggingface.co'
LIMIT=8*1024*1024
COOLDOWN={}
CIVITAI_HOSTS={'civitai.com','www.civitai.com','civitai.red','www.civitai.red'}
CIVITAI_URL=re.compile(r"https://(?:www\.)?civitai\.(?:com|red)(?:/[^\s<>\"']*)?",re.I)
MATCH_RULE_VERSION='civitai-v3'
HF_HOSTS={'huggingface.co','www.huggingface.co','hf.co','www.hf.co'}


def _trusted_host(host, initial=False):
    host=(host or '').lower().rstrip('.')
    if host in CIVITAI_HOSTS or host in HF_HOSTS:
        return True
    # Hugging Face may redirect large README/raw responses to its signed CDN.
    # Keep this suffix check strict and never accept an arbitrary redirect host.
    return host.endswith('.huggingface.co') or host.endswith('.hf.co') or host.endswith('.xethub.hf.co')

def positive(n):
    value=str(n).strip()
    return value if re.fullmatch('[1-9][0-9]{0,15}',value) else ''


def _walk(value,key=''):
    if isinstance(value,dict):
        for k,v in value.items():
            name=str(k)
            yield name,v
            yield from _walk(v,name)
    elif isinstance(value,list):
        for v in value:
            yield key,v
            yield from _walk(v,key)
    elif isinstance(value,str) and len(value)<=1024*1024 and value.lstrip().startswith(('{','[')):
        # Some manager versions store a complete metadata object as a JSON string.
        try:nested=json.loads(value)
        except (TypeError,ValueError,RecursionError):return
        yield from _walk(nested,key)


def _civitai_candidates(value):
    raw=str(value or '').strip()
    if not raw:return
    yield raw
    for match in CIVITAI_URL.findall(raw):
        yield match.rstrip(".,;:!?)]}'，。；：！？）】")


def _civitai_ids(value):
    """Extract model/version IDs from supported Civitai page and API URLs."""
    for candidate in _civitai_candidates(value):
        try:u=urlsplit(candidate)
        except ValueError:continue
        if u.scheme!='https' or u.hostname not in CIVITAI_HOSTS:continue
        parts=[p for p in u.path.strip('/').split('/') if p]
        lower=[p.lower() for p in parts]
        model=version=''
        if len(parts)>=2 and lower[0]=='models':model=positive(parts[1])
        for i,p in enumerate(lower[:-1]):
            if p in ('model-versions','modelversion','versions'):
                version=positive(parts[i+1]);break
        query={str(k).lower():v for k,v in parse_qs(u.query).items()}
        for key in ('modelversionid','model_version_id','versionid','version_id'):
            if not version:version=positive(query.get(key,[''])[0])
        for key in ('modelid','model_id'):
            if not model:model=positive(query.get(key,[''])[0])
        if version or model:return version,model
    return '', ''


def _hf_repo(value):
    try:u=urlsplit(str(value).strip())
    except ValueError:return ''
    if u.scheme!='https' or u.hostname not in ('huggingface.co','www.huggingface.co','hf.co'):return ''
    parts=u.path.strip('/').split('/')
    if len(parts)>=2 and all(re.fullmatch('[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,95}',p) and '..' not in p for p in parts[:2]) and parts[0] not in ('datasets','spaces','api'):
        return '/'.join(parts[:2])
    return ''


def _first_id(containers,keys):
    for container in containers:
        if not isinstance(container,dict):continue
        values={str(k).lower():v for k,v in container.items()}
        for key in keys:
            value=positive(values.get(key.lower()))
            if value:return value
    return ''


def _metadata_obj(value):
    if isinstance(value,dict):return value
    if isinstance(value,str) and value.lstrip().startswith('{'):
        try:value=json.loads(value)
        except (TypeError,ValueError,RecursionError):return {}
    return value if isinstance(value,dict) else {}


def _field(container,key,default=None):
    if not isinstance(container,dict):return default
    if key in container:return container[key]
    wanted=key.lower()
    for name,value in container.items():
        if str(name).lower()==wanted:return value
    return default


def _valid_sha(value):
    value=str(value or '').lower()
    return value if re.fullmatch('[0-9a-f]{64}',value) and len(set(value))!=1 else ''


def refs(m):
    m=_metadata_obj(m)
    c=_metadata_obj(_field(m,'civitai'))
    cm=_metadata_obj(_field(c,'model'))
    cv=_metadata_obj(_field(c,'modelVersion')) or _metadata_obj(_field(c,'version'))
    top_model=_metadata_obj(_field(m,'model'))
    containers=(m,c,cm,cv,top_model,_metadata_obj(_field(m,'metadata')),_metadata_obj(_field(m,'user_metadata')))
    version=_first_id(containers,('modelVersionId','model_version_id','versionId','version_id','civitai_version_id','civitaiModelVersionId'))
    version=version or positive(_field(cv,'id')) or positive(_field(c,'id'))
    model=_first_id(containers,('modelId','model_id','civitai_model_id','civitaiModelId'))
    model=model or positive(_field(cm,'id'))
    sha='';repo='';civitai_urls=[]
    for key,value in _walk(m):
        if not isinstance(value,str):continue
        v,mid=_civitai_ids(value)
        if v or mid:
            priority=2 if 'civitai' in key.lower() else 1
            civitai_urls.append((bool(v),bool(mid),priority,v,mid))
        repo=repo or _hf_repo(value)
        if not sha and key.lower() in ('sha256','sha_256','file_sha256','hash_sha256'):
            sha=_valid_sha(value)
    if civitai_urls:
        _,_,_,url_version,url_model=max(civitai_urls)
        version=url_version or version
        model=url_model or model
    if not sha:
        for key,value in _walk(m):
            if key.lower() in ('sha256','sha_256','file_sha256','hash_sha256'):
                sha=_valid_sha(value)
                if sha:break
    return version,model,sha,repo

def source(m):
    v,mid,sha,hf=refs(m)
    if hf and not v and not mid:return 'Hugging Face'
    return 'Civitai' if (v or mid or sha) else ('Hugging Face' if hf else '')

async def read(settings,url):
    host=urlsplit(url).hostname
    if host not in ('civitai.red','huggingface.co'):raise Refuse('来源不支持')
    if COOLDOWN.get(host,0)>time.monotonic():raise Refuse('请求限流，稍后再试')
    key=settings.get('civitai_api_key' if host=='civitai.red' else 'huggingface_api_key')
    headers={'User-Agent':'LM-Fill/1.3.0','Accept':'application/json, text/plain'}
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
        current=url
        for hop in range(4):
            current_host=urlsplit(current).hostname
            if not _trusted_host(current_host):raise Refuse('来源重定向到不受支持的站点')
            # Never forward a site token to a different host, including a
            # signed Hugging Face CDN URL.
            request_headers=headers if hop==0 or current_host==host else {
                k:v for k,v in headers.items() if k.lower()!='authorization'}
            async with client.get(current,headers=request_headers,allow_redirects=False,**opts) as r:
                if r.status in (301,302,303,307,308):
                    target=urljoin(current,r.headers.get('Location',''))
                    target_host=urlsplit(target).hostname
                    if not target or not _trusted_host(target_host):
                        raise Refuse('来源重定向到不受支持的站点')
                    current=target
                    continue
                if r.status==429:
                    retry=r.headers.get('Retry-After','60')
                    COOLDOWN[host]=time.monotonic()+(max(30,int(retry)) if retry.isdigit() else 60)
                if r.status!=200:
                    raise Refuse('HTTP '+str(r.status)+('，请检查对应站点的令牌或权限' if r.status in (401,403) else ''))
                if 'html' in (r.content_type or ''):raise Refuse('站点返回登录页或验证页')
                buf=bytearray()
                async for piece in r.content.iter_chunked(65536):
                    buf.extend(piece)
                    if len(buf)>LIMIT:raise Refuse('说明响应过大')
                return buf.decode('utf-8-sig')
        raise Refuse('来源重定向次数过多')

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
            if not v and not sha:
                if not mid:raise Refuse('缺少 Civitai 模型 ID')
                base=json.loads(await fetch(settings,CV+'/models/'+mid))
                root=positive(base.get('id'))
                if root!=mid:raise Refuse('模型 ID 不一致')
                add('Civitai 模型 '+root,base.get('description'))
                return parts,site+(' 已读取' if parts else ' 没有可用说明')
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
