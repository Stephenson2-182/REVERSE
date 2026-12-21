BEGIN IMMEDIATE;
CREATE TABLE event_revisions(
 seq INTEGER PRIMARY KEY,cid TEXT NOT NULL,event TEXT NOT NULL,at TEXT NOT NULL,
 previous TEXT,current TEXT NOT NULL,FOREIGN KEY(cid,event) REFERENCES events);
CREATE TRIGGER revisions_fixed BEFORE UPDATE ON event_revisions BEGIN SELECT RAISE(ABORT,'immutable revision'); END;
CREATE TRIGGER revisions_retained BEFORE DELETE ON event_revisions BEGIN SELECT RAISE(ABORT,'immutable revision'); END;
CREATE TABLE entities(cid TEXT REFERENCES cases,id TEXT,kind TEXT NOT NULL,name TEXT NOT NULL,
 description TEXT,lo REAL,hi REAL,created TEXT NOT NULL,PRIMARY KEY(cid,id)) WITHOUT ROWID;
CREATE TABLE graph_nodes(cid TEXT,id TEXT,evidence TEXT,event TEXT,entity TEXT,run TEXT,
 PRIMARY KEY(cid,id),CHECK((evidence IS NOT NULL)+(event IS NOT NULL)+(entity IS NOT NULL)+(run IS NOT NULL)=1),
 CHECK(id=coalesce(evidence,event,entity,run)),
 FOREIGN KEY(cid,evidence) REFERENCES evidence, FOREIGN KEY(cid,event) REFERENCES events,
 FOREIGN KEY(cid,entity) REFERENCES entities,FOREIGN KEY(cid,run) REFERENCES runs) WITHOUT ROWID;
INSERT INTO graph_nodes(cid,id,evidence) SELECT cid,id,id FROM evidence;
CREATE TRIGGER graph_evidence AFTER INSERT ON evidence BEGIN
 INSERT INTO graph_nodes(cid,id,evidence) VALUES(NEW.cid,NEW.id,NEW.id); END;
INSERT INTO graph_nodes(cid,id,event) SELECT cid,id,id FROM events;
CREATE TRIGGER graph_event AFTER INSERT ON events BEGIN
 INSERT INTO graph_nodes(cid,id,event) VALUES(NEW.cid,NEW.id,NEW.id); END;
INSERT INTO graph_nodes(cid,id,run) SELECT cid,id,id FROM runs;
CREATE TRIGGER graph_run AFTER INSERT ON runs BEGIN
 INSERT INTO graph_nodes(cid,id,run) VALUES(NEW.cid,NEW.id,NEW.id); END;
INSERT INTO graph_nodes(cid,id,entity) SELECT cid,id,id FROM entities;
CREATE TRIGGER graph_entity AFTER INSERT ON entities BEGIN
 INSERT INTO graph_nodes(cid,id,entity) VALUES(NEW.cid,NEW.id,NEW.id); END;
CREATE TABLE relations(cid TEXT,id TEXT,src TEXT NOT NULL,dst TEXT NOT NULL,kind TEXT NOT NULL,
 reason TEXT NOT NULL,created TEXT NOT NULL,review TEXT NOT NULL,
 PRIMARY KEY(cid,id),UNIQUE(cid,src,dst,kind),CHECK(src<>dst),
 FOREIGN KEY(cid,src) REFERENCES graph_nodes,FOREIGN KEY(cid,dst) REFERENCES graph_nodes) WITHOUT ROWID;
CREATE TABLE entity_refs(cid TEXT,owner TEXT,eid TEXT,PRIMARY KEY(cid,owner,eid),
 FOREIGN KEY(cid,owner) REFERENCES entities,FOREIGN KEY(cid,eid) REFERENCES evidence) WITHOUT ROWID;
CREATE TABLE relation_refs(cid TEXT,owner TEXT,eid TEXT,PRIMARY KEY(cid,owner,eid),
 FOREIGN KEY(cid,owner) REFERENCES relations,FOREIGN KEY(cid,eid) REFERENCES evidence) WITHOUT ROWID;
CREATE TABLE graph_positions(cid TEXT,id TEXT,x REAL NOT NULL,y REAL NOT NULL,
 PRIMARY KEY(cid,id),FOREIGN KEY(cid,id) REFERENCES graph_nodes) WITHOUT ROWID;
INSERT INTO migrations(version) VALUES(4);
COMMIT;
