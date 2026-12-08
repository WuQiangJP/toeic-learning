-- 托业单词打卡 · D1 schema
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY,
  email TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  pass_hash TEXT NOT NULL,
  salt TEXT NOT NULL,
  streak INTEGER NOT NULL DEFAULT 0,
  last_checkin TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS words (
  id INTEGER PRIMARY KEY,
  word TEXT NOT NULL,
  phonetic TEXT,
  meaning TEXT NOT NULL,
  example TEXT,
  topic TEXT
);

CREATE TABLE IF NOT EXISTS records (
  user_id TEXT NOT NULL,
  word_id INTEGER NOT NULL,
  passed INTEGER NOT NULL DEFAULT 0,
  stage INTEGER NOT NULL DEFAULT 0,
  wrong INTEGER NOT NULL DEFAULT 0,
  learned_at TEXT,
  due_at TEXT,
  PRIMARY KEY (user_id, word_id)
);

CREATE INDEX IF NOT EXISTS idx_records_user ON records (user_id, passed, due_at);

CREATE TABLE IF NOT EXISTS login_fail (
  email TEXT,
  ip TEXT,
  ts INTEGER
);

CREATE INDEX IF NOT EXISTS idx_login_fail_ts ON login_fail (ts);
