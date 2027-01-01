"""Cooperative, process-local protection for LoRA Manager's automatic writers."""
import contextvars
import os
import dis
import threading
import functools
import importlib
import inspect
import json
import logging
from pathlib import Path
from . import fields as f, storage

log=logging.getLogger('lm-fill')
automatic=contextvars.ContextVar('lm_fill_fetch',default=False)
target=contextvars.ContextVar('lm_fill_saving',default=None)
status='未连接'
ready=False
stats={'kept':0}

def protect(old, new):
    """Original non-empty local fields win. Never mix contradictory tip values."""
    if not isinstance(old,dict) or not isinstance(new,dict):
        raise f.Refuse('原生写入格式不兼容')
    if str(old.get('model_type') or '').lower() not in ('','lora','locon','dora','lycoris'):
        return new
    out=new.copy()
    oc=f.obj(old.get('civitai'))
    nc=f.obj(new.get('civitai')).copy()
    for k in ('notes','modelDescription','model_description','description'):
        if not f.empty(old.get(k)):out[k]=old[k]
    if not f.empty(oc.get('description')):nc['description']=oc['description']
    if not f.empty(f.obj(oc.get('model')).get('description')):
        nc['model']={**f.obj(nc.get('model')),'description':oc['model']['description']}
    word_locked='words' not in f.missing(old,f.description(old))
    for key in f.TW:
        for src,dst in ((old,out),(oc,nc)):
            if word_locked:
                if key in src:
                    dst[key]=src[key]
                else:
                    dst.pop(key,None)
    for src,dst in ((old,out),(oc,nc)):
        for key in (*f.RANGES,*f.DEFAULTS,f.LOW,f.HIGH,'no_trigger_words','noTriggerWordsNeeded','trigger_words_required'):
            if not f.empty(src.get(key)):
                dst[key]=src[key]
    if nc or isinstance(new.get('civitai'),dict):
        out['civitai']=nc
    if f.empty(old.get('usage_tips')) and f.tips(new):
        # Preserve effective values stored in a non-canonical location.
        before=f.missing(old,'')
        extra=f.tips(new).copy()
        if 'strength' not in before:
            for k in f.DEFAULTS:extra.pop(k,None)
        if 'range' not in before:
            for k in (*f.RANGES,f.LOW,f.HIGH):extra.pop(k,None)
        if extra!=f.tips(new):
            out['usage_tips']=extra if isinstance(new['usage_tips'],dict) else json.dumps(extra,ensure_ascii=False)
    if not f.empty(old.get('usage_tips')):
        orig=f.tips(old)
        fresh=f.tips(new)
        out['usage_tips']=old['usage_tips']
        if orig is not None and fresh:
            merged=orig.copy()
            for key,v in fresh.items():
                if f.empty(merged.get(key)) and not f.empty(v):
                    if key in f.DEFAULTS and 'strength' not in f.missing(old,''):
                        continue
                    if key in (*f.RANGES,f.LOW,f.HIGH) and 'range' not in f.missing(old,''):
                        continue
                    merged[key]=v
            related=(*f.RANGES,*f.DEFAULTS,f.LOW,f.HIGH)
            conflict=not f.compatible(merged)
            if any(not f.empty(orig.get(k)) and not f.empty(fresh.get(k))
                   and orig[k]!=fresh[k] for k in related):
                conflict=True
            if conflict:
                for k in related:
                    if k in orig: merged[k]=orig[k]
                    else: merged.pop(k,None)
            if merged!=orig:
                out['usage_tips']=merged if isinstance(old['usage_tips'],dict) else json.dumps(merged,ensure_ascii=False)
    if new!=out:
        stats['kept']+=1
    return out

def wrap_auto(cls,name):
    before=getattr(cls,name,None)
    if not inspect.iscoroutinefunction(before):return False
    if getattr(before,'_lm_auto',False):return True
    @functools.wraps(before)
    async def scoped(*args,**kwargs):
        token=automatic.set(True)
        try:return await before(*args,**kwargs)
        finally:automatic.reset(token)
    scoped._lm_auto=True
    setattr(cls,name,scoped)
    return True

# Before Manager introduced its own striped write lock it had two atomic
# writers. Share one lock per sidecar across those writers and add-on edits.
_stripes=tuple(threading.Lock() for _ in range(64))
def compat_lock(path):
    key=os.path.normcase(os.path.abspath(path))
    return _stripes[hash(key)%len(_stripes)]

def install_compat(mm):
    cls=mm.MetadataManager
    save=getattr(cls,'save_metadata',None)
    if not inspect.iscoroutinefunction(save) or not callable(getattr(mm,'resolve_metadata_path',None)):
        return False
    threaded=hasattr(cls,'_save_metadata_sync')
    name='_save_metadata_sync' if threaded else 'save_metadata'
    fn=getattr(cls,name)
    if getattr(fn,'_lm_compat',False):
        return getattr(mm,'_lm_fill_lock',None) is compat_lock
    if not isinstance(vars(cls).get(name),staticmethod) or not inspect.isfunction(fn):
        return False
    if tuple(inspect.signature(fn).parameters)!=('path','metadata'):
        return False
    names=set(fn.__code__.co_names)
    if not {'resolve_metadata_path','dump','replace'}.issubset(names) or '_metadata_save_lock' in names:
        return False
    if threaded:
        if inspect.iscoroutinefunction(fn) or not {'to_thread',name}.issubset(save.__code__.co_names):
            return False
    elif any(op.opname in ('GET_AWAITABLE','YIELD_VALUE','SEND','GET_ANEXT','BEFORE_ASYNC_WITH') for op in dis.get_instructions(fn)):
        # Never hold a blocking lock across an event-loop suspension.
        return False

    def prepare(dest,metadata):
        if not automatic.get() or not os.path.lexists(dest):
            return metadata
        _,old=storage.load_meta(dest)
        if isinstance(metadata,dict):
            candidate=metadata.copy()
        else:
            candidate=metadata.to_dict().copy()
            candidate.update(getattr(metadata,'_unknown_fields',None) or {})
        return protect(old,candidate)

    def finish(ok,metadata,merged):
        if ok and isinstance(metadata,dict) and merged is not metadata:
            for key in metadata.keys()-merged.keys():metadata.pop(key,None)
            metadata.update(merged)
        return ok

    if threaded:
        @functools.wraps(fn)
        def wrapped(path,metadata):
            dest=Path(mm.resolve_metadata_path(path))
            with compat_lock(dest):
                merged=prepare(dest,metadata)
                return finish(fn(path,merged),metadata,merged)
    else:
        @functools.wraps(fn)
        async def wrapped(path,metadata):
            dest=Path(mm.resolve_metadata_path(path))
            with compat_lock(dest):
                merged=prepare(dest,metadata)
                return finish(await fn(path,merged),metadata,merged)

    wrapped._lm_compat=True
    mm._lm_fill_lock=compat_lock
    setattr(cls,name,staticmethod(wrapped))
    return True


def install_writer(mm):
    if not hasattr(mm,"_metadata_save_lock"):
        return install_compat(mm)
    cls=mm.MetadataManager
    sync=cls._save_metadata_sync
    original=cls._metadata_payload
    if getattr(sync,'_lm_guard',False):
        return getattr(original,'_lm_guard',False)
    # Only patch the reviewed save protocol. The original performs locking,
    # path normalization, temporary write, retries and atomic replacement.
    code=getattr(sync,'__code__',None)
    if not callable(getattr(mm,'_metadata_save_lock',None)) or not callable(getattr(mm,'resolve_metadata_path',None)) or not code or not {'_metadata_save_lock','_metadata_payload','resolve_metadata_path'}.issubset(code.co_names+code.co_varnames):
        return False
    @functools.wraps(sync)
    def guarded(path,metadata):
        if not automatic.get():return sync(path,metadata)
        tok=target.set(Path(mm.resolve_metadata_path(path)))
        try:return sync(path,metadata)
        finally:target.reset(tok)

    @functools.wraps(original)
    def payload(metadata):
        candidate=original(metadata)
        path=target.get()
        if not automatic.get() or path is None or not path.exists():return candidate
        # Called *inside* the Manager's own stripe lock, after any simultaneous AI write.
        _,old=storage.load_meta(path)
        merged=protect(old,candidate)
        if isinstance(metadata,dict):
            for k in (candidate.keys()|merged.keys()):
                if k not in merged: metadata.pop(k,None)
                elif k not in candidate or merged[k]!=candidate[k]:metadata[k]=merged[k]
        return merged
    guarded._lm_guard=payload._lm_guard=True
    cls._metadata_payload=staticmethod(payload)
    cls._save_metadata_sync=staticmethod(guarded)
    return True

def enable():
    global ready,status
    if ready:return
    stage="加载管理器"
    try:
        manager=storage.Manager()
        mod=lambda name: importlib.import_module(manager.package+'.services.'+name)
        stage='读取原生获取接口'
        sync=mod('metadata_sync_service').MetadataSyncService
        if not inspect.iscoroutinefunction(getattr(sync,'fetch_and_update_model',None)):
            raise RuntimeError('fetch')
        stage='检查保存接口 '+('内置锁' if hasattr(manager.mm,'_metadata_save_lock') else '兼容锁')
        if not install_writer(manager.mm):raise RuntimeError('save protocol')
        stage='保护原生获取接口'
        if not wrap_auto(sync,'fetch_and_update_model'):raise RuntimeError('fetch')
        wrap_auto(sync,'update_model_metadata')
        for name,klass,method in (
            ('use_cases.bulk_metadata_refresh_use_case','BulkMetadataRefreshUseCase','execute'),
            ('agent.post_processor','PostProcessor','_process_enrich_hf_metadata'),
            ('agent.agent_service','AgentService','execute_skill')):
            try:wrap_auto(getattr(mod(name),klass),method)
            except (ImportError,AttributeError):pass
        # HF enrichment also returns its update dict to the client. Reconcile it
        # with disk so that response, scanner and sidecar show the same values.
        stage='保护增强接口'
        ops=manager.ops
        fn=getattr(ops,'apply_metadata_updates',None)
        if callable(fn) and not getattr(fn,'_lm_guard',False):
            @functools.wraps(fn)
            async def apply(model_path,updates):
                if not automatic.get():return await fn(model_path,updates)
                changed=await fn(model_path,updates)
                saved=await ops.read_metadata(model_path)
                for key in ('usage_tips','civitai','notes','modelDescription','description',*f.TW):
                    if key in updates:
                        if key in saved: updates[key]=saved[key]
                        else: updates.pop(key,None)
                return changed
            apply._lm_guard=True
            ops.apply_metadata_updates=apply
        ready=True
        status='原生获取保护已启用 · '+('兼容写锁' if getattr(manager.mm,'_lm_fill_lock',None) is compat_lock else '内置写锁')
        log.info(status)
    except Exception as exc:
        reason='原生保护未启用 · '+stage+' · '+type(exc).__name__+'，仅预览'
        if status!=reason:log.warning(reason)
        status=reason
