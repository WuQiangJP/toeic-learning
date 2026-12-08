#!/usr/bin/env python3
"""Deploy the TOEIC vocabulary app to Cloudflare Workers and D1.

The script reads account credentials from a local file outside this
repository. Never commit that file, a token, a session secret, or a password.

Usage:
  python3 deploy.py            # full deployment
  python3 deploy.py --verify   # verification only
"""
import hashlib
import json
import os
import re
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SECRET_DIR = Path.home() / '.hermes' / 'secrets'
TOKEN_FILE = SECRET_DIR / 'cloudflare-api-token.txt'
SESSION_FILE = SECRET_DIR / 'toeic-session-secret.txt'

SCRIPT_NAME = 'toeic-word-checkin'
DB_NAME = 'toeic-word-checkin'
COMPATIBILITY_DATE = '2026-11-01'

FUNCTIONS_API = 'https://api.cloudflare.com/client/v4'


def read_creds():
    text = TOKEN_FILE.read_text(encoding='utf-8')
    acct = None
    token = None
    for line in text.splitlines():
        if ':' in line:
            k, v = line.split(':', 1)
            k, v = k.strip().lower(), v.strip()
            if 'account id' in k:
                acct = v
            elif 'token' in k:
                token = v
    if not acct or not token:
        sys.exit('凭据文件缺少 Account ID 或 API Token')
    return acct, token


class API:
    def __init__(self, token):
        self.token = token

    def req(self, method, path, body=None):
        url = FUNCTIONS_API + path
        data = json.dumps(body).encode() if body is not None else None
        headers = {'Authorization': 'Bearer ' + self.token}
        if data:
            headers['Content-Type'] = 'application/json'
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.load(resp)
        except urllib.error.HTTPError as e:
            payload = e.read().decode('utf-8', 'replace')
            try:
                return json.loads(payload)
            except Exception:
                return {'success': False, 'errors': [{'message': payload[:400]}]}


def sql_quote(s: str) -> str:
    return "'" + str(s).replace("'", "''") + "'"


def d1_query(api, acct, db_id, sql):
    r = api.req('POST', f'/accounts/{acct}/d1/database/{db_id}/query', {'sql': sql})
    if not r.get('success'):
        raise RuntimeError(f'D1 查询失败: {str(r.get("errors"))[:500]}\nSQL: {sql[:200]}')
    return r.get('result') or []


def ensure_database(api, acct):
    r = api.req('GET', f'/accounts/{acct}/d1/database')
    if not r.get('success'):
        raise RuntimeError(f'查询 D1 列表失败: {r.get("errors")}')
    for db in r['result']:
        if db.get('name') == DB_NAME:
            print(f'D1 已存在: {db["uuid"]}')
            return db['uuid']
    r = api.req('POST', f'/accounts/{acct}/d1/database', {'name': DB_NAME})
    if not r.get('success'):
        raise RuntimeError(f'创建 D1 失败: {r.get("errors")}')
    print(f'D1 已创建: {r["result"]["uuid"]}')
    return r['result']['uuid']


def apply_schema(api, acct, db_id):
    schema = (ROOT / 'schema.sql').read_text(encoding='utf-8')
    # 先去掉整行注释，再按分号拆分，避免注释行连带的语句被整体跳过
    lines = [ln for ln in schema.splitlines() if not ln.strip().startswith('--')]
    stmts = [s.strip() for s in '\n'.join(lines).split(';') if s.strip()]
    for stmt in stmts:
        d1_query(api, acct, db_id, stmt)
    print(f'schema 应用完成（{len(stmts)} 条）')


def seed_words(api, acct, db_id):
    words = json.loads((ROOT / 'words.json').read_text(encoding='utf-8'))
    rows = d1_query(api, acct, db_id, 'SELECT COUNT(*) AS n FROM words')
    count = rows[0]['results'][0]['n'] if rows and rows[0].get('results') else 0
    if count == len(words):
        print(f'词库已是最新（{count} 词），跳过灌入')
        return
    # 数量不一致 → 重建词表；有学习记录时拒绝，避免孤儿记录
    rec = d1_query(api, acct, db_id, 'SELECT COUNT(*) AS n FROM records')
    rec_count = rec[0]['results'][0]['n'] if rec and rec[0].get('results') else 0
    if rec_count:
        raise SystemExit(f'存在 {rec_count} 条学习记录，词表重建需要先迁移 word_id，已中止')
    d1_query(api, acct, db_id, 'DELETE FROM words')
    chunk = 40
    inserted = 0
    for i in range(0, len(words), chunk):
        part = words[i:i + chunk]
        values = ','.join(
            f'({i + j + 1},{sql_quote(w["word"])},{sql_quote(w["phonetic"])},{sql_quote(w["meaning"])},'
            f'{sql_quote(w["example"])},{sql_quote(w["topic"])})'
            for j, w in enumerate(part)
        )
        sql = f'INSERT INTO words (id, word, phonetic, meaning, example, topic) VALUES {values}'
        d1_query(api, acct, db_id, sql)
        inserted += len(part)
    print(f'词库重灌完成：{inserted} 词（原 {count}）')


DEMO_FILE = SECRET_DIR / 'toeic-demo-password.txt'
DEMO_EMAIL = os.environ.get('TOEIC_DEMO_EMAIL', '').strip().lower()


def demo_password():
    """Local demonstration password; never commit it."""
    if DEMO_FILE.exists():
        s = DEMO_FILE.read_text().strip()
        if len(s) >= 12:
            return s
    SECRET_DIR.mkdir(parents=True, exist_ok=True)
    s = secrets.token_urlsafe(12)
    DEMO_FILE.write_text(s)
    os.chmod(DEMO_FILE, 0o600)
    return s


def seed_demo_user(api, acct, db_id):
    """Create a demo account only when TOEIC_DEMO_EMAIL is explicitly set."""
    if not DEMO_EMAIL:
        print('Demo account seeding skipped: TOEIC_DEMO_EMAIL is not set.')
        return
    password = demo_password()
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac('sha256', password.encode(), bytes.fromhex(salt), 100000, dklen=32)
    now = time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime()) + 'Z'
    sql = (
        "INSERT OR REPLACE INTO users (id, email, name, pass_hash, salt, streak, last_checkin, created_at) VALUES ("
        f"{sql_quote('demo-admin-0001')},{sql_quote(DEMO_EMAIL)},{sql_quote('Demo user')},"
        f"{sql_quote(dk.hex())},{sql_quote(salt)},0,NULL,{sql_quote(now)})"
    )
    d1_query(api, acct, db_id, sql)
    print(f'Demo account ready for {DEMO_EMAIL}; its password remains local.')


def ensure_session_secret():
    if SESSION_FILE.exists():
        s = SESSION_FILE.read_text().strip()
        if len(s) >= 32:
            return s
    SECRET_DIR.mkdir(parents=True, exist_ok=True)
    s = secrets.token_hex(32)
    SESSION_FILE.write_text(s)
    os.chmod(SESSION_FILE, 0o600)
    return s


def deploy_worker(api, acct, db_id, bundle: bytes):
    boundary = '----toeic' + str(int(time.time()))
    parts = []

    def part(name, filename, ctype, data):
        head = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"'
        if filename:
            head += f'; filename="{filename}"'
        head += f'\r\nContent-Type: {ctype}\r\n\r\n'
        parts.append(head.encode() + data + b'\r\n')

    meta = json.dumps({
        'main_module': 'worker-bundle.mjs',
        'compatibility_date': COMPATIBILITY_DATE,
        'bindings': [{'type': 'd1', 'name': 'DB', 'database_id': db_id}],
    }).encode()
    part('metadata', None, 'application/json; charset=utf-8', meta)
    part('worker-bundle.mjs', 'worker-bundle.mjs', 'application/javascript+module', bundle)
    body = b''.join(parts) + f'--{boundary}--\r\n'.encode()

    url = f'{FUNCTIONS_API}/accounts/{acct}/workers/scripts/{SCRIPT_NAME}'
    req = urllib.request.Request(
        url, data=body, method='PUT',
        headers={'Authorization': 'Bearer ' + api.token,
                 'Content-Type': f'multipart/form-data; boundary={boundary}'})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            r = json.load(resp)
            print('Worker 部署:', resp.status, '| success:', r.get('success'), '| etag:', r.get('result', {}).get('etag'))
    except urllib.error.HTTPError as e:
        print('Worker 部署失败:', e.code, e.read().decode()[:800])
        raise


def set_secret(api, acct, name, value):
    # PUT /workers/scripts/{name}/secrets 接受 JSON {name,text,type}
    r = api.req('PUT', f'/accounts/{acct}/workers/scripts/{SCRIPT_NAME}/secrets',
                {'name': name, 'text': value, 'type': 'secret_text'})
    ok = r.get('success')
    print(f'secret {name}:', '已设置' if ok else f'失败 {str(r.get("errors"))[:200]}')
    if not ok:
        raise RuntimeError(f'设置 secret 失败: {r.get("errors")}')
    return ok


def enable_subdomain(api, acct):
    """启用 workers.dev 路由（API 上传的脚本默认不暴露到 workers.dev，访问会 1042）。"""
    r = api.req('GET', f'/accounts/{acct}/workers/scripts/{SCRIPT_NAME}/subdomain')
    cur = r.get('result') or {}
    if cur.get('enabled'):
        print('workers.dev 路由已启用')
        return
    r = api.req('POST', f'/accounts/{acct}/workers/scripts/{SCRIPT_NAME}/subdomain', {'enabled': True})
    print('workers.dev 路由:', '已启用' if r.get('success') else f'启用失败 {str(r.get("errors"))[:200]}')


def verify(acct, db_id):
    api = API(read_creds()[1])
    r = api.req('GET', f'/accounts/{acct}/workers/subdomain')
    subdomain = (r.get('result') or {}).get('subdomain')
    if not subdomain:
        raise RuntimeError('Could not read the workers.dev account subdomain')
    base = f'https://{SCRIPT_NAME}.{subdomain}.workers.dev'
    print(f'\n===== Verification: {base} =====')
    import http.client
    from urllib.parse import urlparse

    u = urlparse(base)

    def call(method, path, body=None, cookie=None):
        conn = http.client.HTTPSConnection(u.hostname, timeout=60)
        headers = {'User-Agent': 'deploy-verify'}
        if body is not None:
            headers['Content-Type'] = 'application/json'
        if cookie:
            headers['Cookie'] = cookie
        conn.request(method, path, json.dumps(body) if body is not None else None, headers)
        resp = conn.getresponse()
        data = resp.read()
        hdrs = dict(resp.getheaders())
        conn.close()
        try:
            return resp.status, json.loads(data), hdrs
        except Exception:
            return resp.status, data.decode('utf-8', 'replace')[:120], hdrs

    # 0) 首页
    st, body, _ = call('GET', '/')
    print(f'[1] GET / -> {st} {"(HTML 正常)" if st == 200 and "<html" in str(body) else "异常: " + str(body)[:100]}')

    # 1) 注册一个测试账号
    ts = int(time.time())
    email = f'test{ts}@toeic-test.local'
    st, r, h = call('POST', '/api/register', {'email': email, 'password': 'test123456', 'name': '验收账号'})
    cookie = None
    for k, v in h.items():
        if k.lower() == 'set-cookie':
            cookie = v.split(';')[0]
    print(f'[2] POST /api/register -> {st} success={str(r)[:80]}')

    # 2) 首页数据
    st, r, _ = call('GET', '/api/home', cookie=cookie)
    print(f'[3] GET /api/home -> {st} totalWords={r.get("totalWords")} remainNew={r.get("remainNew")} goal={r.get("goal")}')

    # 3) 每日词
    st, r, _ = call('GET', '/api/daily', cookie=cookie)
    nw = len(r.get('newWords') or [])
    pool = len(r.get('pool') or [])
    print(f'[4] GET /api/daily -> {st} newWords={nw} pool={pool} 首个={r["newWords"][0]["word"] if nw else "无"}')

    # 4) 答对第一个词
    if nw:
        wid = r['newWords'][0]['id']
        st, r, _ = call('POST', '/api/answer', {'wordId': wid, 'correct': True}, cookie)
        print(f'[5] POST /api/answer(correct) -> {st} todayLearned={r.get("todayLearned")} streak={r.get("streak")} checked={r.get("checked")}')
        # 5) 复习流量验证
        st, r, _ = call('GET', '/api/daily', cookie=cookie)
        print(f'[6] 再次 GET /api/daily -> {st} newWords={len(r.get("newWords") or [])} drill={len(r.get("drill") or [])} reviews={len(r.get("reviews") or [])}')

    # 7) 未登录访问
    st, r, _ = call('GET', '/api/home')
    print(f'[7] GET /api/home(未登录) -> {st} {r if isinstance(r, str) else r}')

    # 8) 错误密码限流前校验
    st, r, _ = call('POST', '/api/login', {'email': email, 'password': 'wrong-pass'})
    print(f'[8] POST /api/login(错误密码) -> {st}')

    # 清理测试账号
    API_TOKEN = read_creds()[1]
    api = API(API_TOKEN)
    uid = None
    r2 = d1_query(api, acct, db_id, f"SELECT id FROM users WHERE email='{email}'")
    if r2 and r2[0].get('results'):
        uid = r2[0]['results'][0]['id']
    if uid:
        d1_query(api, acct, db_id, f"DELETE FROM records WHERE user_id='{uid}'")
        d1_query(api, acct, db_id, f"DELETE FROM users WHERE id='{uid}'")
        print('[cleanup] test account and its records deleted')
    # Remove only this verification account's failure rows; never clear site-wide state.
    d1_query(api, acct, db_id, f"DELETE FROM login_fail WHERE email='{email}'")


def main():
    acct, token = read_creds()
    api = API(token)

    if '--verify' in sys.argv:
        r = api.req('GET', f'/accounts/{acct}/d1/database')
        db_id = next(db['uuid'] for db in r['result'] if db.get('name') == DB_NAME)
        verify(acct, db_id)
        return

    db_id = ensure_database(api, acct)
    apply_schema(api, acct, db_id)
    seed_words(api, acct, db_id)
    seed_demo_user(api, acct, db_id)

    secret = ensure_session_secret()
    bundle_path = ROOT / 'dist' / 'worker-bundle.mjs'
    if not bundle_path.exists():
        sys.exit('缺少 dist/worker-bundle.mjs，请先运行 build.py')
    deploy_worker(api, acct, db_id, bundle_path.read_bytes())
    set_secret(api, acct, 'SESSION_SECRET', secret)
    enable_subdomain(api, acct)

    time.sleep(3)
    verify(acct, db_id)
    print(f"\nCompleted. Worker deployed: {SCRIPT_NAME} (use the workers.dev URL returned by your account).")


if __name__ == '__main__':
    main()
