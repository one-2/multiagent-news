import shutil
import subprocess
from pathlib import Path

import pytest


def test_theme_toggle_persists_and_follows_system():
    node = shutil.which('node')
    if not node:
        pytest.skip('Node is needed to exercise the theme script')
    theme = Path(__file__).parents[1] / 'scripts' / 'pages_theme.js'
    script = r'''
const fs = require('fs'), vm = require('vm'), source = fs.readFileSync(process.argv[1], 'utf8');
let stored = null, onReady, onClick, onChange, text = '';
let button = {hidden:true, set textContent(s){text=s}, setAttribute(){}, addEventListener(n,f){onClick=f}};
let document = {documentElement:{dataset:{}}, getElementById(){return button}, addEventListener(n,f){onReady=f}};
let media = {matches:true, addEventListener(n,f){onChange=f}};
let storage = {getItem(){return stored},setItem(k,v){stored=v}};
function load(){ vm.runInNewContext(source,{document,window:{matchMedia(){return media}},localStorage:storage}); onReady(); }
load();
if (document.documentElement.dataset.theme !== 'dark' || text !== 'Light mode' || button.hidden) throw Error('system preference');
onClick();
if (stored !== 'light' || document.documentElement.dataset.theme !== 'light' || text !== 'Dark mode') throw Error('toggle');
onChange({matches:true});
if (document.documentElement.dataset.theme !== 'light') throw Error('manual preference overridden');
document.documentElement.dataset.theme = ''; load();
if (document.documentElement.dataset.theme !== 'light') throw Error('saved preference');
'''
    subprocess.run([node, '-e', script, str(theme)], check=True)
