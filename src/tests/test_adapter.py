"""Offline adapter and corruption-guard tests, using an isolated fake plugin."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch, AsyncMock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lm_missing_fields import storage as st, fields as f, bridge as b


class AdapterTests(unittest.IsolatedAsyncioTestCase):
    async def test_existing_manager_and_centralized_cache(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root).resolve()
            folder=root/'lora'
            folder.mkdir()
            model=folder/'sample.safetensors'
            model.write_bytes(b'dummy')
            sidecar=root/'central'/'sample.metadata.json'
            sidecar.parent.mkdir()
            sidecar.write_text('{"modelDescription":"Trigger word: Demo_S","usage_tips":"{}"}',encoding='utf8')
            payload=json.loads(sidecar.read_bytes())
            scanner=SimpleNamespace(get_model_roots=lambda:[folder],
                get_cached_data=AsyncMock(return_value=SimpleNamespace(raw_data=[{'file_path':str(model)}])),
                update_single_model_cache=AsyncMock(return_value=True))
            registry=SimpleNamespace(get_lora_scanner=AsyncMock(return_value=scanner))
            settings=dict(llm_provider='custom',llm_api_base='http://127.0.0.1:3425/v1/',
                          llm_model='group/smart-split',llm_api_key='dummy')
            mod=SimpleNamespace(LoraManager=object,ServiceRegistry=registry)
            modules={'fake.py.lora_manager':mod, 'fake.py.services.settings_manager':SimpleNamespace(
                get_settings_manager=lambda:settings),'fake.py.utils.metadata_manager':SimpleNamespace(
                MetadataManager=SimpleNamespace(load_metadata_payload=AsyncMock(return_value=payload))),
                'fake.py.utils.sidecar_paths':SimpleNamespace(get_metadata_path=lambda _:str(sidecar))}
            with patch.dict(sys.modules,modules):
                lm=st.Manager()
                self.assertEqual(b.config(lm),('group/smart-split','dummy'))
                sc,roots,paths=await lm.library()
                rows,idx=st.library_rows(lm,roots,paths)
                self.assertEqual(len(rows),1)
                self.assertEqual(idx[rows[0]['id']][1],sidecar)
                self.assertTrue(await lm.refresh(sc,paths[0]))
                sc.update_single_model_cache.assert_awaited_once_with(str(model),str(model),payload)

    async def test_library_accepts_common_cache_path_shapes(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root).resolve()
            folder=root/'lora'; folder.mkdir()
            model=folder/'sample.safetensors'; model.write_bytes(b'dummy')
            sidecar=model.with_suffix('.metadata.json')
            sidecar.write_text('{"modelDescription":"Trigger word: Demo"}',encoding='utf8')
            for key in ('file_path','filepath','filePath','model_path','path'):
                entry={key:str(model)}
                scanner=SimpleNamespace(get_model_roots=lambda:[folder],
                    get_cached_data=AsyncMock(return_value=SimpleNamespace(raw_data=[entry])))
                registry=SimpleNamespace(get_lora_scanner=AsyncMock(return_value=scanner))
                mod=SimpleNamespace(LoraManager=object,ServiceRegistry=registry)
                modules={'fake.py.lora_manager':mod,
                    'fake.py.services.settings_manager':SimpleNamespace(get_settings_manager=lambda:{}),
                    'fake.py.utils.metadata_manager':SimpleNamespace(get_metadata_path=lambda _:str(sidecar)),
                    'fake.py.utils.sidecar_paths':SimpleNamespace(get_metadata_path=lambda _:str(sidecar))}
                with patch.dict(sys.modules,modules):
                    lm=st.Manager()
                    _,_,paths=await lm.library()
                self.assertEqual(paths,[str(model)],key)

    async def test_library_accepts_path_keyed_cache(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root).resolve(); folder=root/'lora'; folder.mkdir()
            model=folder/'sample.safetensors'; model.write_bytes(b'dummy')
            scanner=SimpleNamespace(get_model_roots=lambda:[folder],
                get_cached_data=AsyncMock(return_value={str(model):{'name':'sample'}}))
            registry=SimpleNamespace(get_lora_scanner=AsyncMock(return_value=scanner))
            mod=SimpleNamespace(LoraManager=object,ServiceRegistry=registry)
            modules={'fake.py.lora_manager':mod,
                'fake.py.services.settings_manager':SimpleNamespace(get_settings_manager=lambda:{}),
                'fake.py.utils.metadata_manager':SimpleNamespace(),
                'fake.py.utils.sidecar_paths':SimpleNamespace()}
            with patch.dict(sys.modules,modules):
                lm=st.Manager(); _,_,paths=await lm.library()
            self.assertEqual(paths,[str(model)])

    def test_negative_control(self):
        for text in ('无需触发词', 'No trigger words needed', 'Trigger word: None'):
            self.assertIn('words',f.missing({},text))
        self.assertNotIn('range',f.missing({'usage_tips':'{"strength_min":0,"strength_max":1}'},''))
        text='LoRA strength: 0.55-0.8, CLIP 0.8-1.0'
        self.assertEqual(f.proposal({},text,dict(range=[.55,.8],range_quote=text)),{})
        self.assertEqual(f.proposal({},'Weight 0.8',dict(range=[.8,1],range_quote='Weight 0.8')),{})

    def test_only_send_descriptions(self):
        text=f.description({'civitai':{'description':'<p>Trigger: Something</p><a href="http://example.org">more</a>'},
                            'notes':'private','tags':['test'],'file_path':'folder/test.safetensors',
                            'modelDescription':'<img src="file:///a">Weight: 0.5 ~ 1.0'})
        req=f.data_for_ai(text,['words','range'])
        self.assertEqual(set(req),{'need','description'})
        self.assertEqual(req['description'],'Trigger: Something\nmore\n\nWeight: 0.5 ~ 1.0')

    def test_confirmed_empty_fields_are_not_repeated(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root).resolve()
            folder=root/'loras'; folder.mkdir()
            model=folder/'sample.safetensors'; model.write_bytes(b'dummy')
            sidecar=root/'meta'/'sample.metadata.json'; sidecar.parent.mkdir()
            sidecar.write_text(json.dumps({'modelDescription':'A style with no author settings.'}),encoding='utf8')
            manager=SimpleNamespace(sidecar=lambda _:sidecar)
            with patch.object(st,'backup_root',lambda:root/'backup'), patch.object(st,'comfy_root',lambda:root):
                rows,indexed=st.library_rows(manager,[folder],[str(model)])
                self.assertEqual(set(rows[0]['need']),{'words','strength','range'})
                raw,m=st.load_meta(sidecar)
                st.mark_no_data(sidecar,raw,m,['words','strength'])
                rows,indexed=st.library_rows(manager,[folder],[str(model)])
                self.assertEqual(set(rows[0]['need']),{'words','strength','range'})
                self.assertIn('上次 AI',rows[0]['status'])
                raw,m=st.load_meta(sidecar)
                st.mark_no_data(sidecar,raw,m,['range'])
                rows,indexed=st.library_rows(manager,[folder],[str(model)])
                self.assertEqual(set(rows[0]['need']),{'words','strength','range'})
                self.assertIn('重新分析',rows[0]['status'])
                sidecar.write_text(json.dumps({'modelDescription':'A changed description.'}),encoding='utf8')
                rows,indexed=st.library_rows(manager,[folder],[str(model)])
                self.assertEqual(set(rows[0]['need']),{'words','strength','range'})

    def test_rule_revision_invalidates_empty_cache(self):
        with tempfile.TemporaryDirectory() as root:
            root=Path(root).resolve()
            sidecar=root/'sample.metadata.json'
            sidecar.write_text(json.dumps({'modelDescription':'A style.'}),encoding='utf8')
            raw,m=st.load_meta(sidecar)
            with patch.object(st,'comfy_root',lambda:root):
                st.mark_no_data(sidecar,raw,m,['words'])
                self.assertEqual(st.no_data_fields(sidecar,raw,m),{'words'})
                with patch.object(st.online,'MATCH_RULE_VERSION','civitai-test-revision'):
                    self.assertEqual(st.no_data_fields(sidecar,raw,m),set())

if __name__ == '__main__':
    unittest.main()
