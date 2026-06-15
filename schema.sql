-- ============================================================
--  ExplainLLM Framework  –  SQLite Database Schema
--  Project: An Explainable LLM Framework for Automated
--           Software Validation and Debugging
--  Author:  Blessing Nyakabau (R227797R)
-- ============================================================

PRAGMA foreign_keys = ON;
PRAGMA journal_mode  = WAL;   -- safe for concurrent readers

-- ------------------------------------------------------------
-- 0. USERS  (authentication)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS AppUser (
    user_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    email          TEXT    NOT NULL UNIQUE,
    display_name   TEXT,
    password_salt  TEXT    NOT NULL,
    password_hash  TEXT    NOT NULL,
    is_active      INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0,1)),
    created_at     DATETIME DEFAULT (datetime('now')),
    last_login_at  DATETIME
);

-- ------------------------------------------------------------
-- 1. BENCHMARK DATASETS  (reference / lookup table)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Dataset (
    dataset_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES AppUser(user_id),
    name         TEXT    NOT NULL UNIQUE,          -- 'defects4j' | 'bugsinpy' | 'reqbench'
    language     TEXT    NOT NULL,                 -- 'Java' | 'Python' | 'Mixed'
    version      TEXT,
    source_url   TEXT,
    loaded_at    DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 2. PROGRAMS  (individual programs / bug records)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Program (
    program_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES AppUser(user_id),
    dataset_id   INTEGER NOT NULL REFERENCES Dataset(dataset_id),
    external_id  TEXT    NOT NULL,    -- e.g. 'Chart-1', 'pandas-22'
    language     TEXT    NOT NULL CHECK (language IN ('Python','Java')),
    description  TEXT,                -- natural-language fault description
    buggy_code   TEXT,                -- stored as plain text (no raw bytes)
    fixed_code   TEXT,
    added_at     DATETIME DEFAULT (datetime('now')),
    UNIQUE (dataset_id, external_id)
);

-- ------------------------------------------------------------
-- 3. REQUIREMENTS  (natural-language requirement statements)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Requirement (
    req_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES AppUser(user_id),
    program_id   INTEGER NOT NULL REFERENCES Program(program_id),
    req_text     TEXT    NOT NULL,
    req_type     TEXT    CHECK (req_type IN ('functional','non-functional')),
    created_at   DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 4. EVALUATION RECORDS  (benchmark run results)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS EvaluationRecord (
    record_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER REFERENCES AppUser(user_id),
    program_id      INTEGER NOT NULL REFERENCES Program(program_id),
    module          TEXT    NOT NULL CHECK (module IN ('validation','debugging','compliance')),
    prediction      INTEGER NOT NULL CHECK (prediction IN (0,1)),  -- 1 = success
    ground_truth    INTEGER NOT NULL CHECK (ground_truth IN (0,1)),
    precision_score REAL,
    recall_score    REAL,
    f1_score        REAL,
    runtime_sec     REAL,
    run_at          DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 5. EXPLANATION TRACES  (hypothesis chain + patch)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ExplanationTrace (
    trace_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER REFERENCES AppUser(user_id),
    record_id        INTEGER REFERENCES EvaluationRecord(record_id),
    module           TEXT    NOT NULL CHECK (module IN ('validation','debugging','compliance')),
    hypothesis_chain TEXT,   -- JSON array of reasoning steps
    confidence_score REAL    CHECK (confidence_score BETWEEN 0.0 AND 1.0),
    patch_diff       TEXT,   -- unified diff of generated patch
    eqs_rating       REAL    CHECK (eqs_rating BETWEEN 1.0 AND 5.0),
    html_report_path TEXT,   -- relative path to saved HTML report
    created_at       DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 6. REQUIREMENT TRACES  (req-to-code conformance)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS RequirementTrace (
    rt_id              INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER REFERENCES AppUser(user_id),
    trace_id           INTEGER NOT NULL REFERENCES ExplanationTrace(trace_id),
    req_id             INTEGER NOT NULL REFERENCES Requirement(req_id),
    conformance_score  REAL    CHECK (conformance_score BETWEEN 0.0 AND 1.0),
    semantic_match     INTEGER CHECK (semantic_match IN (0,1)),
    rationale          TEXT,
    created_at         DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 7. COMPLIANCE REPORTS
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ComplianceReport (
    report_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER REFERENCES AppUser(user_id),
    program_id         INTEGER NOT NULL REFERENCES Program(program_id),
    constraints_json   TEXT,   -- JSON: list of constraint objects checked
    violations_json    TEXT,   -- JSON: list of violated constraints
    compliance_score   REAL    CHECK (compliance_score BETWEEN 0.0 AND 1.0),
    rationale          TEXT,
    html_report_path   TEXT,
    generated_at       DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 8. USER STUDY – PARTICIPANTS
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS Participant (
    participant_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER REFERENCES AppUser(user_id),
    participant_code TEXT    NOT NULL UNIQUE,   -- anonymised code, e.g. 'P01'
    years_experience INTEGER,
    primary_language TEXT,
    tool_familiarity TEXT,   -- 'none' | 'basic' | 'advanced'
    enrolled_at      DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 9. USER STUDY – TASKS
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS StudyTask (
    task_id      INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER REFERENCES AppUser(user_id),
    task_code    TEXT NOT NULL UNIQUE,   -- 'T1_easy', 'T2_medium', 'T3_complex'
    description  TEXT,
    difficulty   TEXT CHECK (difficulty IN ('easy','medium','complex'))
);

-- ------------------------------------------------------------
-- 10. USER STUDY – SESSION RECORDS
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS UserStudyRecord (
    study_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER REFERENCES AppUser(user_id),
    participant_id  INTEGER NOT NULL REFERENCES Participant(participant_id),
    task_id         INTEGER NOT NULL REFERENCES StudyTask(task_id),
    condition       TEXT    NOT NULL CHECK (condition IN ('explainllm','sonarqube')),
    time_on_task    REAL,                              -- seconds
    correctness     INTEGER CHECK (correctness IN (0,1)),
    sus_score       REAL    CHECK (sus_score BETWEEN 0.0 AND 100.0),
    eqs_score       REAL    CHECK (eqs_score BETWEEN 1.0 AND 5.0),
    -- EQQ sub-scores
    eqq_clarity     INTEGER CHECK (eqq_clarity BETWEEN 1 AND 5),
    eqq_accuracy    INTEGER CHECK (eqq_accuracy BETWEEN 1 AND 5),
    eqq_completeness INTEGER CHECK (eqq_completeness BETWEEN 1 AND 5),
    eqq_usefulness  INTEGER CHECK (eqq_usefulness BETWEEN 1 AND 5),
    recorded_at     DATETIME DEFAULT (datetime('now')),
    UNIQUE (participant_id, task_id, condition)
);

-- ------------------------------------------------------------
-- 11. INTERVIEW DATA  (qualitative – thematic analysis)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS InterviewRecord (
    interview_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER REFERENCES AppUser(user_id),
    participant_id  INTEGER NOT NULL REFERENCES Participant(participant_id),
    question_num    INTEGER NOT NULL CHECK (question_num BETWEEN 1 AND 6),
    theme           TEXT,          -- emergent theme after coding
    summary         TEXT,          -- researcher's paraphrased summary (NOT verbatim)
    cohen_kappa     REAL,
    recorded_at     DATETIME DEFAULT (datetime('now'))
);

-- ------------------------------------------------------------
-- 12. BASELINE COMPARISON  (vs SonarQube / AutoSD)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS BaselineComparison (
    cmp_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id         INTEGER REFERENCES AppUser(user_id),
    program_id      INTEGER NOT NULL REFERENCES Program(program_id),
    baseline_tool   TEXT    NOT NULL CHECK (baseline_tool IN ('SonarQube','AutoSD','VulnScore')),
    baseline_f1     REAL,
    framework_f1    REAL,
    improvement_pct REAL GENERATED ALWAYS AS (
                        ROUND((framework_f1 - baseline_f1) / NULLIF(baseline_f1,0) * 100, 2)
                    ) VIRTUAL,
    notes           TEXT,
    compared_at     DATETIME DEFAULT (datetime('now'))
);

-- ============================================================
--  INDEXES
-- ============================================================
CREATE INDEX IF NOT EXISTS idx_program_dataset     ON Program(dataset_id);
CREATE INDEX IF NOT EXISTS idx_eval_program        ON EvaluationRecord(program_id);
CREATE INDEX IF NOT EXISTS idx_eval_module         ON EvaluationRecord(module);
CREATE INDEX IF NOT EXISTS idx_trace_record        ON ExplanationTrace(record_id);
CREATE INDEX IF NOT EXISTS idx_rt_trace            ON RequirementTrace(trace_id);
CREATE INDEX IF NOT EXISTS idx_rt_req              ON RequirementTrace(req_id);
CREATE INDEX IF NOT EXISTS idx_study_participant   ON UserStudyRecord(participant_id);
CREATE INDEX IF NOT EXISTS idx_study_condition     ON UserStudyRecord(condition);
CREATE INDEX IF NOT EXISTS idx_interview_part      ON InterviewRecord(participant_id);

-- ============================================================
--  VIEWS  (convenience queries used by prototype)
-- ============================================================

-- Aggregate F1 per module per dataset
CREATE VIEW IF NOT EXISTS v_module_performance AS
SELECT
    d.name          AS dataset,
    e.module,
    COUNT(*)        AS total_runs,
    ROUND(AVG(e.precision_score),3) AS avg_precision,
    ROUND(AVG(e.recall_score),3)    AS avg_recall,
    ROUND(AVG(e.f1_score),3)        AS avg_f1,
    ROUND(AVG(e.runtime_sec),2)     AS avg_runtime_sec
FROM EvaluationRecord e
JOIN Program p  ON p.program_id = e.program_id
JOIN Dataset d  ON d.dataset_id = p.dataset_id
GROUP BY d.name, e.module;

-- Mean SUS and EQS per condition
CREATE VIEW IF NOT EXISTS v_usability_summary AS
SELECT
    condition,
    COUNT(DISTINCT participant_id)  AS n_participants,
    ROUND(AVG(sus_score),2)         AS mean_sus,
    ROUND(AVG(eqs_score),2)         AS mean_eqs,
    ROUND(AVG(time_on_task),1)      AS mean_time_sec,
    ROUND(SUM(correctness)*100.0/COUNT(*),1) AS pct_correct
FROM UserStudyRecord
GROUP BY condition;

-- Requirement conformance overview
CREATE VIEW IF NOT EXISTS v_req_conformance AS
SELECT
    p.external_id,
    r.req_type,
    COUNT(rt.rt_id)                     AS num_reqs,
    ROUND(AVG(rt.conformance_score),3)  AS avg_conformance,
    SUM(rt.semantic_match)              AS num_matched
FROM RequirementTrace rt
JOIN ExplanationTrace et ON et.trace_id    = rt.trace_id
JOIN EvaluationRecord ev ON ev.record_id   = et.record_id
JOIN Program p           ON p.program_id   = ev.program_id
JOIN Requirement r       ON r.req_id       = rt.req_id
GROUP BY p.external_id, r.req_type;
