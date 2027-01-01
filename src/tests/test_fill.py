import os, sys, json, unittest, copy, io, tempfile, contextlib, threading
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from aiohttp import web
from aiohttp.test_utils import TestClient,TestServer
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lm_missing_fields import fields as f, storage as st, bridge as b
import setup_lm

WORD='触发词 / Trigger Word: MJAR_Style'
RANGE='推荐 LoRA 强度 / Recommended LoRA Weight: 0.8–1.0'
BASE={'modelDescription':f'<p>{WORD}</p><p>{RANGE}</p>',
      'civitai':{'name':'Krea2 Raw','model':{'description':'portrait'},'images':[{'url':'https://example.invalid/x'}]},
      'usage_tips':'{"clip_skip":2,"clip_strength":0}', 'notes':'private memo','tags':['manual'],'other':{'custom':True}}
ANS={'words':['MJAR_Style'],'range':[.8,1],'word_quote':WORD,'range_quote':RANGE}
def propose(m,a=ANS):
    return f.proposal(m,f.description(m),a)

class FieldTests(unittest.TestCase):
    def test_pure(self):
        m=copy.deepcopy(BASE)
        p=propose(m)
        out=f.merge(m,p,['words','range'])
        self.assertEqual(m,BASE)
        self.assertEqual(out['civitai'].pop('trainedWords'),['MJAR_Style'])
        self.assertEqual(json.loads(out.pop('usage_tips')),dict(clip_skip=2,clip_strength=0,strength_min=.8,strength_max=1))
        self.assertEqual(out,{k:v for k,v in m.items() if k!='usage_tips'})

    def test_manual_word_protected(self):
        for a in [{'trainedWords':['keep']},{'trainedWords':'keep'}, {'triggerWords':['keep']}, {'noTriggerWordsNeeded':True}]:
            m=dict(BASE,civitai=a)
            self.assertNotIn('words',propose(m))
        self.assertNotIn('words',propose(dict(BASE,trainedWords=['edit'])))
        self.assertNotIn('words',propose(dict(BASE,description='无需触发词')))

    def test_bad_tips_never_replaced(self):
        for x in ['{bad','[]','{"strength_min":0.8,"strength_min":0.5}',{'strength_max':'oops'},
                  {'strength_range':'0.9-1'}, {'strength_min':0}, {'strength_max':0.97},{'strength':0}]:
            m=dict(BASE,usage_tips=x)
            self.assertNotIn('range',propose(m))
            self.assertEqual(f.merge(m,propose(m),['words'])['usage_tips'],x)

    def test_partial_and_default(self):
        for k,v,other,endpoint in [('strength_min','0.80','strength_max',1),('strength_max',1,'strength_min',.8)]:
            m=dict(BASE,usage_tips={k:v,'strength':.83,'foo':'bar'})
            p=propose(m)
            self.assertEqual(p['range']['insert'],{other:endpoint})
            got=f.merge(m,p,['range'])
            self.assertEqual(got['usage_tips'],{k:v,other:endpoint,'strength':.83,'foo':'bar'})
            self.assertEqual(got['civitai'],BASE['civitai'])

    def test_grounding(self):
        self.assertEqual(propose(BASE,dict(ANS,words=['MJAR'],range=[.6,1.0])),{})
        self.assertEqual(propose(BASE,dict(ANS,word_quote='Trigger X',range_quote='Strength: 0.8-1')), {})
        self.assertNotIn('range',propose(BASE,dict(ANS,range=[1])))
        self.assertNotIn('range',propose(BASE,dict(ANS,range=[1,.8])))
        self.assertNotIn('words',propose(BASE,dict(ANS,words=['X'])))
        self.assertEqual(f.description({'notes':'secret','civitai':{'images':[1]}}),'')
        self.assertEqual(f.description({'civitai':{'model':{'description':'one <script>alert(0)</script> two'}}}),'one two')

    def test_source_locations(self):
        for source in ({'civitai':{'description':WORD}},{'civitai':{'model':{'description':WORD}}},{'modelDescription':WORD},{'description':WORD}):
            self.assertEqual(list(propose(source)),['words'])

    def test_english_and_CN(self):
        for rg in ('LoRA weight 0.8 ~ 1','权重：0.8 至 1.0','Strength: 0.8-1.0','strength .8 to 1'):
            p=propose({'modelDescription':rg},dict(ANS,range_quote=rg))
            self.assertIn('range',p,rg)

    def test_install(self):
        with tempfile.TemporaryDirectory() as d,contextlib.redirect_stdout(io.StringIO()):
            home=Path(d)/'ComfyUI'
            lm=home/'custom_nodes'/'manager'/'py'
            (lm/'services').mkdir(parents=True)
            (lm/'lora_manager.py').write_text('#existing')
            (home/'main.py').touch()
            (lm/'services'/'llm_service.py').touch()
            setup_lm.main(d)
            setup_lm.main(home)
            addon=home/'custom_nodes'/setup_lm.NAME
            self.assertTrue((addon/'client.js').exists())
            (addon/'fields.py').write_text('# local edits')
            setup_lm.main(home)
            self.assertNotEqual((addon/'fields.py').read_text(),'# local edits')
            manual=list((home/'lm_fill_disabled').glob('manual-*/lm_missing_fields/fields.py'))
            self.assertEqual(len(manual),1)
            self.assertEqual(manual[0].read_text(),'# local edits')
            setup_lm.main(home,True)
            self.assertFalse(addon.exists())
            self.assertEqual((lm/'lora_manager.py').read_text(),'#existing')
            self.assertIn('# local edits',[p.read_text() for p in (home/'lm_fill_disabled').rglob('fields.py')])


class Library:
    def __init__(self,root):
        self.root=root
        self.settings=dict(llm_provider='custom',llm_api_base='http://127.0.0.1:3425/v1',llm_model='group/smart-split',llm_api_key='local-test')
        self.sync=threading.Lock()
        self.refreshed=[]
        self.models=[]
    def add(self,name,m):
        p=self.root/(name+'.safetensors')
        p.write_bytes(b'placeholder')
        self.models.append(str(p))
        j=self.sidecar(str(p))
        j.write_text(json.dumps(m,ensure_ascii=False),encoding='utf8')
        return j
    async def library(self):
        return self,[self.root.resolve()],self.models
    def sidecar(self,model):return Path(model).with_suffix('.metadata.json')
    def lock(self,path):return self.sync
    async def refresh(self,scanner,model):
        self.refreshed.append(model)
        return True


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.lib=Library(self.root)
        self.file=self.lib.add('东亚绮梦',BASE)
        self.origin=self.file.read_bytes()
        self.calls=[]
        async def gateway(req):
            body=await req.json()
            self.calls.append((body,req.headers.get('Authorization')))
            return web.json_response({'choices':[{'message':{'content':json.dumps(ANS)}}]})
        gw=web.Application()
        gw.router.add_post('/v1/chat/completions',gateway)
        self.gw=TestServer(gw)
        await self.gw.start_server()
        self.patch1=patch.object(b,'GATEWAY',str(self.gw.make_url('/v1/chat/completions')))
        self.patch2=patch.object(st,'backup_root',lambda:self.root/'bck')
        self.patch1.start();self.patch2.start()
        app=web.Application()
        async def page(request):return web.Response(text='<body>LoRA Manager</body>',content_type='text/html')
        app.router.add_get('/loras',page)
        app.router.add_get('/checkpoints',page)
        b.mount(app,b.Service(lambda:self.lib))
        self.c=TestClient(TestServer(app))
        await self.c.start_server()
        self.head={'Origin':str(self.c.make_url('/')).rstrip('/'),'X-LM-Fill':'1'}
    async def asyncTearDown(self):
        await self.c.close();await self.gw.close()
        self.patch1.stop();self.patch2.stop();self.tmp.cleanup()
    async def post(self,action,**kw):
        resp=await self.c.post(b.API+'/'+action,json=kw,headers=self.head)
        val=await resp.json()
        self.assertEqual(resp.status,200,val)
        return val
    async def preview(self):
        info=await self.post('list')
        self.assertNotIn('local-test',str(info))
        self.assertNotIn('private memo',str(info))
        self.assertEqual(len(self.calls),0)
        session=info['session']
        items=[]
        for row in info['rows']:
            if row['need']:
                res=await self.post('analyze',session=session,id=row['id'])
                if res['proposal']:
                    items.append(dict(id=row['id'],ticket=res['ticket'],fields=list(res['proposal'])))
        return session,items

    async def test_api_loop(self):
        self.lib.add('已补',dict(BASE,civitai={'trainedWords':['mine']},usage_tips='{"strength_max":0.8,"strength_min":0}'))
        self.lib.add('空白',{'notes':WORD})
        partial=self.lib.add('仅权重',dict(BASE,civitai={'trainedWords':['my']},usage_tips='{"strength_min":0.8}'))
        sess,items=await self.preview()
        # Every candidate is sent to the model. Some valid AI responses can
        # still contain no writeable field, so the number of calls may exceed
        # the number of proposed writes.
        self.assertGreaterEqual(len(self.calls),len(items))
        for req,k in self.calls:
            self.assertEqual(k,'Bearer local-test')
            self.assertEqual(req['model'],'group/smart-split')
            self.assertNotIn(str(self.root),str(req))
            self.assertNotIn('private memo',str(req))
        self.assertEqual(self.origin,self.file.read_bytes())
        saved=await self.post('apply',session=sess,items=items)
        self.assertTrue(all(row['ok'] for row in saved['results']))
        self.assertEqual(len(self.lib.refreshed),len(items))
        p=json.loads(partial.read_bytes())
        self.assertEqual(p['civitai']['trainedWords'],['my'])
        self.assertEqual(json.loads(p['usage_tips']),{'strength_min':.8,'strength_max':1})
        self.assertIn(self.origin,[x.read_bytes() for x in (self.root/'bck').rglob('*.bak')])
        partial.write_text('{"new":"my later edit"}')
        undo=await self.post('undo',session=sess,batch=saved['batch'])
        self.assertEqual([r['ok'] for r in undo['results']],[True,False])
        self.assertEqual(self.file.read_bytes(),self.origin)
        self.assertEqual(json.loads(partial.read_bytes()),{'new':'my later edit'})
        self.assertEqual(Path(self.lib.models[0]).read_bytes(),b'placeholder')

    async def test_approval(self):
        sess,items=await self.preview()
        items[0].update(fields=['range'],value='replace')
        await self.post('apply',session=sess,items=items)
        self.assertEqual(json.loads(self.file.read_bytes())['civitai'],BASE['civitai'])
        second=await self.post('apply',session=sess,items=items)
        self.assertFalse(second['results'][0]['ok'])

    async def test_stale_or_forged(self):
        sess,items=await self.preview()
        bad=await self.post('apply',session=sess,items=[dict(items[0],ticket='wrong')])
        self.assertFalse(bad['results'][0]['ok'])
        self.file.write_text('{"changed":1}')
        bad=await self.post('apply',session=sess,items=items)
        self.assertFalse(bad['results'][0]['ok'])
        self.assertEqual(self.file.read_text(),'{"changed":1}')

    async def test_backup_failed(self):
        sess,items=await self.preview()
        (self.root/'bck').write_text('occupied')
        result=await self.post('apply',session=sess,items=items)
        self.assertFalse(result['results'][0]['ok'])
        self.assertEqual(self.file.read_bytes(),self.origin)

    async def test_bad_data(self):
        self.file.write_text('{"x":1,"x":2}')
        self.assertFalse((await self.post('list'))['rows'][0]['need'])
        self.file.write_text('bad JSON')
        self.assertFalse((await self.post('list'))['rows'][0]['need'])

    async def test_page_and_auth(self):
        for url,wanted in (('/loras',True),('/checkpoints',False),(b.API+'/panel',True)):
            r=await self.c.get(url)
            self.assertEqual(b.API+'/client.js' in await r.text(),wanted)
        resp=await self.c.post(b.API+'/list',json={},headers={**self.head,'Origin':'https://example.org'})
        self.assertEqual(resp.status,403)
        self.lib.settings['llm_api_base']='https://example.org/v1'
        with self.assertRaises(f.Refuse): b.config(self.lib)
        self.assertFalse(self.calls)

    def test_gateway_block_content_is_supported(self):
        self.assertEqual(b.message_text([{'type':'text','text':'{"words":['},
                                         {'type':'text','text':'"MJAR_Style"]}'}]),
                         '{"words":["MJAR_Style"]}')


if __name__=='__main__':unittest.main()

