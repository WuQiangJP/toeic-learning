#!/usr/bin/env python3
"""把 public/ 静态文件注入 worker.mjs，产出 dist/worker-bundle.mjs。"""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / 'public'
OUT = ROOT / 'dist' / 'worker-bundle.mjs'

CT = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'application/javascript; charset=utf-8',
    '.json': 'application/json; charset=utf-8',
    '.svg': 'image/svg+xml',
    '.png': 'image/png',
    '.ico': 'image/x-icon',
    '.txt': 'text/plain; charset=utf-8',
}


def main():
    assets = {}
    for f in sorted(PUBLIC.rglob('*')):
        if not f.is_file():
            continue
        rel = '/' + f.relative_to(PUBLIC).as_posix()
        ct = CT.get(f.suffix, 'application/octet-stream')
        assets[rel] = {'ct': ct, 'body': f.read_text(encoding='utf-8')}

    # 静态资源版本号：内容哈希，避免重新部署后浏览器拿到旧 JS/CSS
    ver = hashlib.sha256(
        (assets['/app.js']['body'] + assets['/styles.css']['body']).encode()
    ).hexdigest()[:8]
    html = assets['/index.html']['body']
    html = html.replace('href="/styles.css"', f'href="/styles.css?v={ver}"')
    html = html.replace('src="/app.js"', f'src="/app.js?v={ver}"')
    assets['/index.html']['body'] = html

    src = (ROOT / 'worker.mjs').read_text(encoding='utf-8')
    marker = re.search(r'const ASSETS = \{\};', src)
    if not marker:
        raise SystemExit('worker.mjs 中未找到 ASSETS 占位行')
    src = src.replace('const ASSETS = {};', 'const ASSETS = ' + json.dumps(assets, ensure_ascii=False) + ';', 1)

    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(src, encoding='utf-8')
    total = sum(len(a['body']) for a in assets.values())
    print(f'bundle: {OUT} ({OUT.stat().st_size:,} bytes, {len(assets)} assets, 版本 v={ver})')
    for k, v in assets.items():
        print(f'  {k:24s} {v["ct"]:38s} {len(v["body"]):>8,} chars')


if __name__ == '__main__':
    main()
