"""Verify evidence, copy immutable paper/data, and build the Vite instrument."""
import shutil
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'src'))
from benchmark import synchronize
from datasets import revised_bundle
from scripts.school_pilot import prepare_school_pilot
import json


def paper_index():
    """Section pages for interface links, checked against the distributed PDF."""
    from scripts.prepare_paper import build
    context = json.loads((ROOT/'src/paper_context.json').read_text(encoding='utf-8'))
    current = build(ROOT)
    if context != current:
        raise ValueError('src/paper_context.json is stale; run scripts/prepare_paper.py')
    keys = ('source', 'version', 'sha256', 'page_count', 'sections', 'anchors')
    return {key: context[key] for key in keys}


def prepare():
    synchronize(check=True)
    public = ROOT/'frontend/public'
    public.mkdir(exist_ok=True)
    shutil.copyfile(ROOT/'frontend/data.json', public/'data.json')
    revised = revised_bundle()
    (public/'revised.json').write_text(json.dumps(revised, ensure_ascii=False, separators=(',', ':'))+'\n')
    shutil.copyfile(ROOT/'docs/final paper.pdf', public/'paper.pdf')
    (public/'paper-index.json').write_text(json.dumps(paper_index(), ensure_ascii=False, separators=(',', ':'))+'\n')
    prepare_school_pilot(ROOT, public)


def build():
    prepare()
    vite = ROOT/'frontend/node_modules/vite/bin/vite.js'
    if not vite.exists():
        raise ValueError('Run npm ci --prefix frontend before starting the application')
    subprocess.run(['node', str(vite), 'build'], cwd=ROOT/'frontend', check=True)


if __name__ == '__main__':
    prepare() if '--prepare' in sys.argv else build()
