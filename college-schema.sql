CREATE TABLE IF NOT EXISTS college_runs (
 id TEXT PRIMARY KEY, guest TEXT NOT NULL, day TEXT NOT NULL, alias TEXT NOT NULL,
 deadline INTEGER, UNIQUE(guest,day)
);
CREATE TABLE IF NOT EXISTS college_answers (
 run_id TEXT NOT NULL REFERENCES college_runs(id), round INTEGER NOT NULL CHECK(round BETWEEN 0 AND 6),
 day TEXT NOT NULL, team TEXT NOT NULL, league TEXT NOT NULL, player TEXT NOT NULL DEFAULT '',
 canonical TEXT NOT NULL DEFAULT '', raw TEXT NOT NULL DEFAULT '', points INTEGER NOT NULL CHECK(points BETWEEN 0 AND 100),
 timed INTEGER NOT NULL DEFAULT 0, duplicate INTEGER NOT NULL DEFAULT 0, unverified INTEGER NOT NULL DEFAULT 0,
 peers INTEGER NOT NULL DEFAULT 0, same INTEGER NOT NULL DEFAULT 0,
 PRIMARY KEY(run_id,round)
);
CREATE INDEX IF NOT EXISTS college_answers_frequency ON college_answers(day,team,player);
CREATE INDEX IF NOT EXISTS college_runs_day ON college_runs(day);
