/* Functional test of in-memory list/selection logic. No DOM, filesystem changes or network. */
'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const code=fs.readFileSync(path.join(__dirname,'../lm_missing_fields/client.js'),'utf8');
const part=(a,b)=>code.slice(code.indexOf(a),code.indexOf(b,code.indexOf(a)));
const rows=[
  {id:'a',name:'绮梦',title:'<B>',path:'Krea2/a',need:['range','words'],search:'krea2/绮梦',selected:false,plan:{},fields:new Set()},
  {id:'b',name:'其他',path:'b',need:[],search:'b',selected:false,plan:{},fields:new Set()},
  {id:'c',name:'其他模型',path:'c',need:['words'],search:'c',selected:true,plan:{},fields:new Set()}];
const filters={filter:{value:'pending'},query:{value:''}};
const ctx={data:rows,review:false,$:key=>filters[key]};
vm.createContext(ctx);
vm.runInContext([part('const esc=', 'let data='), part('const candidates=', 'function tab('),part('function line(', 'function render()')].join('\n'),ctx);
assert.deepEqual(Array.from(ctx.visible(),r=>r.id),['a','c']);
filters.query.value='绮梦';
assert.deepEqual(Array.from(ctx.visible(),r=>r.id),['a']);
filters.query.value='';
filters.filter.value='chosen';
assert.deepEqual(Array.from(ctx.visible(),r=>r.id),['c']);
assert.ok(ctx.line(rows[0]).includes('&lt;B&gt;'));
ctx.review=true;
rows[0].evidence=['local · Strength: <0.8>'];
assert.ok(ctx.line(rows[0]).includes('Strength: &lt;0.8&gt;'));
assert.ok(!ctx.line(rows[0]).includes('${esc(x)}'));
const a=rows[0];
a.plan={words:{value:['TriggerABC'],quote:'Trigger: TriggerABC'},range:{value:[.8,1],quote:'推荐权重 0.8-1',insert:{strength_max:1}}};
a.checked=true;a.ticket='test';a.fields.add('range');
filters.filter.value='ready';
assert.deepEqual(Array.from(ctx.visible(),r=>r.id),['a']);
assert.ok(ctx.line(a).includes('只补上限'));
assert.deepEqual(JSON.parse(JSON.stringify(ctx.chosenJobs())),[{id:'a',ticket:'test',fields:['range']}]);
a.done='已补全';
assert.equal(ctx.chosenJobs().length,0);
assert.ok(ctx.line(a).includes('未勾选，保留原值'));
console.log('PASS - search, filters, escaping, partial approvals and completed jobs');
