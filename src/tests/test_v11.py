import asyncio, contextlib, io, json, os, sys, tempfile, threading, unittest
from unittest.mock import AsyncMock,patch
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from lm_missing_fields import fields as f, storage as st, guard, online, bridge
from test_fill import Library

def review(t,m=None,a=None):
    return f.review(m or {},[('本地',t)],a or {})[0]

class Extract(unittest.TestCase):
    def test_report(self):
        text="Strength: 0.75 recommended.\nTrigger: none."
        p,issues,_=f.review({},[('local',text)],{})
        self.assertIn("无需",issues['words'])
        self.assertEqual(set(p),{'strength'})
        self.assertEqual(f.tips(f.merge({},p,['strength'])),{'strength':.75})
    def test_forms(self):
        for line in ['Strength: 70% - 90%','强度：７０％～９０％','I use it at 0.7 to 0.9','Weight **0.7–0.9**','works best between 0.7 and 0.9']:
            self.assertEqual(review(line)['range']['value'],[.7,.9],line)
        self.assertEqual(review('建议使用：75%')['strength']['value'],[.75])
        for line in ['CLIP strength: 0.5','CFG 5, steps: 8','strength above 0.7','Do not use strength 1.0','strength: 0.7 to 0.6']:
            self.assertNotIn('strength',review(line))
    def test_scenarios(self):
        p=review('Portrait strength: 0.8\nFull body strength: 0.6')
        self.assertTrue(p['strength']['manual'])
        self.assertEqual([v['value'] for v in p['strength']['options']],[[.8],[.6]])
    def test_no_invented_endpoint(self):
        p=review('Strength: 0.6-0.9',{},dict(strength=.6,strength_quote='Strength: 0.6'))
        self.assertNotIn('strength',p)
        self.assertEqual(p['range']['value'],[.6,.9])
    def test_already_present(self):
        for old in [0,1,'0.5']:
            self.assertNotIn('strength',review('strength: 0.7',{'usage_tips':{'strength':old}}))
        self.assertNotIn('strength',review('strength: 0.7',{'usage_tips':{'strength_min':.8}}))
        self.assertNotIn('strength',review('strength: 0.7',{'usage_tips':{'strength_range':'0.8-0.9'}}))
    def test_combination(self):
        p=review('strength: .8\nweight: .9-1')
        self.assertTrue(p['range']['manual'])
        with self.assertRaises(f.Refuse):f.merge({},p,['strength','range'])
    def test_untrusted(self):
        self.assertFalse(review('description',{},dict(strength=.7,strength_quote='Strength: 0.7')))
        self.assertFalse(review('strength: .5',{'usage_tips':'{'}))
    def test_ai_is_authoritative_after_success(self):
        p,issues,evidence=f.review({},[('local','Strength: 0.8')],{},allow_fallback=False)
        self.assertNotIn('strength',p)
        self.assertIn('未找到',issues['strength'])
        self.assertEqual(evidence,['local · Strength: 0.8'])

    def test_trained_words_label_is_recognized(self):
        for label in ('Trained words', 'TrainedWords', 'Activation tokens'):
            text=f'{label}: my_style_token'
            answer={'words':['my_style_token'],'word_quote':text}
            plan,_,_=f.review({},[('local',text)],answer,allow_fallback=False)
            self.assertEqual(plan['words']['value'],['my_style_token'],label)

    def test_no_trigger_limit_is_not_treated_as_no_trigger(self):
        self.assertFalse(f.NO_WORD.search('没有触发词限制，作者允许自行设置'))
        self.assertFalse(f.NO_WORD.search('无触发词限制，作者允许自行设置'))
        self.assertFalse(f.NO_WORD.search('No trigger restrictions, use any token'))
        self.assertTrue(f.NO_WORD.search('没有专用触发词'))
    def test_civitai_recommendation_wording(self):
        text='推荐权重 0.5–1.0，建议从 0.8 开始。无需专用触发词。 Recommended weight 0.5–1.0. Start at 0.8. No trigger word required.'
        answer={'strength':.8,'strength_quote':'推荐权重 0.5–1.0，建议从 0.8 开始',
                'range':[.5,1.0],'range_quote':'推荐权重 0.5–1.0，建议从 0.8 开始'}
        plan,issues,_=f.review({'usage_tips':'{}'},[('Civitai 版本 3524188',text)],answer,allow_fallback=False)
        self.assertEqual(plan['strength']['value'],[.8])
        self.assertEqual(plan['range']['value'],[.5,1.0])
        self.assertNotIn('words',plan)
    def test_manual(self):
        old={'usage_tips':'{"strength":0,"clip_strength":0.22}', 'civitai':{'trainedWords':['local']}}
        new={'usage_tips':'{"strength":0.8,"clip_strength":0.9}', 'civitai':{'trainedWords':['server'],'id':7}}
        v=guard.protect(old,new)
        self.assertEqual(v['usage_tips'],old['usage_tips'])
        self.assertEqual(v['civitai'],{'trainedWords':['local'],'id':7})
        self.assertEqual(guard.protect(old,v),v)
        self.assertEqual(guard.protect({'usage_tips':'{'},new)['usage_tips'],'{')

class Net(unittest.IsolatedAsyncioTestCase):
    def test_civitai_reference_variants(self):
        expected=('3524188','3088251','','')
        variants=[
            {'source_url':'https://civitai.red/models/3088251?modelVersionId=3524188'},
            {'civitai_url':'https://civitai.com/models/3088251?modelVersionId=3524188'},
            {'civitai':{'url':'https://civitai.red/models/3088251?modelVersionId=3524188'}},
            {'civitai':{'modelVersionId':3524188,'modelId':3088251}},
            {'civitai':{'version_id':'3524188','model_id':'3088251'}},
            {'metadata':json.dumps({'pageUrl':'See https://civitai.red/models/3088251?modelVersionId=3524188.'})},
            {'CIVITAI':{'MODELVERSIONID':'3524188','MODELID':'3088251'}},
        ]
        for metadata in variants:
            self.assertEqual(online.refs(metadata),expected,metadata)
            self.assertEqual(online.source(metadata),'Civitai')

    def test_civitai_case_insensitive_query_and_nested_version(self):
        self.assertEqual(online.refs({'url':'https://civitai.red/models/3088251?modelversionid=3524188'}),
                         ('3524188','3088251','',''))
        self.assertEqual(online.refs({'civitai':{'model':{'id':3088251},'modelVersion':{'id':3524188}}}),
                         ('3524188','3088251','',''))

    async def test_civitai_page_url_uses_version_endpoint(self):
        fake=AsyncMock(side_effect=[
            json.dumps(dict(id=3524188,modelId=3088251,description='Weight: 0.5-1.0')),
            json.dumps(dict(id=3088251,description='Asian body')),
        ])
        sources,msg=await online.supplement({}, {'civitai':{'url':'https://civitai.red/models/3088251?modelVersionId=3524188'}}, fake)
        self.assertTrue(sources)
        self.assertIn('已读取',msg)
        self.assertEqual(fake.await_args_list[0].args[1],online.CV+'/model-versions/3524188')

    async def test_civitai_model_only_uses_model_endpoint(self):
        fake=AsyncMock(return_value=json.dumps(dict(id=3088251,description='Weight: 0.5-1.0')))
        sources,msg=await online.supplement({}, {'civitai':{'modelId':3088251}}, fake)
        self.assertTrue(sources)
        self.assertEqual(fake.await_args.args[1],online.CV+'/models/3088251')

    async def test_id(self):
        fake=AsyncMock(side_effect=[json.dumps(dict(id=7,modelId=3,trainedWords=['SPECIAL'])),json.dumps(dict(id=3,description='<b>Strength: 0.75</b>'))])
        sources,msg=await online.supplement({},dict(civitai={'id':7}),fake)
        plan=f.review({},sources,{})[0]
        self.assertEqual(plan['words']['value'],['SPECIAL'])
        self.assertEqual(plan['strength']['value'],[.75])
        self.assertEqual(fake.await_args_list[0][0][1],online.CV+'/model-versions/7')
    async def test_hash(self):
        sha='12'*32
        fake=AsyncMock(return_value=json.dumps({'id':7,'modelId':3,'description':'Weight: 1','files':[{'hashes':{'SHA256':'23'*32}}]}))
        data,reason=await online.supplement({},dict(sha256=sha),fake)
        self.assertFalse(data)
        self.assertIn('哈希',reason)
        self.assertTrue(fake.await_args.args[1].endswith('by-hash/'+sha))
    async def test_hf(self):
        fake=AsyncMock(return_value='Weight: 0.4')
        m={'hf_url':'https://huggingface.co/example/repo/blob/main/File.safetensors?token=secret'}
        sources,_=await online.supplement({},m,fake)
        self.assertEqual(fake.await_args.args[1],'https://huggingface.co/example/repo/raw/main/README.md')
        self.assertTrue(f.review(m,sources,{})[0]['strength']['manual'])
        for url in ['https://huggingface.co.not-real/a/b','file:///a/b','http://localhost/a/b','https://huggingface.co/../x']:
            self.assertFalse(online.source({'source_url':url}))
    async def test_network_down(self):
        sources,msg=await online.supplement({},dict(civitai={'id':7}),AsyncMock(side_effect=asyncio.TimeoutError()))
        self.assertFalse(sources)
        self.assertIn('超时',msg)

    async def test_safe_redirect_hosts(self):
        self.assertTrue(online._trusted_host('huggingface.co'))
        self.assertTrue(online._trusted_host('cdn-lfs.huggingface.co'))
        self.assertTrue(online._trusted_host('cas-bridge.xethub.hf.co'))
        self.assertFalse(online._trusted_host('huggingface.co.evil.example'))
        self.assertFalse(online._trusted_host('example.com'))

class Native(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.d=tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        root=Path(self.d.name)
        self.lib=Library(root)
        self.file=self.lib.add('Demo',{'civitai':{'id':7},'notes':'private'})
        self.record=self.lib.models[0]
        self.backup=patch.object(st,'backup_root',lambda:root/'backup')
        self.backup.start()
        self.addCleanup(self.backup.stop)
        lock=self.lib.sync
        path=self.file
        class Writer:
            @staticmethod
            def _metadata_payload(metadata):return metadata.copy()
            @staticmethod
            def _save_metadata_sync(model,metadata):
                _metadata_save_lock=lambda x:lock
                resolve_metadata_path=lambda x:path
                with _metadata_save_lock(model):
                    resolve_metadata_path(model).write_text(json.dumps(Writer._metadata_payload(metadata)))
                return True
        # Use a module with the same save protocol as the real writer.
        mm=SimpleNamespace(MetadataManager=Writer,resolve_metadata_path=lambda x:path,_metadata_save_lock=lambda x:lock)
        self.writer=Writer
        self.assertTrue(guard.install_writer(mm))
        self.assertTrue(guard.install_writer(mm))
        class Fetch:
            async def fetch(self,data):
                await asyncio.to_thread(Writer._save_metadata_sync,'Demo',data)
                return data
        guard.wrap_auto(Fetch,'fetch')
        self.fetch=Fetch().fetch
        self.api=bridge.Service(lambda:self.lib,AsyncMock(return_value={
            'words':['MyStyle'], 'word_quote':'Trigger words: MyStyle',
            'strength':.75, 'strength_quote':'Strength: 0.75 recommended.'
        }))
    async def analyze(self):
        state=await self.api.run('list',{})
        row=state['rows'][0]
        self.assertTrue(row['need'])
        self.s=state['session']
        fake=AsyncMock(return_value=([('Civitai 版本 7','Strength: 0.75 recommended.\nTrigger words: MyStyle')],'OK'))
        with patch.object(online,'supplement',fake):
            val=await self.api.run('analyze',dict(session=self.s,id=row['id'],online=True))
        self.item=dict(id=row['id'],ticket=val['ticket'],fields=list(val['proposal']))
        return val
    async def apply(self):
        return (await self.api.run('apply',dict(session=self.s,items=[self.item])))['results'][0]['ok']
    async def test_ai_then_refresh(self):
        await self.analyze()
        self.assertTrue(await self.apply())
        data=await self.fetch({'usage_tips':'{"strength":1}', 'civitai':{'trainedWords':['overwrite'],'modelId':1}})
        self.assertEqual(f.tips(data),{'strength':.75})
        self.assertEqual(data['civitai'],dict(trainedWords=['MyStyle'],modelId=1))
        self.assertEqual(json.loads(self.file.read_text()),data)
        self.assertFalse(guard.automatic.get())
    async def test_refresh_then_ai(self):
        await self.fetch({'usage_tips':'{"clip_strength":0.1}', 'civitai':{'id':7,'trainedWords':['remote']}})
        await self.analyze()
        self.assertEqual(self.item['fields'],['strength'])
        self.assertTrue(await self.apply())
        m=json.loads(self.file.read_text())
        self.assertEqual(m['civitai']['trainedWords'],['remote'])
        self.assertEqual(f.tips(m),{'strength':.75,'clip_strength':.1})
    async def test_race(self):
        await self.analyze()
        data={'usage_tips':'{"strength":1}', 'civitai':{'id':7,'trainedWords':['x']}}
        await self.fetch(data)
        self.assertFalse(await self.apply())
        self.assertEqual(json.loads(self.file.read_text()),data)
    async def test_parallel(self):
        await self.analyze()
        native={'usage_tips':'{"strength":1}', 'civitai':{'id':7,'trainedWords':['from_native']}}
        applied,_=await asyncio.gather(self.apply(),self.fetch(native))
        data=json.loads(self.file.read_text())
        self.assertEqual(data['civitai']['trainedWords'],['MyStyle'] if applied else ['from_native'])
        self.assertEqual(f.tips(data)['strength'],.75 if applied else 1)
    async def test_manual_save(self):
        await self.analyze()
        self.assertTrue(await self.apply())
        data={'usage_tips':'{"strength":0.1}', 'civitai':{'trainedWords':['manual']}}
        await asyncio.to_thread(self.writer._save_metadata_sync,'Demo',data)
        self.assertEqual(json.loads(self.file.read_text()),data)
