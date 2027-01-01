"""Installer for the portable Windows build. Only ever creates/moves our own folder."""
from pathlib import Path
from datetime import datetime
import sys
import os
import tempfile
import shutil
import hashlib
V11={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'ae6275b9784b6477a5947ddfc6288d87b09a676030970f4e7b0096e0b5b70ce3', 'storage.py': '1b769633f2f8fd5246dc32f922f58aea9b152b71948bbd7a150a1d2c71217f43', 'client.js': '7024b9d5d15393ae147a40b2d5e4af8fa669ba0f8f28eed1107dde8fd004d0d0', 'bridge.py': '1fd693479d5e6b67caea34edab088e0641e8ec65dc6d96c53e1869f37f808ead', 'guard.py': 'e1f252c68e8eedf9d583a674ea9276175ab2375a9a537352a9232676a8d97599', 'online.py': '4304132d499a80624b6195eeae79bde66f303a37614e52ada916d6f62f13e8b4'}
V10={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': '6bad34a30c8bf3eb58b86ab1efec20f9d69b066a7672c50efd376e593b9af683', 'storage.py': 'ea29b0cfe28239db88136f6b8ca4b10a2bde4d886d9597d27b7458ab9ead38da', 'client.js': '69724cc752c4edaabc931ae610eb842b215ee8164be9975cd92016cd2acda3ff', 'bridge.py': '05d6374d28a5ec1fee1abff98816ef56eebb2788fab53502e2e401ac121e91de'}
V111={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'ae6275b9784b6477a5947ddfc6288d87b09a676030970f4e7b0096e0b5b70ce3', 'storage.py': 'ef199e1ce02bc063a7e1e8a06df5ea33a106659662d8d4e7918a617cd80b3f92', 'client.js': '41c811b2da7389731d1d77c4e96e545abd06753477502c29a6088ad7850c6cca', 'bridge.py': 'bdaf8da0a5320f0c2eb0246616846f6ff840f34baf3156457c660a17dc0daced', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': '27e0fa77f165213b9b38ce414a959de6fbed668e2a57c6159823bdce882e3d2b'}
V12={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'ae6275b9784b6477a5947ddfc6288d87b09a676030970f4e7b0096e0b5b70ce3', 'storage.py': '8a7eab47725379ad5394bec0d2ee828851be0cdd3ed1b778d425807ca3ce01f0', 'client.js': 'ec502ed1df0b820fbdf46c43e1bd661673e522dbb41efb22e73b2025cd6e8848', 'bridge.py': '3fb366f2fcf4b0b71abf2f02d3bba54da3d25db3e037cc2b660601f29f12f5a4', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': 'f6f6b39cdc7a8d61fcbee4f7fb546ca0a3c44238c2f3157abef781a6b7769092'}
V13={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'ae6275b9784b6477a5947ddfc6288d87b09a676030970f4e7b0096e0b5b70ce3', 'storage.py': '137d8db540517cda79820ce5dd275d772bad9c217bffe61a1c7aee559c869d1a', 'client.js': '1b693e412d5f7dc1783c843bfa60d09ead54fe2006cde62a5343a37ca3a66d9b', 'bridge.py': '90d14f676f864491339ba6ab3ce511d6829cb5d291be68259ff075729a651547', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': '9d8361e6a369fecaabfca218cc7d69e53f13e0949517b3a05737d57876263db0'}
V15={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'ae6275b9784b6477a5947ddfc6288d87b09a676030970f4e7b0096e0b5b70ce3', 'storage.py': '137d8db540517cda79820ce5dd275d772bad9c217bffe61a1c7aee559c869d1a', 'client.js': 'efd1a9738e0e1ac27aa2f40b19df3356079d6a86d6ed8382ab5071ed24584750', 'bridge.py': '920b8641d8fa50c147cbdd8b275a0f16711f647e85401ae0059e49946a2ee482', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': 'c7c04e4b4ecb53635eed6c44a7c5076f59c5ccc36de42bb368605ddf3a739e6c'}
V20={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'adf8ae8756a0be47ac6a693978c9520db3d0385257cfd6340ccadf4d7980ad0b', 'storage.py': '8762d1b03ffefc029104e762ca416dd46c245ee09859fadfce46903c980b3db0', 'client.js': 'f7cc1a46df8701aaa05d9d8a211c5209aafd40e07b204b08340b0e64e6310560', 'bridge.py': 'b4385e8c6a0081d692090b98aa70b5f2048866d7b3febe5330062983022810ce', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': '35ab1450a802b3297bb0493700402e286fad5598424fd9fe8f39b23289fda2da'}
V19={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'adf8ae8756a0be47ac6a693978c9520db3d0385257cfd6340ccadf4d7980ad0b', 'storage.py': '8762d1b03ffefc029104e762ca416dd46c245ee09859fadfce46903c980b3db0', 'client.js': 'ef62f0e5e79f3d914089743fefcc9c47f1385daec2eb96cb42b1e0c650dfbe6d', 'bridge.py': '4039cb0875c6765757bc98009a1361ec1ec6a47b401bc2e55094186513f2533e', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': '32ac13ee8479d56c502234324405babaecdf26955735be8503e91b6993e96d94'}
V18={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'fede3f4b86f9331fb2022a3060ea2011c140b52feebcd92bf1cb03e91c6fcd78', 'storage.py': '8762d1b03ffefc029104e762ca416dd46c245ee09859fadfce46903c980b3db0', 'client.js': '0945e5ce6420b8eef68905525c2a59a4fcaa9fdc005616deeda6b387d7fd0c64', 'bridge.py': '41104d4ed87c74116dd8bbb31a2c778785741735b4c05c5247d0dcd0931482a7', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': 'f37a3cef00d108fce631c609b3becd341981d8648c25c3c3959dc12ebae71800'}
V17={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': '8fe1d80af7c9cad4bca55375d8b820eec80387dcdb376c969d25e8e1d25b2e98', 'storage.py': '68d055f2cad98a3e9e7da3eebf2380ee6ff7d06ea8ac0ee5870ffd0c41754dd6', 'client.js': '0b33533dfe3e557b1c468ddfdb70aaa812097659a0c5b83a29bad1be488814c6', 'bridge.py': 'ccfbf17b45cf577b200140e6e914dc2d0dd9e329bb1711fbcd8754c9169c6535', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': 'af026705a46b86c17d7f81c16ff3978c494d7e055b52dd6ac927cdfa86a084b3'}
V16={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': '147cc54168ceb3bf6a1b854b3fb0b4f5c8ac5bcd73171166b8bb247cd36b5252', 'storage.py': '68d055f2cad98a3e9e7da3eebf2380ee6ff7d06ea8ac0ee5870ffd0c41754dd6', 'client.js': '63998b5135b3e38e2d7a5e57e8aab64c7dbdd0ef85fa70bdf6e58dfac53a7b0e', 'bridge.py': '76ea1fc32f62127d3ee33e1435c11ac8bd4722f0490584d3bb8366086ff31f3c', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': '8ff69168d1dbdc5f543d1ab45136c509d5b5d9727eee2e055e4d7a54a37c5cfa'}
V14={'__init__.py': 'b7f13cb18ea30d83ebbbe3e4c1a1136ffee3e86c21850f0d9ea73eff3c428ec3', 'fields.py': 'ae6275b9784b6477a5947ddfc6288d87b09a676030970f4e7b0096e0b5b70ce3', 'storage.py': '137d8db540517cda79820ce5dd275d772bad9c217bffe61a1c7aee559c869d1a', 'client.js': '3d1a4dc9a1f6a7f96b1cb87cba9fe3dee6afa9ee6bf5f1baeae8e7b8c340e671', 'bridge.py': 'c64eccd52430056d7996965ceb8c5165aac2c64d12b3592044a2d2b22781b0f8', 'guard.py': '1fdee26f7cf04cb0dc3e41e479eb46b54885243adb451114a026305b88e51fc1', 'online.py': '0b47f1c554dbba4c1487d8f810c623b68ff5e72fdcc0deb49fb2be06e7be7a14'}

NAME='lm_missing_fields'
FILES=('__init__.py','fields.py','storage.py','client.js','bridge.py','guard.py','online.py')
SOURCE=Path(__file__).resolve().parent / NAME
DEFAULT=Path(r'D:\AData\ComfyUI_windows_portable\ComfyUI')


def locate(path):
    path=Path(path)
    for p in (path,path/'ComfyUI',path.parent if path.name=='custom_nodes' else path):
        if (p/'custom_nodes').is_dir() and (p/'main.py').is_file():
            return p.resolve()
    return None


def main(path,uninstall=False):
    home=locate(path)
    if not home:
        raise ValueError('找不到 ComfyUI 的 main.py 和 custom_nodes。')
    nodes=home/'custom_nodes'
    dest=nodes/NAME
    if dest.is_symlink() or getattr(dest,'is_junction',lambda:False)():
        raise ValueError('目标为链接目录，未做改动。')
    if dest.exists() and (not dest.is_dir() or any(p.is_symlink() or getattr(p,'is_junction',lambda:False)() for p in dest.iterdir())):
        raise ValueError('扩展目录异常，已停止。')
    if uninstall:
        if not dest.is_dir():
            print('扩展尚未安装。')
            return
        if not all((dest/f).is_file() for f in V10) or 'alaxee_lm_fill_html' not in (dest/'bridge.py').read_text('utf8'):
            raise ValueError('未能确认目标是本扩展。为保护原文件，已停止。')
        stash=home/'lm_fill_disabled'/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        stash.mkdir(parents=True,exist_ok=False)
        dest.rename(stash/NAME)
        print('已移出插件目录，文件保存在',stash)
        print('重新启动 ComfyUI 后生效。不会删除备份或更改 LoRA。')
        return
    if not all((SOURCE/f).is_file() for f in FILES):
        raise ValueError('请先完整解压 ZIP，再运行 Install.cmd。')
    upgrade=False
    if dest.exists():
        if all((dest/f).is_file() and (SOURCE/f).read_bytes()==(dest/f).read_bytes() for f in FILES):
            print('已安装同版本，未改动。')
            return
        present={p.name for p in dest.iterdir()}-{'__pycache__'}
        for version,known in [('v1.3.2',V20),('v1.3.1',V19),('v1.3.0',V18),('v1.2.1',V17),('v1.2.0',V16),('v1.1.5',V15),('v1.4',V14),('v1.3',V13),('v1.2',V12),('v1.1.1',V111),('v1.1',V11),('v1.0',V10)]:
            # Extra harmless files such as README, logs or bytecode do not
            # change the published core. Preserve them with the old folder.
            if set(known).issubset(present) and all((dest/f).is_file() and hashlib.sha256((dest/f).read_bytes()).hexdigest()==sig for f,sig in known.items()):
                upgrade=version
                break
        if not upgrade:
            # A previous install may contain a user edit or a file set from a
            # locally repacked release. It is still safe to upgrade when the
            # extension identity is ours. The complete old directory is moved
            # aside before any new file is placed.
            marker=(dest/'bridge.py')
            if set(FILES).issubset(present) and marker.is_file() and 'alaxee_lm_fill_html' in marker.read_text('utf8',errors='ignore'):
                upgrade='manual'
        if not upgrade:
            raise ValueError('现有目录不是可识别的 LoRA Manager Fill 扩展，已保留原目录。请手动核对。')
    candidates=[p for p in nodes.iterdir() if p.is_dir() and not p.name.endswith('.disabled')
                and (p/'py'/'lora_manager.py').is_file() and (p/'py'/'services'/'llm_service.py').is_file()]
    if len(candidates)!=1:
        raise ValueError('此 ComfyUI 里未找到唯一的 LoRA Manager（含 AI 功能），请检查插件目录。')
    print('已找到 LoRA Manager',candidates[0])
    stage=Path(tempfile.mkdtemp(prefix='.lm_fill_stage_',dir=home))
    try:
        for f in FILES:
            p=SOURCE/f
            if f.endswith('.py'):
                compile(p.read_bytes(),str(p),'exec')
            shutil.copy2(p,stage/f)
            if p.read_bytes()!=(stage/f).read_bytes():
                raise IOError('复制校验失败')
        old=None
        if upgrade:
            stash=home/'lm_fill_disabled'/datetime.now().strftime(upgrade+'-%Y%m%d-%H%M%S-%f')
            stash.mkdir(parents=True,exist_ok=False)
            old=stash/NAME
            dest.rename(old)
            print(upgrade+' 扩展整体保存在',old)
        try:
            if dest.exists():raise FileExistsError(dest)
            stage.rename(dest)
        except BaseException:
            if old and not dest.exists():old.rename(dest)
            raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
    print('v1.3.2 安装完成',dest)
    print('请完全退出并重启 ComfyUI，打开 http://127.0.0.1:8188/loras 后按 Ctrl+F5。')
    print('备用入口 http://127.0.0.1:8188/api/lm-fill/panel')


if __name__=='__main__':
    try:
        base=locate(os.environ.get('COMFY_HOME') or DEFAULT)
        if not base:
            base=input('请输入 ComfyUI 文件夹路径，再按回车：').strip().strip('"')
        main(base,'--uninstall' in sys.argv)
    except Exception as exc:
        print('未完成，',exc)
        sys.exit(1)

