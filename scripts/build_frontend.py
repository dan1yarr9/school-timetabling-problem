"""Verify evidence, copy immutable paper/data, and build the Vite instrument."""
import shutil
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from benchmark import synchronize
from datasets import revised_bundle
import json


def prepare():
    synchronize(check=True)
    public = ROOT/'frontend/public'
    public.mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'frontend/data.json', public/'data.json')
    revised = revised_bundle()
    (public/'revised.json').write_text(json.dumps(revised, ensure_ascii=False, separators=(',', ':'))+'\n')
    shutil.copyfile(ROOT/'docs/final paper.pdf', public/'paper.pdf')


def build():
    prepare()
    vite = ROOT/'frontend/node_modules/vite/bin/vite.js'
    if not vite.exists():
        raise ValueError('Run npm ci --prefix frontend before starting the application')
    subprocess.run(['node', str(vite), 'build'], cwd=ROOT/'frontend', check=True)


if __name__ == '__main__':
    prepare() if '--prepare' in sys.argv else build()
