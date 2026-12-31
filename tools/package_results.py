"""Make an offline ZIP and check a clean extraction, including the scoring records."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.extended import audit
from verify import read, require, sha


def included():
    for file in ('README.md','requirements.txt','bench.py','verify.py','.gitignore'):
        yield ROOT/file
    for base in ('assets','experiments','protocol','report','results','sim','tools'):
        for file in sorted((ROOT/base).rglob('*')):
            if (not file.is_file() or '__pycache__' in file.parts
                    or file.name.startswith('.') or file.name=='preview.html'
                    or file.suffix in ('.zip','.pyc')):
                continue
            require(not file.is_symlink(),file)
            yield file


def check_links(root):
    for page in root.rglob('*.md'):
        for target in re.findall(r'\]\(([^)]+)\)',page.read_text()):
            if '://' in target or target.startswith('#'):
                continue
            path=(page.parent / target.split('#')[0]).resolve()
            require(path.is_relative_to(root) and path.exists(),f'{page}: {target}')


def package(dest):
    data=audit()
    require(data==read(ROOT/'results/summary.json'), 'Regenerate exported evidence')
    page=(ROOT/'report/index.html').read_text()
    info=json.loads(page.split('<script id="content" type="application/json">')[1].split('</script>')[0])
    require(info['source']==(ROOT/'sim/policy.py').read_text() and info['blind'],'Report policy')
    require(info['stats']==data['test'] and info['extra']['upstream']==data['upstream']
            and info['extra']['stress8']==data['stress8'],'Stale report')
    require(info['paired']['summary']==data['contrasts'],'Stale training contrasts')
    base=ROOT.name
    files=list(included())
    index={p.relative_to(ROOT).as_posix():sha(p) for p in files}
    manifest=''.join(f'{h}  {name}\n' for name,h in sorted(index.items()))
    with zipfile.ZipFile(dest,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name in index:
            z.write(ROOT/name,base+'/'+name)
        z.writestr(base+'/SHA256SUMS',manifest)
    with tempfile.TemporaryDirectory(prefix='piper-check-zip-') as tmp:
        root=(Path(tmp)/base).resolve()
        with zipfile.ZipFile(dest,'r') as z:
            require(z.testzip() is None,'Archive CRC error')
            z.extractall(tmp)
        for name,h in index.items():
            require(sha(root/name)==h,name)
        check_links(root)
        subprocess.run([sys.executable,'-B','tools/extended.py'],cwd=root,
                       stdout=subprocess.DEVNULL,check=True)
    print('Verified archive:',dest,'files',len(index)+1,'bytes',dest.stat().st_size)
    print('Archive SHA-256',sha(dest))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,default=ROOT.parent/(ROOT.name+'-results.zip'))
    args=parser.parse_args()
    package(args.output)
