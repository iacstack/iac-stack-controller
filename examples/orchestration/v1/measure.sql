-- Synthetic or sanitized inputs only. All times are seconds in one UTC epoch.
-- One row per logical request, including its internal retries.
CREATE TABLE requests(
 id TEXT PRIMARY KEY, tool TEXT NOT NULL, path_version TEXT NOT NULL,
 origin TEXT CHECK(origin IN ('portal','other')), accepted INTEGER NOT NULL,
 started INTEGER, verified INTEGER, available INTEGER,
 outcome TEXT CHECK(outcome IN ('verified','failed','rejected','pending')) NOT NULL,
 CHECK(started IS NULL OR started>=accepted),
 CHECK(verified IS NULL OR (started IS NOT NULL AND verified>=started)),
 CHECK(available IS NULL OR (verified IS NOT NULL AND available>=verified)),
 CHECK(outcome!='verified' OR verified IS NOT NULL)
);
CREATE TABLE reviews(id TEXT PRIMARY KEY, opened INTEGER NOT NULL, decided INTEGER,
 expires INTEGER NOT NULL, CHECK(expires>opened),
 CHECK(decided IS NULL OR decided>=opened AND decided<expires));
CREATE TABLE periods(target TEXT, first_seen INTEGER NOT NULL, restored INTEGER,
 continuous INTEGER NOT NULL CHECK(continuous IN (0,1)),
 PRIMARY KEY(target,first_seen), CHECK(restored IS NULL OR restored>=first_seen));
CREATE TABLE coverage(target TEXT PRIMARY KEY, eligible INTEGER NOT NULL, configured INTEGER,
 fresh INTEGER CHECK(fresh IN (0,1)));
CREATE TABLE adoption(person TEXT, stage TEXT, elapsed INTEGER, edits INTEGER,
 assists INTEGER, repeats INTEGER, interventions INTEGER, PRIMARY KEY(person,stage));
CREATE TABLE timings(profile TEXT, trial INTEGER, id TEXT,
 queue REAL CHECK(queue>=0), completion REAL CHECK(completion>=queue),
 PRIMARY KEY(profile,trial,id));

CREATE VIEW provisioning AS
WITH ranked AS (
 SELECT tool,verified-started AS seconds,
 row_number() OVER (PARTITION BY tool ORDER BY verified-started) AS n,
 count(*) OVER (PARTITION BY tool) AS total FROM requests WHERE verified IS NOT NULL
)
SELECT tool,count(*) samples,avg(seconds) mean,
 min(CASE WHEN n*100>=95*total THEN seconds END) p95 FROM ranked GROUP BY tool;

CREATE VIEW path_results AS
SELECT path_version,
 1.0*sum(outcome='verified')/nullif(sum(outcome IN ('verified','failed')),0) success,
 sum(outcome='pending') pending,sum(outcome='rejected') rejected,
 avg(CASE WHEN origin='portal' THEN available-accepted END) mean_availability,
 1.0*sum(origin='portal')/nullif(count(origin),0) self_service,
 sum(origin IS NULL) unknown_origin FROM requests GROUP BY path_version;

CREATE VIEW drift_repair AS SELECT target,
 CASE WHEN continuous=1 THEN restored-first_seen END seconds,
 restored IS NULL open,continuous=0 gap FROM periods;
CREATE VIEW monitoring AS SELECT sum(configured=1) configured,
 sum(fresh IS NULL) unknown,avg(fresh) covered FROM coverage WHERE eligible=1;

CREATE VIEW latency AS
WITH samples AS (
 SELECT profile,trial,'queue' metric,queue seconds FROM timings
 UNION ALL SELECT profile,trial,'completion',completion FROM timings
), ranked AS (
 SELECT *,row_number() OVER(PARTITION BY profile,trial,metric ORDER BY seconds) n,
 count(*) OVER(PARTITION BY profile,trial,metric) total FROM samples WHERE seconds IS NOT NULL
)
SELECT profile,trial,metric,count(*) samples,
 min(CASE WHEN n*100>=50*total THEN seconds END) p50,
 min(CASE WHEN n*100>=95*total THEN seconds END) p95,
 min(CASE WHEN n*100>=99*total THEN seconds END) p99
 FROM ranked GROUP BY profile,trial,metric;

CREATE TABLE snapshot(as_of INTEGER NOT NULL);
CREATE VIEW review_wait AS
SELECT id,CASE WHEN decided IS NOT NULL THEN 'decided'
 WHEN as_of>=expires THEN 'expired' ELSE 'open' END AS state,
 coalesce(decided,min(as_of,expires))-opened seconds
 FROM reviews CROSS JOIN snapshot WHERE opened<=as_of AND (decided IS NULL OR decided<=as_of);
CREATE VIEW adoption_effort AS
SELECT stage,count(*) participants,avg(elapsed) mean_seconds,
 sum(edits) edits,sum(assists) assists,sum(repeats) repeats,
 sum(interventions) interventions FROM adoption GROUP BY stage;
