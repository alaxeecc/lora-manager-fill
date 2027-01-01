import asyncio, json, os, unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from lm_missing_fields import guard,storage,fields

def resolve_metadata_path(path):
    return str(path)

def environment(threaded):
    class Writer:
        @staticmethod
        async def save_metadata(path,metadata):
            dst=resolve_metadata_path(path)
            with open(dst+'.tmp','w') as out:json.dump(metadata,out)
            os.replace(dst+'.tmp',dst)
            return True
    if threaded:
        @staticmethod
        def sync(path,metadata):
            dst=resolve_metadata_path(path)
            with open(dst+'.tmp','w') as out:json.dump(metadata,out)
            os.replace(dst+'.tmp',dst)
            return True
        @staticmethod
        async def save(path,metadata):
            return await asyncio.to_thread(Writer._save_metadata_sync,path,metadata)
        Writer._save_metadata_sync=sync
        Writer.save_metadata=save
    return SimpleNamespace(MetadataManager=Writer,resolve_metadata_path=resolve_metadata_path)

class Compat(unittest.IsolatedAsyncioTestCase):
    async def test_both_protocols(self):
        for threaded in [True,False]:
            mm=environment(threaded)
            self.assertTrue(guard.install_writer(mm))
            self.assertTrue(guard.install_writer(mm))
            class Fetch:
                async def fetch_and_update_model(self,path,data):
                    return await mm.MetadataManager.save_metadata(path=path,metadata=data)
            self.assertTrue(guard.wrap_auto(Fetch,'fetch_and_update_model'))
            with TemporaryDirectory() as d:
                p=Path(d)/'demo.metadata.json'
                obj=SimpleNamespace(mm=mm)
                self.assertIs(storage.Manager.lock(obj,p),guard.compat_lock(str(p)))
                before={'notes':'mine','usage_tips':{'strength':0},'civitai':{'trainedWords':['safe']}}
                self.assertTrue(await mm.MetadataManager.save_metadata(p,before))
                updated={'notes':'online','usage_tips':{'strength':1},'civitai':{'trainedWords':['new'],'id':1}}
                self.assertTrue(await Fetch().fetch_and_update_model(p,updated))
                self.assertEqual(updated,json.loads(p.read_bytes()))
                self.assertEqual(updated['notes'],'mine')
                self.assertEqual(updated['civitai'],dict(trainedWords=['safe'],id=1))
                self.assertEqual(updated['usage_tips']['strength'],0)
                await mm.MetadataManager.save_metadata(p,{'notes':'manual'})
                self.assertEqual(json.loads(p.read_bytes())['notes'],'manual')
                p.write_bytes(b'broken')
                with self.assertRaises(fields.Refuse):
                    await Fetch().fetch_and_update_model(p,updated)
                self.assertEqual(p.read_bytes(),b'broken')
                self.assertFalse(guard.automatic.get())

    def test_unknown_async_save_fails_closed(self):
        mm=environment(False)
        async def unfamiliar(path,metadata):
            dst=resolve_metadata_path(path)
            await asyncio.sleep(0)
            with open(dst+'.tmp','w') as out:json.dump(metadata,out)
            os.replace(dst+'.tmp',dst)
        mm.MetadataManager.save_metadata=staticmethod(unfamiliar)
        self.assertFalse(guard.install_writer(mm))
        self.assertFalse(hasattr(mm,'_lm_fill_lock'))

    def test_enable_status(self):
        for mode in ('fetch','save','ok'):
            mm=environment(True)
            class Fetch:
                async def fetch_and_update_model(self):pass
            if mode=='fetch':del Fetch.fetch_and_update_model
            if mode=='save':del mm.MetadataManager._save_metadata_sync
            manager=SimpleNamespace(mm=mm,package='dummy',ops=None)
            module=SimpleNamespace(MetadataSyncService=Fetch)
            with patch.object(guard,'ready',False),patch.object(guard,'status',''),patch.object(storage,'Manager',return_value=manager),patch.object(guard.importlib,'import_module',return_value=module):
                guard.enable()
                self.assertEqual(guard.ready,mode=='ok')
                self.assertIn(dict(fetch='读取原生获取接口',save='检查保存接口',ok='兼容写锁')[mode],guard.status)
