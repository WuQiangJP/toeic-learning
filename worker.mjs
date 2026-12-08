// TOEIC 托业单词打卡 · 端云一体网页版
// 单文件 Worker：静态资源内嵌 + D1 数据 + Cookie 会话
// 由 build.py 将 public/ 下的静态文件注入 const ASSETS

const ASSETS = {};

const COOKIE_NAME = 'sid';
const SESSION_DAYS = 7;
const DAILY_GOAL = 10;
const PBKDF2_ITER = 100000;
const LOGIN_MAX_FAIL = 5;
const LOGIN_WINDOW_MS = 15 * 60 * 1000;

// ---------- 基础工具 ----------
const SECURITY_HEADERS = {
  'X-Content-Type-Options': 'nosniff',
  'X-Frame-Options': 'DENY',
  'Referrer-Policy': 'no-referrer',
  'Permissions-Policy': 'geolocation=(), camera=(), microphone=()',
  'Content-Security-Policy':
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
};

function json(data, status = 200, headers = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      ...SECURITY_HEADERS,
      ...headers,
    },
  });
}

function b64urlEncode(bytes) {
  let bin = '';
  const arr = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes);
  for (let i = 0; i < arr.length; i++) bin += String.fromCharCode(arr[i]);
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function b64urlDecode(str) {
  str = str.replace(/-/g, '+').replace(/_/g, '/');
  while (str.length % 4) str += '=';
  const bin = atob(str);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

const enc = new TextEncoder();

async function hmacSign(secret, payload) {
  const key = await crypto.subtle.importKey('raw', enc.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const sig = await crypto.subtle.sign('HMAC', key, enc.encode(payload));
  return b64urlEncode(sig);
}

async function pbkdf2Hash(password, saltHex, iter) {
  const salt = hexToBytes(saltHex);
  const key = await crypto.subtle.importKey('raw', enc.encode(password), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', salt, iterations: iter, hash: 'SHA-256' }, key, 256);
  return bytesToHex(new Uint8Array(bits));
}

function bytesToHex(bytes) {
  return Array.from(bytes).map((b) => b.toString(16).padStart(2, '0')).join('');
}

function hexToBytes(hex) {
  const out = new Uint8Array(hex.length / 2);
  for (let i = 0; i < out.length; i++) out[i] = parseInt(hex.substr(i * 2, 2), 16);
  return out;
}

function randomHex(nBytes) {
  const buf = crypto.getRandomValues(new Uint8Array(nBytes));
  return bytesToHex(buf);
}

function timingSafeEqualHex(a, b) {
  if (typeof a !== 'string' || typeof b !== 'string' || a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

// ---------- 日期（自然日按 Asia/Shanghai） ----------
const SH_OFFSET = 8 * 3600 * 1000;
const DAY = 24 * 3600 * 1000;

function shDate(ms) {
  return new Date(ms + SH_OFFSET).toISOString().slice(0, 10);
}

function todaySH() {
  return shDate(Date.now());
}

function addDays(dateStr, n) {
  const [y, m, d] = dateStr.split('-').map(Number);
  const t = Date.UTC(y, m - 1, d) + n * DAY;
  return new Date(t).toISOString().slice(0, 10);
}

function dayStartMs(dateStr) {
  return Date.parse(dateStr + 'T00:00:00+08:00');
}

// ---------- 会话 ----------
async function makeSession(userId, secret) {
  const exp = Date.now() + SESSION_DAYS * DAY;
  const payload = b64urlEncode(enc.encode(JSON.stringify({ u: userId, x: exp })));
  const sig = await hmacSign(secret, payload);
  return payload + '.' + sig;
}

async function readSession(req, secret) {
  const cookie = req.headers.get('Cookie') || '';
  const m = cookie.match(new RegExp('(?:^|;\\s*)' + COOKIE_NAME + '=([^;]+)'));
  if (!m) return null;
  const [payload, sig] = m[1].split('.');
  if (!payload || !sig) return null;
  const expect = await hmacSign(secret, payload);
  if (expect !== sig) return null;
  try {
    const data = JSON.parse(new TextDecoder().decode(b64urlDecode(payload)));
    if (!data.u || !data.x || Date.now() > data.x) return null;
    return data.u;
  } catch {
    return null;
  }
}

function sessionCookie(token) {
  return `${COOKIE_NAME}=${token}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=${SESSION_DAYS * 86400}`;
}

function clearCookie() {
  return `${COOKIE_NAME}=; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age=0`;
}

// ---------- 静态资源 ----------
function serveStatic(pathname) {
  let key = pathname === '/' ? '/index.html' : pathname;
  if (key.endsWith('/')) key += 'index.html';
  const asset = ASSETS[key];
  if (!asset) {
    if (pathname.startsWith('/api/')) return json({ error: 'not_found' }, 404);
    const html = ASSETS['/index.html'];
    return new Response(html ? html.body : 'Not Found', {
      status: 404,
      headers: { 'Content-Type': 'text/html; charset=utf-8' },
    });
  }
  const headers = {
    'Content-Type': asset.ct,
    ...SECURITY_HEADERS,
    'Cache-Control': asset.ct.startsWith('text/html') ? 'no-cache' : 'public, max-age=3600',
  };
  return new Response(asset.body, { headers });
}

// ---------- 数据访问 ----------
async function getUser(env, userId) {
  return env.DB.prepare('SELECT id, email, name, streak, last_checkin FROM users WHERE id = ?').bind(userId).first();
}

async function progressToday(env, userId, today) {
  const start = new Date(dayStartMs(today)).toISOString();
  const end = new Date(dayStartMs(addDays(today, 1))).toISOString();
  const row = await env.DB.prepare(
    'SELECT COUNT(*) AS n FROM records WHERE user_id = ? AND passed = 1 AND learned_at >= ? AND learned_at < ?'
  ).bind(userId, start, end).first();
  return row ? row.n : 0;
}

// ---------- API ----------
async function handleApi(req, env, pathname) {
  const method = req.method;

  if (pathname === '/api/me' && method === 'GET') {
    const uid = await readSession(req, env.SESSION_SECRET);
    if (!uid) return json({ user: null });
    const user = await getUser(env, uid);
    if (!user) return json({ user: null });
    const today = todaySH();
    const todayLearned = await progressToday(env, uid, today);
    return json({ user: { email: user.email, name: user.name, streak: user.streak || 0 }, today, todayLearned });
  }

  if (pathname === '/api/register' && method === 'POST') {
    const body = await safeJson(req);
    const email = String(body.email || '').trim().toLowerCase();
    const password = String(body.password || '');
    const name = String(body.name || '').trim().slice(0, 30);
    if (email.length > 254) return json({ error: '邮箱过长' }, 400);
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return json({ error: '请输入有效的邮箱地址' }, 400);
    if (password.length < 6) return json({ error: '密码至少 6 位' }, 400);
    if (password.length > 128) return json({ error: '密码不能超过 128 位' }, 400);
    const exist = await env.DB.prepare('SELECT id FROM users WHERE email = ?').bind(email).first();
    if (exist) return json({ error: '该邮箱已注册' }, 409);
    const salt = randomHex(16);
    const hash = await pbkdf2Hash(password, salt, PBKDF2_ITER);
    const id = crypto.randomUUID();
    try {
      await env.DB.prepare(
        'INSERT INTO users (id, email, name, pass_hash, salt, streak, created_at) VALUES (?, ?, ?, ?, ?, 0, ?)'
      ).bind(id, email, name || email.split('@')[0], hash, salt, new Date().toISOString()).run();
    } catch (e) {
      // 并发注册同一邮箱时 UNIQUE 冲突
      if (String(e && e.message || '').toUpperCase().includes('UNIQUE')) {
        return json({ error: '该邮箱已注册' }, 409);
      }
      throw e;
    }
    const token = await makeSession(id, env.SESSION_SECRET);
    return json({ ok: true, user: { email, name: name || email.split('@')[0], streak: 0 } }, 200, {
      'Set-Cookie': sessionCookie(token),
    });
  }

  if (pathname === '/api/login' && method === 'POST') {
    const body = await safeJson(req);
    const email = String(body.email || '').trim().toLowerCase();
    const password = String(body.password || '');
    const ip = req.headers.get('CF-Connecting-IP') || 'local';
    const now = Date.now();
    if (password.length > 128) return json({ error: '密码或账号不正确' }, 401);
    const pairFails = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM login_fail WHERE email = ? AND ip = ? AND ts > ?'
    ).bind(email, ip, now - LOGIN_WINDOW_MS).first();
    const ipFails = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM login_fail WHERE ip = ? AND ts > ?'
    ).bind(ip, now - LOGIN_WINDOW_MS).first();
    const emailFails = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM login_fail WHERE email = ? AND ts > ?'
    ).bind(email, now - LOGIN_WINDOW_MS).first();
    // 三层阈值：定向撞库锁 5 次；单 IP 广撒 10 次；同邮箱被多 IP 攻击 20 次
    if (
      (pairFails && pairFails.n >= LOGIN_MAX_FAIL) ||
      (ipFails && ipFails.n >= LOGIN_MAX_FAIL * 2) ||
      (emailFails && emailFails.n >= LOGIN_MAX_FAIL * 4)
    ) {
      return json({ error: '尝试次数过多，请 15 分钟后再试' }, 429);
    }
    const user = await env.DB.prepare('SELECT * FROM users WHERE email = ?').bind(email).first();
    let ok = false;
    if (user) {
      const hash = await pbkdf2Hash(password, user.salt, PBKDF2_ITER);
      ok = timingSafeEqualHex(hash, user.pass_hash);
    }
    if (!ok) {
      await env.DB.prepare('INSERT INTO login_fail (email, ip, ts) VALUES (?, ?, ?)').bind(email, ip, now).run();
      await env.DB.prepare('DELETE FROM login_fail WHERE ts < ?').bind(now - 24 * 3600 * 1000).run();
      return json({ error: '邮箱或密码不正确' }, 401);
    }
    const token = await makeSession(user.id, env.SESSION_SECRET);
    return json({ ok: true, user: { email: user.email, name: user.name, streak: user.streak || 0 } }, 200, {
      'Set-Cookie': sessionCookie(token),
    });
  }

  if (pathname === '/api/logout' && method === 'POST') {
    return json({ ok: true }, 200, { 'Set-Cookie': clearCookie() });
  }

  // 以下都需要登录
  const uid = await readSession(req, env.SESSION_SECRET);
  if (!uid) return json({ error: '请先登录' }, 401);
  const user = await getUser(env, uid);
  if (!user) return json({ error: '请先登录' }, 401);
  const today = todaySH();

  if (pathname === '/api/home' && method === 'GET') {
    const todayLearned = await progressToday(env, uid, today);
    const due = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM records WHERE user_id = ? AND passed = 1 AND due_at <= ?'
    ).bind(uid, today).first();
    const drill = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM records WHERE user_id = ? AND passed = 0'
    ).bind(uid).first();
    const learned = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM records WHERE user_id = ? AND passed = 1'
    ).bind(uid).first();
    const totalWords = await env.DB.prepare('SELECT COUNT(*) AS n FROM words').first();
    const remainNew = await env.DB.prepare(
      'SELECT COUNT(*) AS n FROM words WHERE id NOT IN (SELECT word_id FROM records WHERE user_id = ?)'
    ).bind(uid).first();
    return json({
      user: { email: user.email, name: user.name },
      streak: user.streak || 0,
      checked: user.last_checkin === today,
      today,
      todayLearned,
      goal: DAILY_GOAL,
      dueCount: due ? due.n : 0,
      drillCount: drill ? drill.n : 0,
      totalLearned: learned ? learned.n : 0,
      totalWords: totalWords ? totalWords.n : 0,
      remainNew: remainNew ? remainNew.n : 0,
    });
  }

  if (pathname === '/api/daily' && method === 'GET') {
    const newWords = await env.DB.prepare(
      `SELECT id, word, phonetic, meaning, example, topic FROM words
       WHERE id NOT IN (SELECT word_id FROM records WHERE user_id = ?)
       ORDER BY id LIMIT ?`
    ).bind(uid, DAILY_GOAL).all();
    const drill = await env.DB.prepare(
      `SELECT w.id, w.word, w.phonetic, w.meaning, w.example, w.topic, r.stage, r.wrong
       FROM records r JOIN words w ON w.id = r.word_id
       WHERE r.user_id = ? AND r.passed = 0 LIMIT 20`
    ).bind(uid).all();
    const reviews = await env.DB.prepare(
      `SELECT w.id, w.word, w.phonetic, w.meaning, w.example, w.topic, r.stage, r.wrong
       FROM records r JOIN words w ON w.id = r.word_id
       WHERE r.user_id = ? AND r.passed = 1 AND r.due_at <= ?
       ORDER BY r.due_at LIMIT 20`
    ).bind(uid, today).all();
    const pool = await env.DB.prepare('SELECT meaning FROM words ORDER BY RANDOM() LIMIT 80').all();
    return json({
      newWords: newWords.results || [],
      drill: drill.results || [],
      reviews: reviews.results || [],
      pool: (pool.results || []).map((r) => r.meaning),
      goal: DAILY_GOAL,
    });
  }

  if (pathname === '/api/answer' && method === 'POST') {
    const body = await safeJson(req);
    const wordId = Number(body.wordId);
    const correct = body.correct === true;
    if (!Number.isInteger(wordId)) return json({ error: '参数错误' }, 400);
    const word = await env.DB.prepare('SELECT id FROM words WHERE id = ?').bind(wordId).first();
    if (!word) return json({ error: '单词不存在' }, 404);
    const rec = await env.DB.prepare(
      'SELECT * FROM records WHERE user_id = ? AND word_id = ?'
    ).bind(uid, wordId).first();

    // 队列归属校验：新词只能是今日队列前 10 个；已通过的词必须到期才能再答
    if (!rec) {
      const next = await env.DB.prepare(
        `SELECT id FROM words WHERE id NOT IN (SELECT word_id FROM records WHERE user_id = ?)
         ORDER BY id LIMIT ?`
      ).bind(uid, DAILY_GOAL).all();
      const allowed = (next.results || []).some((r) => r.id === wordId);
      if (!allowed) return json({ error: '该词不在今日新词队列中' }, 400);
    } else if (rec.passed === 1 && rec.due_at > today) {
      return json({ error: '该词还没到复习时间' }, 400);
    }
    const nowIso = new Date().toISOString();
    const tomorrow = addDays(today, 1);
    const intervals = [1, 2, 4, 7, 15, 30];

    if (!rec) {
      if (correct) {
        await env.DB.prepare(
          `INSERT INTO records (user_id, word_id, passed, stage, wrong, learned_at, due_at)
           VALUES (?, ?, 1, 1, 0, ?, ?)`
        ).bind(uid, wordId, nowIso, tomorrow).run();
      } else {
        await env.DB.prepare(
          `INSERT INTO records (user_id, word_id, passed, stage, wrong, learned_at, due_at)
           VALUES (?, ?, 0, 0, 1, NULL, ?)`
        ).bind(uid, wordId, today).run();
      }
    } else if (correct) {
      const stage = Math.min((rec.stage || 0) + 1, 5);
      const learnedAt = rec.learned_at || nowIso;
      await env.DB.prepare(
        'UPDATE records SET passed = 1, stage = ?, wrong = ?, learned_at = ?, due_at = ? WHERE user_id = ? AND word_id = ?'
      ).bind(stage, rec.wrong || 0, learnedAt, addDays(today, intervals[stage - 1]), uid, wordId).run();
    } else {
      const stage = Math.max((rec.stage || 0) - 1, 0);
      await env.DB.prepare(
        'UPDATE records SET passed = 0, stage = ?, wrong = ?, due_at = ? WHERE user_id = ? AND word_id = ?'
      ).bind(stage, (rec.wrong || 0) + 1, today, uid, wordId).run();
    }

    const todayLearned = await progressToday(env, uid, today);
    let streak = user.streak || 0;
    let checked = user.last_checkin === today;
    if (correct && todayLearned >= DAILY_GOAL && !checked) {
      streak = user.last_checkin === addDays(today, -1) ? streak + 1 : 1;
      await env.DB.prepare('UPDATE users SET streak = ?, last_checkin = ? WHERE id = ?').bind(streak, today, uid).run();
      checked = true;
    }
    return json({ todayLearned, goal: DAILY_GOAL, streak, checked });
  }

  return json({ error: 'not_found' }, 404);
}

async function safeJson(req) {
  try {
    const text = await req.text();
    if (!text) return {};
    return JSON.parse(text);
  } catch {
    return {};
  }
}

// ---------- 入口 ----------
export default {
  async fetch(req, env) {
    const url = new URL(req.url);
    const pathname = url.pathname;
    const method = req.method;

    try {
      if (pathname.startsWith('/api/')) {
        if (method === 'POST') {
          const ct = req.headers.get('Content-Type') || '';
          if (!ct.includes('application/json')) return json({ error: '仅接受 JSON 请求' }, 415);
          const origin = req.headers.get('Origin');
          if (origin) {
            const host = req.headers.get('Host');
            try {
              if (new URL(origin).host !== host) return json({ error: '非法来源' }, 403);
            } catch {
              return json({ error: '非法来源' }, 403);
            }
          }
        }
        return await handleApi(req, env, pathname);
      }
      if (method !== 'GET' && method !== 'HEAD') return json({ error: 'method_not_allowed' }, 405);
      return serveStatic(pathname);
    } catch (e) {
      console.error('worker error:', String(e && e.message || e));
      return json({ error: '服务器开小差了，请稍后再试' }, 500);
    }
  },
};
