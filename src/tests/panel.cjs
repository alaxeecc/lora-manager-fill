const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict');
const code=fs.readFileSync(require('node:path').join(__dirname,'../lm_missing_fields/client.js'),'utf8');
const elements={};
function elem(id){return elements[id]??={id,value:'',disabled:false,hidden:false,textContent:'',classList:{toggle(){}},removeAttribute(){},addEventListener(){},showModal(){this.open=true}}}
const shadow={getElementById:elem,querySelector:elem};
let i=0,done=false;
const c={
  document:{getElementById(){},createElement:()=>({attachShadow:()=>shadow}),body:{append(){}}},
  confirm:()=>true,location:{pathname:'/api/lm-fill/panel'},
  fetch:async(url,opts)=>{
    const body=JSON.parse(opts.body);
    const response=v=>({ok:true,json:async()=>v});
    if(url.endsWith('/list'))return response({session:'s',group:'group/smart-split',guard:'保护',rows:[{id:'1',path:'D:/x.safetensors',name:'x',need:['strength'],online:'Civitai'}]});
    if(url.endsWith('/analyze')){
       assert.equal(body.online,true);i++;
       const options=[.65,.75].map(v=>({value:[v],quote:'<example>'+v,insert:{strength:v},manual:true}));
       return response({ticket:'ticket',source:'test',evidence:['<img>'],proposal:{strength:{...options[0],options}}});
    }
    if(url.endsWith('/apply')){
       assert.deepEqual(body.items,[{id:'1',ticket:'ticket',fields:['strength'],indices:{strength:1}}]);
       done=true;return response({results:[{id:'1',ok:true,message:'已补全'}],batch:'B'})
    }
  }
};
(async()=>{
  vm.runInNewContext(code,c);
  await new Promise(r=>setImmediate(r));
  assert.equal(elem('guard').textContent,'保护');
  elem('filter').value='pending';elem('online').checked=true;
  elem('all').onchange({target:{checked:true}});
  await elem('go').onclick();
  assert.equal(i,1);
  elem('filter').value='all';
  elem('all').onchange({target:{checked:true}});
  assert(elem('go').disabled);
  assert(elem('list').innerHTML.includes('&lt;example&gt;'));
  elem('list').onchange({target:{value:'1',dataset:{option:'strength',id:'1'}}});
  assert(!elem('go').disabled);
  await elem('go').onclick();assert(done);
  console.log('Panel scan/select/online/ambiguous choice/confirm PASS')
})().catch(e=>{console.error(e);process.exitCode=1})
