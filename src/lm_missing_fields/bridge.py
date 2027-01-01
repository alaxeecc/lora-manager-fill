"""Loopback-only integration with the ComfyUI host and the local Magpie gateway."""
import asyncio
import json
import logging
import re
import secrets
import time
from contextlib import nullcontext
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
from aiohttp import web

from . import storage, fields, online, guard
from .fields import Refuse, description, missing, data_for_ai, PROMPT, proposal, parse

API='/api/lm-fill'
GATEWAY='http://127.0.0.1:3425/v1/chat/completions'
ROOT=Path(__file__).parent
LOCAL={'localhost','127.0.0.1','::1'}
logger=logging.getLogger('lm-fill')


def message_text(value):
    """Normalize OpenAI-compatible message content into plain text.

    Magpie normally returns a string, while some compatible gateways return
    an array of text blocks. Supporting both avoids treating a valid answer as
    a malformed JSON response.
    """
    if isinstance(value,str):
        return value
    if isinstance(value,list):
        parts=[]
        for block in value:
            if isinstance(block,str):
                parts.append(block)
            elif isinstance(block,dict) and isinstance(block.get('text'),str):
                parts.append(block['text'])
        return ''.join(parts) if parts else None
    return None


def config(manager):
    s=manager.settings
    base=str(s.get('llm_api_base','')).strip().rstrip('/')
    group=str(s.get('llm_model','')).strip()
    if (s.get('llm_provider')!='custom' or
        base not in ('http://127.0.0.1:3425/v1','http://localhost:3425/v1') or
        not group.startswith('group/') or len(group)<=6 or len(group)>180 or any(ord(c)<32 for c in group)):
        raise Refuse('请在 LoRA Manager 的 AI 提供商中选择自定义，填入本机 Magpie 地址 http://127.0.0.1:3425/v1 和 group/ 开头的分组。')
    return group, str(s.get('llm_api_key') or '')


async def magpie(group,key,data):
    # Only the configured loopback gateway can receive the model card and the auth header.
    headers={'Authorization':'Bearer '+key} if key else {}
    body={'model':group, 'stream':False, 'messages':[
        {'role':'system','content':PROMPT},
        {'role':'user','content':json.dumps(data,ensure_ascii=False)}]}
    try:
        async with aiohttp.ClientSession(trust_env=False,timeout=aiohttp.ClientTimeout(total=150,connect=8)) as client:
            async with client.post(GATEWAY,headers=headers,
                                   json=body,allow_redirects=False) as resp:
                if resp.status!=200:
                    raise Refuse(f'Magpie HTTP {resp.status}，已跳过')
                result=await resp.json(content_type=None)
        content=message_text(result['choices'][0]['message']['content'])
        if not isinstance(content,str):
            raise ValueError
        content=content.strip()
        content=re.sub(r'^<think>.*?</think>\s*','',content,flags=re.S)
        content=re.sub(r'\A\x60{3}(?:json)?\s*|\s*\x60{3}\Z','',content,flags=re.I)
        obj=parse(content)
        if not isinstance(obj,dict):
            raise ValueError
        return obj
    except Refuse:
        raise
    except asyncio.TimeoutError:
        raise Refuse('Magpie 响应超时') from None
    except aiohttp.ClientError:
        raise Refuse('未能连接本机 Magpie，请检查网关') from None
    except (IndexError,TypeError,ValueError,AttributeError,KeyError):
        raise Refuse('模型返回内容不是有效的 JSON，已跳过') from None


class Service:
    def __init__(self, manager_factory=storage.Manager, ask=magpie):
        self.manager_factory=manager_factory
        self.ask=ask
        self.sessions={}
        self.write_lock=asyncio.Lock()
        self.ai_lock=asyncio.Lock()

    async def run(self, action, body):
        manager=self.manager_factory()
        now=time.monotonic()
        if action=='list':
            group,_=config(manager)
            scanner,roots,files=await manager.library()
            rows,records=await asyncio.to_thread(storage.library_rows,manager,roots,files)
            session=secrets.token_urlsafe(22)
            self.sessions={k:v for k,v in self.sessions.items() if now-v['time']<86400}
            if len(self.sessions)>=8:
                del self.sessions[min(self.sessions,key=lambda k:self.sessions[k]['time'])]
            self.sessions[session]=dict(group=group,records=records,time=now,plans={},done={},scanner=scanner)
            return dict(session=session,group=group,rows=rows,guard=guard.status,
                        kept=guard.stats['kept'],readonly=isinstance(manager,storage.Manager) and not guard.ready)
        ss=self.sessions.get(body.get('session'))
        if not ss:
            raise Refuse('本次预览已失效，请重新扫描')
        ss['time']=now
        records=ss['records']
        scanner,roots,paths=await manager.library()
        if scanner is not ss['scanner']:
            raise Refuse('资料库已切换，请重新扫描')
        paths=set(paths)
        if action=='analyze':
            ident=body.get('id')
            rec=records.get(ident)
            if not rec or rec[0] not in paths:
                raise Refuse('项目不在当前资料库')
            async with self.ai_lock:
                group,key=config(manager)
                if group!=ss['group']:
                    raise Refuse('Magpie 分组已变化，请重新扫描')
                raw,m=await asyncio.to_thread(storage.snapshot,manager,rec,roots)
                text=description(m)
                sources=[('本地介绍',text)] if text else []
                state='仅用本地介绍'
                if body.get('online') is True:
                    extra,state=await online.supplement(manager.settings,m)
                    sources.extend(extra)
                text='\n\n'.join(t for label,t in sources)
                if not text:raise Refuse(state+' · 本地无介绍')
                need=missing(m,text)
                answer={}
                ask_failed=False
                if need:
                    try:answer=await self.ask(group,key,data_for_ai(text,need))
                    except Refuse as exc:
                        ask_failed=True
                        state+=' · '+str(exc)+'，仅规则提取'
                # A successful AI response is the decision layer. Local
                # extraction is used only when Magpie itself is unavailable.
                plan,issues,evidence=await asyncio.to_thread(
                    fields.review,m,sources,answer,allow_fallback=ask_failed)
                if not ask_failed:
                    unresolved=set(need)-set(plan)
                    if unresolved:
                        await asyncio.to_thread(storage.mark_no_data,rec[1],raw,m,unresolved)
                ticket=secrets.token_urlsafe(18)
                ss['plans'][ident]=(ticket,plan)
                return dict(ticket=ticket,proposal=plan,issues=issues,evidence=evidence,source=state)
        if action not in ('apply','undo'):
            raise Refuse('操作不可用')
        if isinstance(manager,storage.Manager) and not guard.ready:
            raise Refuse('原生获取保护未启用，已暂停写入')
        async with self.write_lock:
            undo=action=='undo'
            batch=storage.create_batch()
            if undo:
                original=body.get('batch')
                entries=ss['done'].get(original)
                if not entries:
                    raise Refuse('没有可撤销的记录')
                items=[{'id':i} for i in entries]
            else:
                items=body.get('items')
                if not isinstance(items,list) or not items or len(items)>5000:
                    raise Refuse('请每次提交 1–5000 项')
            result=[]
            defer=getattr(scanner,'defer_cache_persist',None)
            warning=''
            try:
                async with (defer() if callable(defer) else nullcontext()):
                    for sel in items:
                        if not isinstance(sel,dict) or not isinstance(sel.get('id'),str):
                            continue
                        ident=sel['id']
                        rec=records.get(ident)
                        row={'id':ident,'ok':False}
                        result.append(row)
                        try:
                            if not rec or rec[0] not in paths:
                                raise Refuse('项目已移出当前资料库')
                            if undo:
                                await asyncio.to_thread(storage.restore,manager,rec,roots,original,batch,entries[ident])
                                del entries[ident]
                            else:
                                ticket,plan=ss['plans'].get(ident,('',{}))
                                chosen=sel.get('fields')
                                if (not ticket or sel.get('ticket')!=ticket or not isinstance(chosen,list)
                                        or not chosen or not all(k in ('words','range','strength') for k in chosen)):
                                    raise Refuse('预览不匹配，请重新扫描')
                                final={}
                                indices=sel.get('indices',{})
                                for k in chosen:
                                    choices=plan.get(k,{}).get('options',[])
                                    index=indices.get(k,0 if len(choices)==1 else None)
                                    if type(index)!=int or index<0 or index>=len(choices):
                                        raise Refuse('请先选择有效的场景')
                                    final[k]=choices[index]
                                stamp=await asyncio.to_thread(storage.commit,manager,rec,roots,final,chosen,batch)
                                ss['done'].setdefault(batch,{})[ident]=stamp
                                del ss['plans'][ident]
                            row['ok']=True
                            row['message']='已撤销' if undo else '已补全'
                        except Refuse as exc:
                            row['message']=str(exc)
                        except Exception as exc:
                            row['message']='文件操作失败 · '+type(exc).__name__
                        if row['ok']:
                            try:
                                if not await manager.refresh(scanner,rec[0]):
                                    row['message']+='，请刷新模型库'
                            except Exception:
                                row['message']+='，请刷新模型库'
            except Exception:
                if not result:
                    raise Refuse('当前版本无法开启批量写入，请检查 LoRA Manager 版本') from None
                warning='有未完成的操作或缓存更新失败，请刷新模型库'
            return dict(results=result,batch=batch,warning=warning)


def local_request(req):
    return (req.remote in LOCAL and urlsplit('//'+req.host).hostname in LOCAL)


def mount(app,service=None):
    if any(getattr(f,'__name__','')=='alaxee_lm_fill_html' for f in app.middlewares):
        return
    svc=service or Service()
    production=service is None
    if production:
        async def start_guard(app):
            guard.enable()
        if not app.on_startup.frozen:app.on_startup.append(start_guard)
    tag='<script defer src="'+API+'/client.js?v=1.3.0"></script>'

    @web.middleware
    async def alaxee_lm_fill_html(request,handler):
        if production and not guard.ready and request.path.startswith(('/api/lm','/loras')):
            guard.enable()
        native=request.path.startswith('/api/lm/') and (
            request.path.endswith(('/fetch-civitai','/fetch-all-civitai')) or '/agent/execute/' in request.path)
        token=guard.automatic.set(True) if native else None
        try:response=await handler(request)
        finally:
            if token is not None:guard.automatic.reset(token)
        if (request.method=='GET' and request.path.rstrip('/')=='/loras'
            and isinstance(response,web.Response) and not response.prepared and response.status==200
            and response.content_type=='text/html' and local_request(request)
            and not response.headers.get('Content-Encoding')):
            try:
                markup=response.text or ''
                if '</body>' in markup and API+'/client.js' not in markup:
                    response.text=markup.replace('</body>',tag+'</body>',1)
                    for h in ('Content-Length','ETag','Last-Modified'):
                        response.headers.pop(h,None)
                    response.headers['Cache-Control']='no-store'
            except (ValueError,AttributeError,TypeError,UnicodeError):
                logger.warning('Could not attach the LM Fill button. Use the local panel URL.')
        return response

    async def endpoint(request):
        if (not local_request(request) or request.headers.get('Origin')!=f'{request.scheme}://{request.host}'
            or request.headers.get("X-LM-Fill")!='1' or request.content_type!='application/json'):
            raise web.HTTPForbidden()
        try:
            data=await request.json()
            if not isinstance(data,dict):
                raise Refuse('参数错误')
            result=await svc.run(request.match_info['action'],data)
            return web.json_response(result,headers={'Cache-Control':'no-store'})
        except Refuse as exc:
            return web.json_response({'error':str(exc)},status=409)
        except Exception as exc:
            logger.warning('LM Fill: %s failed (%s)',request.match_info['action'], type(exc).__name__)
            return web.json_response({'error':'扩展接口异常 · '+type(exc).__name__+'，请核对 LoRA Manager 版本'},status=500)

    async def asset(request):
        if not local_request(request):
            raise web.HTTPForbidden()
        if request.path.endswith('.js'):
            return web.Response(text=(ROOT/'client.js').read_text('utf-8'),content_type='application/javascript',
                                headers={'Cache-Control':'no-store'})
        return web.Response(text='<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>LoRA 资料补全</title></head><body>'+tag+'</body></html>',
                            content_type='text/html',headers={'Cache-Control':'no-store'})

    app.router.add_get(API+'/panel',asset)
    app.router.add_get(API+'/client.js',asset)
    app.router.add_post(API+'/{action:list|analyze|apply|undo}',endpoint)
    app.middlewares.insert(0,alaxee_lm_fill_html)
    logger.info('LoRA missing fields ready on /loras and %s/panel',API)

