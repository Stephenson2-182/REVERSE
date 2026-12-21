BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS availability(
 cid TEXT, eid TEXT, available REAL NOT NULL, PRIMARY KEY(cid,eid),
 FOREIGN KEY(cid,eid) REFERENCES evidence);
CREATE TABLE IF NOT EXISTS events(
 cid TEXT REFERENCES cases,id TEXT,title TEXT NOT NULL,description TEXT,category TEXT,
 source TEXT,kind TEXT,lo REAL,hi REAL,available REAL,identity TEXT,precedes TEXT,
 PRIMARY KEY(cid,id),FOREIGN KEY(cid,precedes) REFERENCES events);
CREATE TABLE IF NOT EXISTS event_links(
 cid TEXT,event TEXT,eid TEXT,PRIMARY KEY(cid,event,eid),
 FOREIGN KEY(cid,event) REFERENCES events,FOREIGN KEY(cid,eid) REFERENCES evidence);
INSERT OR IGNORE INTO migrations(version) VALUES(3);
COMMIT;
