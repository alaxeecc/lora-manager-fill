(() => {
'use strict';
if (document.getElementById('alaxee-lm-fill')) return;
const api='/api/lm-fill', standalone=location.pathname===api+'/panel';
const host=document.createElement('div');
host.id='alaxee-lm-fill';
document.body.append(host);
const shadow=host.attachShadow({mode:'open'});
const icon=`<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 3c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8Z"/><path d="M19 2v6m-3-3h6m-3 10v6m-3-3h6"/></svg>`;
shadow.innerHTML=`
<style>
:host{all:initial;font:14px/1.55 "Segoe UI","Microsoft YaHei UI",sans-serif;color-scheme:light dark;--c:#182838;--muted:#5a6d80;--line:#dde5ea;--bg:#fff;--pale:#f5f8fa;--acc:#07685b;--tint:#e7f6f1;--warn:#a6480c;--good:#006956}
@media(prefers-color-scheme:dark){:host{--c:#e8eef3;--muted:#afbdc7;--line:#35434e;--bg:#19232c;--pale:#141d25;--acc:#87e2ce;--tint:#1c3b38;--warn:#ffbb8a;--good:#90e1ca}}
*{box-sizing:border-box}button,select,input{font:inherit;color:inherit}button,select,input[type=search]{border:1px solid var(--line);background:var(--bg);border-radius:8px;padding:8px 12px}
button{cursor:pointer;font-weight:550;white-space:nowrap}button:disabled{opacity:.48;cursor:default}button:hover:not(:disabled){filter:brightness(.94)}button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid #33b1a1;outline-offset:2px}
input[type=checkbox]{width:16px;height:16px;flex:none;margin:0;accent-color:#0b806e;cursor:pointer}
#launch,.main{display:inline-flex;align-items:center;gap:8px;color:white;background:#096d60;border-color:transparent}
#launch{position:fixed;z-index:2147483000;right:98px;bottom:22px;padding:10px 17px;border-radius:24px;box-shadow:0 4px 18px #0f302d33}
dialog{color:var(--c);font:inherit;width:min(1050px,96vw);height:min(780px,93vh);max-width:96vw;max-height:94vh;background:var(--bg);padding:0;border:1px solid var(--line);border-radius:18px;box-shadow:0 24px 85px #08162455}
dialog[open]{display:flex;flex-direction:column}dialog::backdrop{background:#09192680;backdrop-filter:blur(3px)}
header,footer,.bar,.steps,.top,.choice,.pag{display:flex;align-items:center;gap:10px}
header{padding:21px 24px 14px}b{font-weight:600}h2{display:flex;align-items:center;gap:9px;font-size:20px;line-height:1.4;margin:0;letter-spacing:.2px}h2 svg{color:var(--acc);width:24px;height:24px}
small,#notice,.muted{font-size:13px;color:var(--muted)}#notice{padding:0 24px 14px}#model{background:var(--tint);color:var(--acc);border-radius:20px;padding:4px 11px;font-size:12px;max-width:44%;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.push{margin-left:auto}#close{font:22px/1 sans-serif;padding:7px 9px;background:transparent;border:none}
.bar{padding:13px 24px;border-block:1px solid var(--line);flex-wrap:wrap;background:var(--pale)}.bar input[type=search]{min-width:135px;flex:1}
.steps{gap:0}.steps button{border-radius:0;color:var(--muted)}.steps button:first-child{border-radius:8px 0 0 8px}.steps button:last-child{border-radius:0 8px 8px 0;margin-left:-1px}.steps button.active{background:var(--tint);color:var(--acc);border-color:var(--acc);z-index:1}
#list{flex:1;overflow:auto;min-height:70px}
.row{display:grid;grid-template-columns: minmax(220px,1.3fr) minmax(190px,1fr) minmax(148px,.85fr);align-items:start;gap:18px;padding:14px 24px;border-bottom:1px solid var(--line)}
.row:last-child{border-bottom:none}.row.chosen{background:var(--tint)}.row>div{min-width:0}.row .choice{align-items:flex-start;overflow-wrap:anywhere}.choice input{margin-top:3px}.choice span{min-width:0}.row small{display:block;overflow-wrap:anywhere;margin-top:4px;font-size:12px}
.top{overflow-wrap:anywhere;min-width:0}.tag{color:var(--acc);background:var(--tint);display:inline-block;border-radius:6px;font-size:12px;padding:3px 8px;margin:0 5px 3px 0;border:1px solid var(--line)}.ok{color:var(--good)}.err{color:var(--warn)!important}
.empty{padding:54px 20px;text-align:center;color:var(--muted)}
.pag{border-top:1px solid var(--line);padding:8px 24px;font-size:13px}.pag button{padding:5px 10px}
footer{padding:15px 24px;flex-wrap:wrap;border-top:1px solid var(--line)}#msg{flex:1;min-width:160px;font-size:13px;overflow-wrap:anywhere}progress{width:100%;height:5px;accent-color:var(--acc);display:block}
[hidden]{display:none!important}
@media(max-width:730px){header,.bar,.pag,footer,.row{padding:11px 14px}.row{grid-template-columns:1fr;gap:7px}#notice{padding:0 14px 10px}.steps{width:100%}h2{font-size:17px}#model{max-width:37%}#msg{flex-basis:100%}.pag{flex-wrap:wrap}dialog{height:94vh}#launch{right:16px;bottom:84px}}
#statusbar{display:flex;gap:18px;align-items:center;flex-wrap:wrap;padding:0 24px 9px;font-size:13px;color:var(--good)}
.row select{width:100%;font-size:12px;padding:5px;margin:5px 0}.row details{font-size:12px;overflow-wrap:anywhere;margin-top:6px;color:var(--muted)}summary{cursor:pointer}.row .choice+.choice{margin-top:8px}
</style>
<button id="launch">${icon}补全缺失项</button>
<dialog aria-labelledby="heading">
<header><h2 id="heading">${icon}补全缺失项 1.1.4</h2><span id="model">读取分组…</span><button id="close" class="push" aria-label="关闭">×</button></header>
<div id="statusbar"><label class="choice"><input type="checkbox" id="online" checked>联网补读</label><span id="guard" role="status"></span></div>
<div id="notice"></div>
<div class="bar"><div class="steps"><button id="pick">1　选择模型</button><button id="review">2　核对结果</button></div>
<input type="search" id="query" placeholder="搜索模型名、文件名或文件夹" aria-label="搜索">
<select id="filter" aria-label="筛选"></select><button id="reload">重新扫描</button></div>
<progress id="progress" hidden></progress>
<div class="pag"><label class="choice"><input id="all" type="checkbox"><span id="allText">全选筛选结果</span></label>
<span id="counts" class="muted push"></span><button id="prev" aria-label="上一页">‹</button><span id="pages"></span><button id="next" aria-label="下一页">›</button></div>
<div id="list"></div>
<footer><div id="msg" role="status" aria-live="polite"></div><button id="undo" hidden>撤销上次写入</button><button id="stop" hidden>完成本条后停止</button><button id="go" class="main"></button></footer>
</dialog>`;
const $=id=>shadow.getElementById(id), dlg=shadow.querySelector('dialog');
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let data=[],session='',busy=false,stopped=false,review=false,page=0,history=[],fatal=false,readonly=false;
const norm=s=>String(s||'').replaceAll('\\','/').toLowerCase();
const tell=(s,error=false)=>{ $('msg').textContent=s; $('msg').classList.toggle('err',error); };
async function call(action,body={}) {
  const res=await fetch(api+'/'+action,{method:'POST',headers:{'Content-Type':'application/json','X-LM-Fill':'1'},body:JSON.stringify({...body,session})});
  const reply=await res.json().catch(()=>null);
  if(!res.ok||!reply) throw Error(reply?.error||'接口未响应 · HTTP '+res.status);
  return reply;
}
const candidates=r=>r.need.length&&!r.done&&!r.checked;
const pending=r=>r.checked&&!r.done&&Object.keys(r.plan).length>0;
function visible() {
  const key=$('query').value.trim().toLowerCase(),f=$('filter').value;
  return data.filter(r=> (!key||r.search.includes(key)) && (review ?
    r.checked&&(f==='all'||(f==='ready'?pending(r):f==='done'?!!r.done:!r.done&&!pending(r))) :
    f==='all'||(f==='pending'?candidates(r):f==='chosen'?r.selected:candidates(r)&&r.need.includes(f))));
}
function chosenJobs(){
  return data.filter(r=>pending(r)&&r.fields.size).map(r=>({id:r.id,ticket:r.ticket,fields:[...r.fields],...(r.indices?{indices:r.indices}:{})}));
}
function tab(v) {
  review=v;page=0;$('query').value='';
  $('filter').innerHTML=v?'<option value="all">全部结果</option><option value="ready">可写入</option><option value="empty">未提取或失败</option><option value="done">已处理</option>':
    '<option value="pending">待分析</option><option value="words">缺触发词</option><option value="strength">缺推荐强度</option><option value="range">缺强度范围</option><option value="chosen">已勾选</option><option value="all">全部模型</option>';
  $('notice').textContent=v?'核对每项下方的原文。只写入勾选的空字段，自动备份。若文件在预览后有改动，将跳过整条。':
    '联网时按版本 ID、哈希或仓库名读取站点说明。仅将介绍发给 Magpie，可能消耗额度。分析不写入。';
  $('list').scrollTop=0;
  render();
}
function line(r){
 const f=r.path.replaceAll('\\','/').split('/').slice(-2).join('/');
 const title=esc(r.title||r.name), show=esc(f), enabled=candidates(r);
 const left=`<div><label class="choice">${!review?`<input type="checkbox" data-id="${r.id}" ${enabled?'':'disabled'} ${r.selected?'checked':''}>`:''}<span title="${esc(r.path)}"><b>${title}</b><small>${show}</small></span></label></div>`;
 let mid='',end='';
 if(!review){
   mid=r.need.map(k=>`<span class="tag">${k==='words'?'缺触发词':k==='strength'?'缺推荐强度':'缺强度范围'}</span>`).join('')||'<span class="muted">跳过</span>';
   if(r.online)mid+=`<small>${esc(r.online)}</small>`;
   end=`<span class="muted">${esc(r.done||r.status||(r.checked?'已分析':'待分析'))}</span>`;
 }else{
   function field(k){
     const entry=r.plan[k], info=esc(r.issues?.[k]);
     const name=k==='words'?'触发词':k==='strength'?'推荐强度':'强度范围';
     if(!entry) return `<small>${info||(r.need.includes(k)?'未提取'+name:name+' · 保留原值')}</small>`;
     if(r.done&&!r.fields.has(k))return '<small>未勾选，保留原值</small>';
     const p=entry.options?.[r.indices?.[k]??0]||entry;
     const check=r.done?'':`<input type="checkbox" data-id="${r.id}" data-kind="${k}" ${r.fields.has(k)?'checked':''}>`;
     const label=k!=='range'?name:Object.keys(p.insert).length===2?'强度范围':('只补'+('strength_min' in p.insert?'下限':'上限'));
     const choices=entry.options?.length>1&&!r.done?`<select data-option="${k}" data-id="${r.id}" aria-label="选择${name}">${entry.options.map((o,i)=>`<option value="${i}" ${i===(r.indices?.[k]??0)?'selected':''}>${esc(o.value.join(' – '))} · ${esc(o.quote)}</option>`).join('')}</select>`:'';
     return `<label class="choice">${check}<span><b>${label}　${esc(p.value.join(k==='words'?' · ':' – '))}</b><small>${esc(p.source)}　${esc(p.quote)}</small>${info?'<small class="err">'+info+'</small>':''}</span></label>${choices}`;
   }
   mid=r.err?`<span class="err">${esc(r.err)}</span>`:field('words')+`<small>${esc(r.source)}</small>`;
   if(r.evidence?.length)mid+=`<details><summary>查看强度原文</summary>${r.evidence.map(x=>'<small>${esc(x)}</small>').join('')}</details>`;
   end=r.err?'':field('strength')+field('range');
   if(!r.err&&r.plan.range&&!r.plan.strength&&!r.old?.strength)
     end+=`<small class="muted">仅补充范围，初始强度仍由 LoRA Manager 的默认值决定</small>`;
   if(r.done) end+=`<div class="ok">${esc(r.done)}</div>`;
   if(r.saveErr) end+=`<div class="err">${esc(r.saveErr)}</div>`;
 }
 return `<div class="row ${r.selected&&!review?'chosen':''}">${left}<div>${mid}</div><div>${end}</div></div>`;
}
function render(){
 const view=visible(), count=data.filter(r=>r.selected&&candidates(r)).length, jobs=chosenJobs();
 const total=Math.max(1,Math.ceil(view.length/60));
 page=Math.max(0,Math.min(page,total-1));
 $('pick').classList.toggle('active',!review);$('review').classList.toggle('active',review);
 $('pages').textContent=(page+1)+' / '+total;
 $('prev').disabled=page===0;$('next').disabled=page===total-1;
 $('counts').textContent=`${view.length} 条 · 全库 ${data.length}`;
 $('review').disabled=busy||!data.some(r=>r.checked);
 $('online').disabled=busy||review;
 for(const id of ['reload','pick','filter','query','close']) $(id).disabled=busy;
 $('list').inert=busy;
 if(!fatal) $('list').innerHTML=view.slice(page*60,page*60+60).map(line).join('')||`<div class="empty">${busy?'正在处理…':!data.length?'没有读到 LoRA，请在模型库加载完成后重新扫描。':'当前筛选下没有项目'}</div>`;
 const avail=view.filter(review?pending:candidates);
 const some=avail.some(r=>review?r.fields.size:r.selected);
 $('all').checked=!!avail.length&&avail.every(r=>review?Object.keys(r.plan).every(k=>r.fields.has(k)||r.plan[k].manual)&&r.fields.size:r.selected);
 $('all').indeterminate=some&&!$('all').checked;$('all').disabled=busy||!avail.length;
 $('allText').textContent=review?'全选明确项，歧义项需单选':'全选筛选结果';
 $('go').textContent=review?`写入勾选项（${jobs.length}）`:`分析并预览（${count}）`;
 $('go').disabled=busy||(review&&readonly)||!(review?jobs.length:count);
 $('undo').hidden=!history.length||busy;
}
function setBusy(b,analyze=false){
 busy=b;$('progress').hidden=!b;$('progress').removeAttribute('value');
 $('stop').hidden=!analyze;$('stop').disabled=false;render();
}
async function scan(paths=[]) {
 if(busy)return;
 if((history.length||data.some(r=>pending(r)))&&!confirm('重新扫描会清空本次预览和面板撤销记录，磁盘备份仍保留。继续吗？'))return;
 data=[];history=[];session='';fatal=false;setBusy(true);tell('正在读取 LoRA Manager 已收录的模型介绍…');
 try{
   const v=await call('list');session=v.session;$('model').textContent=v.group;readonly=!!v.readonly;
   $('guard').textContent=(v.guard||'')+(v.kept?' · 本次运行已拦截 '+v.kept+' 次字段变更':'');
   $('guard').classList.toggle('err',readonly);
   const selected=new Set(paths.map(norm));
   data=v.rows.map(r=>({...r,selected:!!r.need.length&&selected.has(norm(r.path)),search:norm([r.path,r.title,r.name].join(' ')),plan:{},fields:new Set()}));
   data.sort((a,b)=>Number(b.selected)-Number(a.selected)||a.name.localeCompare(b.name,'zh-CN'));
   const n=data.filter(candidates).length;
   tell(paths.length?`从右键选择了 ${data.filter(r=>r.selected).length} 项 · 可分析 ${n} 项`:`可分析 ${n} 项 · 已跳过 ${data.length-n} 项`);
 }catch(e){fatal=true;$('list').innerHTML='<div class="empty err">'+esc(e.message)+'</div>';tell('读取失败，请检查插件后重新扫描',true)}
 setBusy(false);tab(false);
 if(paths.length){$('filter').value=data.some(r=>r.selected)?'chosen':'all';render()}
}
function open(paths=[]){
 if(!dlg.open)dlg.showModal();
 if(!session||paths.length)scan(paths);
}
async function analyze(){
 const queue=data.filter(r=>r.selected&&candidates(r));if(!queue.length||busy)return;
 const shown=new Set(visible());
 const outside=queue.filter(r=>!shown.has(r)).length;
 if((queue.length>1||outside)&&!confirm(`将发送 ${queue.length} 份模型介绍到 ${$('model').textContent}，可能消耗额度。${outside?'其中 '+outside+' 项在当前筛选之外。':''}仅分析，不写入。继续吗？`))return;
 stopped=false;setBusy(true,true);let n=0;
 $('progress').max=queue.length;$('progress').value=0;
 for(const r of queue){
   if(stopped)break;
   tell(`${n+1} / ${queue.length}　${r.name}`);
   try{
     const v=await call('analyze',{id:r.id,online:$('online').checked});
     r.plan=v.proposal;r.ticket=v.ticket;r.source=v.source;r.issues=v.issues;r.evidence=v.evidence;
     r.indices=Object.fromEntries(Object.keys(r.plan).map(k=>[k,0]));
     r.fields=new Set(Object.keys(r.plan).filter(k=>!r.plan[k].manual));r.err='';
   }
   catch(e){r.err=e.message}
   r.checked=true;r.selected=false;$('progress').value=++n;
   if(n>=3&&queue.slice(n-3,n).every(it=>it.err)){stopped=true;break}
 }
 setBusy(false);tab(true);
 tell(`${stopped?'已停止 · ':''}分析 ${n} 项 · 已勾选 ${chosenJobs().length} 项 · 失败 ${queue.slice(0,n).filter(r=>r.err).length} 项`);
}
async function persist(undo=false){
 if(busy)return;
 const items=chosenJobs();
 if(!undo&&(!items.length||items.length>5000)){tell('请每次提交 1–5000 项',true);return}
 if(!confirm(undo?'将还原上次成功写入且此后未修改的元数据，继续吗？':`仅给 ${items.length} 个模型补全 ${items.reduce((n,i)=>n+i.fields.length,0)} 项。包含当前筛选外的勾选项，继续吗？`))return;
 setBusy(true);tell(undo?'正在还原备份…':'正在备份并补全缺失项…');
 try{
   const v=await call(undo?'undo':'apply',undo?{batch:history.at(-1)}:{items});
   const byId=new Map(data.map(r=>[r.id,r]));let saved=0;
   for(const hit of v.results){const r=byId.get(hit.id);if(hit.ok){r.done=hit.message;r.saveErr='';saved++}else r.saveErr=hit.message}
   if(undo){if(saved===v.results.length)history.pop()}else if(saved)history.push(v.batch);
   tell(`${undo?'已撤销':'已补全'} ${saved} 项 · 跳过 ${v.results.length-saved} 项。${v.warning||'关闭后按 F5 刷新模型库。'}`,!!v.warning);
 }catch(e){tell(e.message,true)}
 setBusy(false);tab(true);
}
$('launch').onclick=()=>open();$('close').onclick=()=>dlg.close();
dlg.oncancel=e=>{if(busy)e.preventDefault()};
dlg.addEventListener('keydown',e=>e.stopPropagation());
$('reload').onclick=()=>scan();$('pick').onclick=()=>tab(false);$('review').onclick=()=>tab(true);
$('filter').onchange=$('query').oninput=()=>{page=0;$('list').scrollTop=0;render()};
$('prev').onclick=()=>{page--;$('list').scrollTop=0;render()};
$('next').onclick=()=>{page++;$('list').scrollTop=0;render()};
$('go').onclick=()=>review?persist():analyze();$('undo').onclick=()=>persist(true);
$('stop').onclick=()=>{stopped=true;$('stop').disabled=true};
$('all').onchange=e=>{
 for(const r of visible()){
   if(review&&pending(r)) r.fields=new Set(e.target.checked?Object.keys(r.plan).filter(k=>!r.plan[k].manual||r.fields.has(k)):[]);
   if(!review&&candidates(r))r.selected=e.target.checked;
 }
 render();
};
$('list').onchange=e=>{
 const input=e.target, r=data.find(r=>r.id===input.dataset.id);if(!r||busy)return;
 if(review&&input.dataset.option){r.indices[input.dataset.option]=Number(input.value);r.fields.add(input.dataset.option);render();return}
 if(review){if(input.checked)r.fields.add(input.dataset.kind);else r.fields.delete(input.dataset.kind)}
 else r.selected=input.checked;render();
};
if(standalone){open();return}
// Classic LoRA Manager's virtualized selection set includes off-screen cards.
let current='';
document.addEventListener('contextmenu',e=>{current=e.target.closest?.('.model-card')?.dataset.filepath||''},true);
function addMenu(bulk){
 const menu=document.getElementById(bulk?'bulkContextMenu':'loraContextMenu');
 const ref=menu?.querySelector('[data-action="enrich-hf-llm'+(bulk?'-bulk':'')+'"]');
 if(!ref||menu.querySelector('[data-alaxee-fill]'))return;
 const el=document.createElement('div');el.className='context-menu-item';el.dataset.alaxeeFill='yes';
 el.innerHTML='<i class="fas fa-wand-magic-sparkles"></i> <span>从介绍补全缺失项</span>';
 el.addEventListener('click',async e=>{
   e.stopImmediatePropagation();menu.style.display='none';menu.classList.remove('visible','show');
   let paths=current?[current]:[];
   if(bulk){
     try{const {state}=await import('/loras_static/js/state/index.js');paths=[...state.selectedModels]}
     catch{paths=[]}
     if(!paths.length)paths=[...document.querySelectorAll('.model-card.selected')].map(n=>n.dataset.filepath).filter(Boolean);
   }
   open(paths);
 },true);
 ref.after(el);
}
addMenu(false);addMenu(true);
})();
