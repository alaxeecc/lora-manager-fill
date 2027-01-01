"""Access only LoRAs known to the loaded manager and its configured sidecars."""
import hashlib
import importlib
import json
import os
import secrets
import sys
import tempfile
import threading
from contextlib import nullcontext
from datetime import datetime
from pathlib import Path
from . import fields,online
from .fields import Refuse, missing, merge, description, parse, tips, obj


def digest(data):
    return hashlib.sha256(data).hexdigest()


def backup_root():
    return Path(os.environ.get('LOCALAPPDATA') or Path.home()/'.local'/'share')/'Alaxee'/'LM-Fill'/'Backups'


def comfy_root():
    """Locate the portable ComfyUI root that contains this custom node."""
    configured=os.environ.get('COMFY_HOME')
    if configured:
        root=Path(configured).expanduser()
        if (root/'main.py').is_file() and (root/'custom_nodes').is_dir():
            return root.resolve()
    # .../ComfyUI/custom_nodes/lm_missing_fields/storage.py
    return Path(__file__).resolve().parents[2]


_NO_DATA_LOCK = threading.RLock()
NO_DATA_SCHEMA_VERSION=2


def no_data_path():
    """Extension-owned cache for fields that were checked and had no evidence.

    The cache deliberately stores hashes instead of model paths or descriptions.
    A metadata edit, a changed local description, or a changed online identifier
    invalidates the entry automatically.
    """
    return comfy_root()/'user'/'LM-Fill'/'confirmed_empty.json'


def _no_data_key(file):
    return digest(str(Path(file).resolve()).encode('utf8'))[:64]


def _no_data_fingerprint(raw, m):
    text=description(m)
    return {'raw':digest(raw), 'description':digest(text.encode('utf8')),
            'online':online.source(m) or '',
            'rules':online.MATCH_RULE_VERSION}


def _read_no_data():
    path=no_data_path()
    try:
        if not path.is_file() or path.stat().st_size>4*1024**2:
            return {}
        value=json.loads(path.read_text('utf8'))
        items=value.get('items') if isinstance(value,dict) else None
        return items if isinstance(items,dict) else {}
    except (OSError,ValueError,TypeError,RecursionError):
        return {}


def no_data_fields(file,raw,m):
    """Return fields previously confirmed empty for this exact metadata state."""
    with _NO_DATA_LOCK:
        item=_read_no_data().get(_no_data_key(file))
    if not isinstance(item,dict) or item.get('fingerprint')!=_no_data_fingerprint(raw,m):
        return set()
    fields=item.get('fields')
    return {x for x in fields if x in ('words','strength','range')} if isinstance(fields,list) else set()


def mark_no_data(file,raw,m,fields):
    """Remember only fields with no validated proposal after a completed analysis."""
    fields={x for x in fields if x in ('words','strength','range')}
    if not fields:
        return
    path=no_data_path()
    with _NO_DATA_LOCK:
        items=_read_no_data()
        key=_no_data_key(file)
        fingerprint=_no_data_fingerprint(raw,m)
        old=items.get(key)
        if isinstance(old,dict) and old.get('fingerprint')==fingerprint:
            fields |= set(old.get('fields') or ())
        items[key]={'fingerprint':fingerprint,'fields':sorted(fields),
                    'checked_at':datetime.now().isoformat(timespec='seconds')}
        path.parent.mkdir(parents=True,exist_ok=True)
        fd,tmp=tempfile.mkstemp(dir=str(path.parent),prefix='.lm-fill-empty-',suffix='.tmp')
        try:
            with os.fdopen(fd,'w',encoding='utf8') as out:
                json.dump({'version':NO_DATA_SCHEMA_VERSION,'items':items},out,ensure_ascii=False,indent=2)
                out.flush();os.fsync(out.fileno())
            os.replace(tmp,path)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)


def create_batch():
    return datetime.now().strftime('%Y%m%d_%H%M%S_')+secrets.token_hex(4)


class Manager:
    """Bind lazily so the ordering of ComfyUI custom node imports is irrelevant."""
    def __init__(self):
        loaded={id(m):(n,m) for n,m in list(sys.modules.items()) if n.endswith('.lora_manager')
                and hasattr(m,'LoraManager')}
        if len(loaded)!=1:
            raise Refuse("未能唯一定位 LoRA Manager。请确认 ComfyUI 内只加载了一份插件。")
        name,module=next(iter(loaded.values()))
        package=name.rsplit('.',1)[0]
        self.package=package
        self.settings=importlib.import_module(package+'.services.settings_manager').get_settings_manager()
        self.registry=getattr(module,'ServiceRegistry',None)
        if self.registry is None:
            self.registry=importlib.import_module(package+'.services.service_registry').ServiceRegistry
        self.mm=importlib.import_module(package+'.utils.metadata_manager')
        try:
            self.ops=importlib.import_module(package+'.metadata_ops')
        except ModuleNotFoundError:
            self.ops=None
        try:
            self.side=importlib.import_module(package+'.utils.sidecar_paths')
        except ModuleNotFoundError:
            self.side=self.mm

    async def library(self):
        scanner=await self.registry.get_lora_scanner()
        data=await scanner.get_cached_data()
        roots=[Path(p).resolve() for p in scanner.get_model_roots() if p]
        raw=getattr(data,'raw_data',None)
        if raw is None:
            raw=getattr(data,'models',None)
        if raw is None and isinstance(data,dict):
            raw=data.get('raw_data',data.get('models',data))
        if raw is None and isinstance(data,(list,tuple)):
            raw=data
        paths=[]
        if isinstance(raw,dict):
            entries=raw.items()
        else:
            entries=((None,entry) for entry in (raw or ()))
        for cache_key,entry in entries:
            if isinstance(entry,dict):
                value=(entry.get('file_path') or entry.get('filepath') or entry.get('filePath')
                       or entry.get('model_path') or entry.get('path'))
            else:
                value=next((getattr(entry,k,None) for k in
                            ('file_path','filepath','filePath','model_path','path')),None)
            if not value and isinstance(cache_key,str) and cache_key.lower().endswith(('.safetensors','.ckpt','.pt')):
                value=cache_key
            if value:
                paths.append(str(value))
        return scanner,roots,paths

    def sidecar(self,model):
        resolver=getattr(self.side,'get_metadata_path',None) or getattr(self.mm,'get_metadata_path',None)
        path=Path(resolver(model)) if resolver else Path(model).with_suffix('.metadata.json')
        if not path.exists() and hasattr(self.side,'get_legacy_metadata_path'):
            path=Path(self.side.get_legacy_metadata_path(model))
        return path

    def lock(self,path):
        func=getattr(self.mm,'_metadata_save_lock',None) or getattr(self.mm,'_lm_fill_lock',None)
        return func(str(path)) if func else nullcontext()

    async def refresh(self,scanner,model):
        load=getattr(getattr(self.mm,'MetadataManager',None),'load_metadata_payload',None)
        update=getattr(scanner,'update_single_model_cache',None)
        if callable(load) and callable(update):
            payload=await load(model)
            return bool(payload) and (await update(model,model,payload)) is not False
        if hasattr(self.ops,'refresh_cache'):
            return await self.ops.refresh_cache(model)
        return False


def load_meta(file):
    if not file.name.lower().endswith('.metadata.json') or file.is_symlink() or not file.is_file():
        raise Refuse('没有可读取的本地元数据')
    if file.stat().st_size > 32*1024**2:
        raise Refuse('元数据超过 32 MB，已保护')
    raw=file.read_bytes()
    try:
        m=parse(raw.decode('utf-8-sig'))
        if not isinstance(m,dict):
            raise Refuse('元数据格式异常')
        # Reject broken Unicode, non-finite floats and duplicate keys before proposing anything.
        json.dumps(m,ensure_ascii=False,allow_nan=False).encode()
    except (ValueError,OverflowError,RecursionError):
        raise Refuse("元数据 JSON 异常，已保护") from None
    return raw,m


def inspect_file(manager,model,roots):
    f=Path(model)
    if not f.is_absolute() or not f.is_file() or f.suffix.lower()!='.safetensors':
        raise Refuse('模型文件不可用')
    if not any(f.resolve().is_relative_to(root) for root in roots):
        raise Refuse('超出 LoRA 目录，已跳过')
    file=manager.sidecar(model)
    raw,m=load_meta(file)
    return file,raw,m


def library_rows(manager,roots,models):
    indexed={}
    rows=[]
    seen=set()
    for model in models:
        ident=digest(str(model).encode('utf8'))[:28]
        if ident in indexed:
            continue
        row={'id':ident,'path':model,'name':Path(model).stem,'need':[], 'status':''}
        try:
            file,raw,m=inspect_file(manager,model,roots)
            key=os.path.normcase(os.path.abspath(file))
            if key in seen:
                raise Refuse('共用元数据，忽略重复项')
            seen.add(key)
            txt=description(m)
            needs=missing(m,txt)
            # The cache is an audit trail only. It must never make a model
            # permanently ineligible for a new AI analysis after rules or
            # provider data improve.
            confirmed=no_data_fields(file,raw,m)
            row['title']=str(m.get('model_name') or '')[:180]
            row['old']={k:str(v)[:40] for k,v in obj(tips(m)).items()
                        if k in ('strength_min','strength_max','strength') and v is not None}
            row['online']=online.source(m)
            if confirmed:
                names={'words':'触发词','strength':'推荐强度','range':'强度范围'}
                row['confirmed_empty']=[x for x in ('words','strength','range') if x in confirmed]
            if not needs and confirmed:
                row['status']='已检查，未发现可补全内容：'+'、'.join(names[x] for x in row['confirmed_empty'])
            elif confirmed:
                row['status']='上次 AI 未找到可核对结果：'+'、'.join(names[x] for x in row['confirmed_empty'])+'；本次仍可重新分析'
            elif not needs:
                row['status']='已有值或受保护'
            elif not txt and not row['online']:
                row['status']='没有介绍'
            else:
                if not txt:row['status']='仅联网可查'
            if needs and (txt or row['online']):
                row['need']=needs
                indexed[ident]=(model,file,digest(raw))
        except Refuse as e:
            row['status']=str(e)
        except Exception as exc:
            row['status']='读取失败（'+type(exc).__name__+'），已跳过'
        rows.append(row)
    return rows,indexed


def snapshot(manager,record,roots):
    model,file,stamp=record
    current,raw,m=inspect_file(manager,model,roots)
    if current!=file or stamp!=digest(raw):
        raise Refuse('资料已变化，请重新扫描')
    return raw,m


def _persist(file,before,after,root,model):
    """Store exact original first, then commit using a sibling temporary file."""
    root.mkdir(parents=True,exist_ok=True)
    key=digest(str(file).encode())[:32]
    with (root/(key+'.bak')).open('xb') as out:
        out.write(before)
        out.flush()
        os.fsync(out.fileno())
    with (root/(key+'.json')).open('x',encoding='utf-8') as out:
        json.dump(dict(target=str(file),model=model,before=digest(before),after=digest(after)),
                  out,ensure_ascii=False)
        out.flush()
        os.fsync(out.fileno())
    fd,tmp=tempfile.mkstemp(dir=str(file.parent),prefix='.lm-fill-',suffix='.tmp')
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(after)
            out.flush()
            os.fsync(out.fileno())
        if file.is_symlink() or file.read_bytes()!=before:
            raise Refuse('保存前资料已变化，已跳过')
        os.replace(tmp,file)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def commit(manager,record,roots,plan,fields,batch):
    model,file,_=record
    with manager.lock(file):
        before,m=snapshot(manager,record,roots)
        updated=merge(m,plan,fields)
        out=json.dumps(updated,ensure_ascii=False,allow_nan=False,indent=2).encode('utf-8')
        if before.startswith(b'\xef\xbb\xbf'):
            out=b'\xef\xbb\xbf'+out
        _persist(file,before,out,backup_root()/batch,model)
        return digest(out)


def restore(manager,record,roots,original_batch,restoration_batch,after_stamp):
    model,file,old_stamp=record
    with manager.lock(file):
        before,_=snapshot(manager,(model,file,after_stamp),roots)
        key=digest(str(file).encode())[:32]
        original=(backup_root()/original_batch/(key+'.bak')).read_bytes()
        if digest(original)!=old_stamp:
            raise Refuse('备份已变化，未撤销')
        _persist(file,before,original,backup_root()/restoration_batch,model)

