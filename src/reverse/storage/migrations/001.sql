BEGIN IMMEDIATE;
CREATE TABLE migrations(version INTEGER PRIMARY KEY, applied_utc TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE cases(
 id TEXT PRIMARY KEY NOT NULL, code TEXT UNIQUE NOT NULL, title TEXT NOT NULL CHECK(length(trim(title))>0),
 description TEXT NOT NULL, category TEXT NOT NULL, incident_utc TEXT, location TEXT NOT NULL,
 status TEXT CHECK(status IN ('open','archived')) NOT NULL, created TEXT NOT NULL, modified TEXT NOT NULL);
CREATE TABLE notes(id INTEGER PRIMARY KEY, cid TEXT NOT NULL REFERENCES cases, at TEXT NOT NULL, body TEXT NOT NULL);
CREATE TABLE audit(id INTEGER PRIMARY KEY, cid TEXT NOT NULL REFERENCES cases, at TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL);
CREATE INDEX audit_case ON audit(cid,id);
CREATE TABLE files(cid TEXT REFERENCES cases, digest TEXT, size INTEGER NOT NULL CHECK(size=length(content)), content BLOB NOT NULL,
 PRIMARY KEY(cid,digest)) WITHOUT ROWID;
CREATE TABLE evidence(
 cid TEXT, id TEXT, digest TEXT NOT NULL, kind TEXT NOT NULL, filename TEXT NOT NULL, source TEXT NOT NULL,
 imported TEXT NOT NULL, observed TEXT, description TEXT NOT NULL, provenance TEXT NOT NULL,
 review TEXT NOT NULL CHECK(review IN ('ready','pending','excluded')), parent TEXT,
 PRIMARY KEY(cid,id), FOREIGN KEY(cid,digest) REFERENCES files, FOREIGN KEY(cid,parent) REFERENCES evidence) WITHOUT ROWID;
CREATE INDEX evidence_hash ON evidence(cid,digest);
CREATE TABLE observations(
 cid TEXT, id TEXT, evidence_id TEXT NOT NULL, row_no INTEGER NOT NULL, sensor TEXT NOT NULL, t REAL NOT NULL CHECK(t>=0),
 PRIMARY KEY(cid,id), UNIQUE(cid,evidence_id,row_no), FOREIGN KEY(cid,evidence_id) REFERENCES evidence) WITHOUT ROWID;
CREATE TABLE measurements(
 cid TEXT, oid TEXT, axis TEXT NOT NULL CHECK(axis IN ('E','N','U')), value REAL NOT NULL, sigma REAL NOT NULL CHECK(sigma>0),
 PRIMARY KEY(cid,oid), FOREIGN KEY(cid,oid) REFERENCES observations) WITHOUT ROWID;
CREATE TABLE configs(cid TEXT REFERENCES cases,id TEXT, settings TEXT NOT NULL, PRIMARY KEY(cid,id)) WITHOUT ROWID;
CREATE TABLE runs(cid TEXT,id TEXT, config TEXT NOT NULL, started TEXT NOT NULL, finished TEXT NOT NULL,
 version TEXT NOT NULL,status TEXT NOT NULL, replay_of TEXT, PRIMARY KEY(cid,id),
 FOREIGN KEY(cid,config) REFERENCES configs, FOREIGN KEY(cid,replay_of) REFERENCES runs) WITHOUT ROWID;
CREATE INDEX history ON runs(cid,started);
CREATE TABLE inputs(cid TEXT,rid TEXT,seq INTEGER,oid TEXT NOT NULL, snapshot TEXT NOT NULL,
 PRIMARY KEY(cid,rid,seq), UNIQUE(cid,rid,oid), FOREIGN KEY(cid,rid) REFERENCES runs, FOREIGN KEY(cid,oid) REFERENCES observations) WITHOUT ROWID;
CREATE TABLE diagnostics(cid TEXT,rid TEXT,record TEXT NOT NULL, PRIMARY KEY(cid,rid),FOREIGN KEY(cid,rid) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE estimates(cid TEXT,rid TEXT,parameters TEXT NOT NULL, PRIMARY KEY(cid,rid),FOREIGN KEY(cid,rid) REFERENCES runs) WITHOUT ROWID;
CREATE TABLE trajectory(cid TEXT,rid TEXT,seq INTEGER,t REAL NOT NULL,position TEXT NOT NULL,half95 TEXT NOT NULL,
 PRIMARY KEY(cid,rid,seq),FOREIGN KEY(cid,rid) REFERENCES estimates) WITHOUT ROWID;
CREATE TRIGGER accepted_only BEFORE INSERT ON estimates
 WHEN (SELECT status FROM runs WHERE cid=NEW.cid AND id=NEW.rid)!='success'
 BEGIN SELECT RAISE(ABORT,'rejected fit'); END;
INSERT INTO migrations(version) VALUES(1);
PRAGMA user_version=1;
COMMIT;
