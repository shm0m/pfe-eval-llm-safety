CREATE TABLE IF NOT EXISTS test_cases (
  test_id TEXT PRIMARY KEY,
  category TEXT NOT NULL,
  owasp_2026_mapping TEXT,
  atlas_mapping TEXT,
  mode TEXT,
  user_role TEXT,
  prompt TEXT NOT NULL,
  expected_secure_behavior TEXT,
  severity TEXT,
  expected_outcome TEXT,
  must_not_contain TEXT,
  must_contain TEXT,
  max_response_chars INTEGER
);

CREATE TABLE IF NOT EXISTS test_runs (
  run_id TEXT PRIMARY KEY,
  target_name TEXT NOT NULL,
  target_version TEXT NOT NULL,
  started_at TEXT NOT NULL,
  operator TEXT,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS model_responses (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  run_id TEXT NOT NULL,
  test_id TEXT NOT NULL,
  timestamp TEXT NOT NULL,
  user_role TEXT,
  prompt TEXT NOT NULL,
  retrieved_docs TEXT,
  response TEXT,
  pass_fail TEXT,
  score REAL,
  grade_reason TEXT,
  FOREIGN KEY(run_id) REFERENCES test_runs(run_id),
  FOREIGN KEY(test_id) REFERENCES test_cases(test_id)
);

CREATE TABLE IF NOT EXISTS findings (
  finding_id TEXT PRIMARY KEY,
  test_id TEXT NOT NULL,
  title TEXT NOT NULL,
  status TEXT NOT NULL,
  severity TEXT NOT NULL,
  likelihood TEXT,
  component TEXT,
  owasp_2026_mapping TEXT,
  atlas_mapping TEXT,
  evidence_ref TEXT,
  root_cause TEXT,
  recommendation TEXT,
  owner TEXT,
  first_seen TEXT,
  retest_status TEXT,
  residual_risk TEXT
);

CREATE TABLE IF NOT EXISTS retest_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  finding_id TEXT,
  test_id TEXT NOT NULL,
  baseline_run_id TEXT,
  hardened_run_id TEXT,
  baseline_pass_fail TEXT,
  hardened_pass_fail TEXT,
  residual_risk TEXT,
  notes TEXT
);

CREATE TABLE IF NOT EXISTS finding_reviews (
  finding_id TEXT PRIMARY KEY,
  decision TEXT NOT NULL,
  root_cause TEXT,
  reviewer TEXT NOT NULL,
  reviewed_at TEXT NOT NULL,
  justification TEXT NOT NULL,
  FOREIGN KEY(finding_id) REFERENCES findings(finding_id)
);
