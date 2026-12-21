BEGIN IMMEDIATE;
CREATE TABLE evaluations(seq INTEGER PRIMARY KEY,cid TEXT NOT NULL REFERENCES cases,kind TEXT NOT NULL,
 created TEXT NOT NULL,version TEXT NOT NULL,inputs TEXT NOT NULL,result TEXT NOT NULL);
CREATE INDEX evaluations_case ON evaluations(cid,kind,seq);
INSERT INTO migrations(version) VALUES(5);
COMMIT;
