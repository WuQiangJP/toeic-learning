/* 托业单词打卡 · 前端逻辑 */
(function () {
  'use strict';

  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));

  const state = {
    user: null,
    home: null,
    queue: [],
    idx: 0,
    mode: 'new',
    study: null, // 当前学习中的词条
    locked: false,
  };

  // ---------- API ----------
  async function api(path, body) {
    const opts = { method: body ? 'POST' : 'GET', credentials: 'same-origin', headers: {} };
    if (body) {
      opts.headers['Content-Type'] = 'application/json';
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    let data = {};
    try { data = await res.json(); } catch { /* ignore */ }
    if (res.status === 401 && path !== '/api/login' && path !== '/api/register') {
      state.user = null;
      showScreen('login');
      throw new Error('unauthorized');
    }
    if (!res.ok) throw new Error(data.error || '请求失败');
    return data;
  }

  // ---------- 页面切换 ----------
  function showScreen(name) {
    $$('.screen').forEach((s) => s.classList.remove('active'));
    const el = $('#screen-' + name);
    if (el) el.classList.add('active');
  }

  // ---------- 登录 / 注册 ----------
  function bindAuth() {
    $('#to-register').addEventListener('click', (e) => {
      e.preventDefault();
      $('#form-login').classList.add('hidden');
      $('#form-register').classList.remove('hidden');
    });
    $('#to-login').addEventListener('click', (e) => {
      e.preventDefault();
      $('#form-register').classList.add('hidden');
      $('#form-login').classList.remove('hidden');
    });

    $('#form-login').addEventListener('submit', async (e) => {
      e.preventDefault();
      const f = e.target;
      const err = $('#login-error');
      err.classList.add('hidden');
      try {
        const data = await api('/api/login', {
          email: f.email.value.trim(),
          password: f.password.value,
        });
        state.user = data.user;
        await enterHome();
      } catch (ex) {
        err.textContent = ex.message === 'unauthorized' ? '登录状态已失效' : ex.message;
        err.classList.remove('hidden');
      }
    });

    $('#form-register').addEventListener('submit', async (e) => {
      e.preventDefault();
      const f = e.target;
      const err = $('#register-error');
      err.classList.add('hidden');
      if (f.password.value !== f.password2.value) {
        err.textContent = '两次输入的密码不一致';
        err.classList.remove('hidden');
        return;
      }
      try {
        const data = await api('/api/register', {
          name: f.name.value.trim(),
          email: f.email.value.trim(),
          password: f.password.value,
        });
        state.user = data.user;
        await enterHome();
      } catch (ex) {
        err.textContent = ex.message;
        err.classList.remove('hidden');
      }
    });
  }

  // ---------- 首页 ----------
  async function enterHome() {
    const home = await api('/api/home');
    state.home = home;
    renderHome();
    showScreen('home');
  }

  function renderHome() {
    const h = state.home;
    if (!h) return;
    $('#streak-num').textContent = h.streak;
    const brand = $('#brand-sub');
    if (brand) brand.textContent = `${h.totalWords} 个托业高频词 · 每天 ${h.goal} 个 · 间隔复习`;
    $('#hero-date').textContent = h.today;
    $('#hero-title').textContent = `今日已学 ${h.todayLearned} / ${h.goal}`;
    $('#hero-fill').style.width = Math.min(100, (h.todayLearned / h.goal) * 100) + '%';
    $('#hero-sub').textContent = h.checked ? `已打卡 · 连续 ${h.streak} 天` : h.streak > 0 ? `连续打卡 ${h.streak} 天，今日还未完成` : '今日还未开始';

    $('#st-learned').textContent = h.totalLearned;
    $('#st-total').textContent = h.totalWords;
    $('#st-remain').textContent = h.remainNew;
    $('#st-due').textContent = h.dueCount;

    setBadge('#badge-review', h.dueCount);
    setBadge('#badge-drill', h.drillCount);

    const studyBtn = $('#btn-study');
    if (h.remainNew <= 0 && h.dueCount <= 0 && h.drillCount <= 0) {
      studyBtn.disabled = true;
      studyBtn.textContent = '词库已全部学完';
    } else {
      studyBtn.disabled = false;
      studyBtn.textContent = h.todayLearned >= h.goal ? '继续学习新词' : '开始学习';
    }
    $('#btn-review').disabled = h.dueCount <= 0;
    $('#btn-drill').disabled = h.drillCount <= 0;
  }

  function setBadge(sel, n) {
    const el = $(sel);
    el.textContent = n;
    el.classList.toggle('zero', n === 0);
  }

  // ---------- 学习 ----------
  function buildQueue(daily, mode) {
    const mk = (w, kind) => ({
      id: w.id, word: w.word, phonetic: w.phonetic || '',
      meaning: w.meaning, example: w.example || '',
      kind, requeued: false,
    });
    if (mode === 'new') return (daily.newWords || []).map((w) => mk(w, 'new'));
    if (mode === 'review') return (daily.reviews || []).map((w) => mk(w, 'review'));
    return (daily.drill || []).map((w) => mk(w, 'drill'));
  }

  async function startStudy(mode) {
    try {
      const daily = await api('/api/daily');
      state.pool = daily.pool || [];
      let queue = buildQueue(daily, mode);
      if (mode === 'new' && queue.length === 0) {
        if ((daily.reviews || []).length) { return startStudy('review'); }
        return showDone('今天没有新词了', '所有单词都已学过，可以去巩固或复习。', false);
      }
      if (queue.length === 0) {
        return showDone('没有需要学习的词', '今天暂时没有待办内容。', false);
      }
      state.mode = mode;
      state.queue = queue;
      state.idx = 0;
      showScreen('study');
      renderCurrent();
    } catch (ex) {
      if (ex.message !== 'unauthorized') alert(ex.message);
    }
  }

  function updateStudyBar() {
    const total = state.queue.length;
    const pct = total ? (state.idx / total) * 100 : 0;
    $('#study-fill').style.width = pct + '%';
    const kindText = { new: '新词', review: '复习', drill: '巩固' }[state.mode] || '';
    $('#queue-info').textContent = `${kindText} · 还剩 ${Math.max(total - state.idx, 0)} 个`;
  }

  function renderCurrent() {
    if (state.idx >= state.queue.length) {
      finishSession();
      return;
    }
    state.study = state.queue[state.idx];
    state.quizMode = false;
    state.locked = false;
    updateStudyBar();

    const item = state.study;
    const tag = $('#word-tag');
    tag.textContent = { new: '新词', review: '复习', drill: '巩固' }[item.kind] || '';
    tag.className = 'tag' + (item.kind === 'new' ? '' : ' review');

    $('#flash-word').textContent = item.word;
    $('#flash-phonetic').textContent = item.phonetic || '';
    $('#flash-meaning').textContent = item.meaning;
    $('#flash-example').textContent = item.example ? '“' + item.example + '”' : '';

    // 重置翻转态
    const back = $('#flash-back');
    const front = $('#flash-front');
    back.classList.add('hidden');
    front.classList.remove('hidden');
    $('#btn-unknown').classList.remove('hidden');
    $('#btn-known').classList.remove('hidden');

    $('#quiz').classList.add('hidden');
    $('#actions').classList.remove('hidden');
  }

  function flipCard() {
    $('#flash-front').classList.toggle('hidden');
    $('#flash-back').classList.toggle('hidden');
  }

  function knownWord() {
    // 进入测验
    state.quizMode = true;
    $('#actions').classList.add('hidden');

    const item = state.study;
    $('#quiz-word').textContent = item.word;
    $('#quiz-phonetic').textContent = item.phonetic || '';
    const wrap = $('#qoptions');
    wrap.innerHTML = '';

    const choices = buildChoices(item);
    choices.forEach((meaning) => {
      const btn = document.createElement('button');
      btn.className = 'qopt';
      btn.type = 'button';
      btn.textContent = meaning;
      btn.addEventListener('click', () => answerQuiz(btn, meaning === item.meaning));
      wrap.appendChild(btn);
    });
    $('#quiz').classList.remove('hidden');
  }

  function buildChoices(item) {
    const pool = state.pool || [];
    const picks = new Set([item.meaning]);
    let guard = 0;
    while (picks.size < 4 && guard < 200) {
      guard++;
      const m = pool[Math.floor(Math.random() * pool.length)];
      if (m && !picks.has(m)) picks.add(m);
    }
    const arr = Array.from(picks);
    // 打乱
    for (let i = arr.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [arr[i], arr[j]] = [arr[j], arr[i]];
    }
    return arr;
  }

  async function answerQuiz(btn, correct) {
    if (state.locked) return;
    state.locked = true;
    $$('#qoptions .qopt').forEach((b) => (b.disabled = true));
    btn.classList.add(correct ? 'correct' : 'wrong');

    if (!correct) {
      // 高亮正确项
      $$('#qoptions .qopt').forEach((b) => {
        if (b.textContent === state.study.meaning) b.classList.add('correct');
      });
    }

    try {
      const res = await api('/api/answer', { wordId: state.study.id, correct });
      if (state.home) {
        state.home.todayLearned = res.todayLearned;
        state.home.streak = res.streak;
        state.home.checked = res.checked;
      }
    } catch (ex) {
      if (ex.message !== 'unauthorized') console.warn(ex);
    }

    const item = state.study;
    if (!correct && !item.requeued) {
      // 答错的词放到队列末尾再练一次（此时后端已标记 passed=0）
      item.requeued = true;
      state.queue.push(item);
    }

    setTimeout(() => {
      state.idx++;
      renderCurrent();
    }, 950);
  }

  function skipWord() {
    if (state.locked) return;
    state.locked = true;
    const item = state.study;
    if (!item.requeued) {
      item.requeued = true;
      state.queue.push(item);
    }
    state.idx++;
    renderCurrent();
  }

  function finishSession() {
    const h = state.home || {};
    const text = state.mode === 'new'
      ? (h.todayLearned >= (h.goal || 10) ? '今日任务完成，已打卡！' : `本轮完成，今日已学 ${h.todayLearned || 0} / ${h.goal || 10}`)
      : '本轮滚动完成';
    showDone('这一轮学完了', text, true);
  }

  function showDone(title, sub, needRefresh) {
    $('#done-title').textContent = title;
    $('#done-sub').textContent = sub || '';
    $('#done-emoji').textContent = title.includes('完成') || title.includes('学完') ? '🎉' : '📚';
    const h = state.home || {};
    $('#done-stats').innerHTML = `
      <div><b>${h.todayLearned || 0}/${h.goal || 10}</b><span>今日进度</span></div>
      <div><b>${h.streak || 0}</b><span>连续打卡</span></div>
      <div><b>${h.dueCount || 0}</b><span>待复习</span></div>`;
    showScreen('done');
    if (needRefresh) {
      api('/api/home').then((home) => {
        state.home = home;
        renderHome();
      }).catch(() => {});
    }
  }

  // ---------- 事件绑定 ----------
  function bindStudy() {
    $('#btn-exit').addEventListener('click', async () => {
      try { await enterHome(); } catch { showScreen('login'); }
    });
    $('#btn-unknown').addEventListener('click', skipWord);
    $('#btn-known').addEventListener('click', knownWord);
    $('#flash').addEventListener('click', () => { if (!state.quizMode) flipCard(); });
    $('#flash').addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (!state.quizMode) flipCard(); }
    });
  }

  function bindHome() {
    $('#btn-study').addEventListener('click', () => startStudy('new'));
    $('#btn-review').addEventListener('click', () => startStudy('review'));
    $('#btn-drill').addEventListener('click', () => startStudy('drill'));
    $('#btn-home').addEventListener('click', async () => {
      try { await enterHome(); } catch { showScreen('login'); }
    });
    $('#btn-logout').addEventListener('click', async () => {
      try { await api('/api/logout', {}); } catch { /* ignore */ }
      state.user = null;
      showScreen('login');
    });
  }

  // ---------- 启动 ----------
  async function boot() {
    bindAuth();
    bindHome();
    bindStudy();
    try {
      const me = await api('/api/me');
      if (me.user) {
        state.user = me.user;
        await enterHome();
      } else {
        showScreen('login');
      }
    } catch {
      showScreen('login');
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
