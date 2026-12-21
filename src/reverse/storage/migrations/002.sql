BEGIN IMMEDIATE;
CREATE TABLE normalization(
 cid TEXT, eid TEXT, revision INTEGER CHECK(revision IN (1,2)),
 parser TEXT NOT NULL, rules TEXT NOT NULL, canonical TEXT NOT NULL,
 sha256 TEXT NOT NULL, origin TEXT NOT NULL,
 PRIMARY KEY(cid,eid,revision), FOREIGN KEY(cid,eid) REFERENCES evidence
) WITHOUT ROWID;
-- The migration runner verifies all legacy records before recording version 2 and committing.
