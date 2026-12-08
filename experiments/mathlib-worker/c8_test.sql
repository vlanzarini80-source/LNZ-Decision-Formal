\set ON_ERROR_STOP on
CREATE TABLE lnz_repl112c_journal(run_id text,seq int,command text,command_hash text,generation int,response text,response_hash text,completion_generation int,primary key(run_id,seq));
INSERT INTO lnz_repl112c_journal VALUES ('legacy',0,'c','h',1,'r','h',NULL);
\i c8_integrity.sql
INSERT INTO lnz_repl112c_journal VALUES ('test',0,'c','h',1,NULL,NULL,NULL);
DO $$ BEGIN
 BEGIN UPDATE lnz_repl112c_journal SET response='r' WHERE run_id='test'; RAISE EXCEPTION 'missing constraint'; EXCEPTION WHEN check_violation THEN NULL; END;
 BEGIN UPDATE lnz_repl112c_journal SET command='changed' WHERE run_id='test'; RAISE EXCEPTION 'missing identity guard'; EXCEPTION WHEN check_violation THEN NULL; END;
END $$;
BEGIN;
UPDATE lnz_repl112c_journal SET response='r',completion_generation=2 WHERE run_id='test';
ROLLBACK;
DO $$ BEGIN IF EXISTS(SELECT 1 FROM lnz_repl112c_journal WHERE run_id='test' AND response IS NOT NULL) THEN RAISE EXCEPTION 'rollback failed'; END IF; END $$;
UPDATE lnz_repl112c_journal SET response='r',completion_generation=2 WHERE run_id='test';
DO $$ BEGIN
 BEGIN UPDATE lnz_repl112c_journal SET response='different' WHERE run_id='test'; RAISE EXCEPTION 'missing immutable guard'; EXCEPTION WHEN check_violation THEN NULL; END;
 BEGIN DELETE FROM lnz_repl112c_journal WHERE run_id='test'; RAISE EXCEPTION 'missing delete guard'; EXCEPTION WHEN check_violation THEN NULL; END;
END $$;
INSERT INTO lnz_repl112c_journal VALUES ('race',0,'c','h',1,NULL,NULL,NULL);

DO $$ BEGIN
 BEGIN TRUNCATE lnz_repl112c_journal; RAISE EXCEPTION 'missing truncate guard'; EXCEPTION WHEN check_violation THEN NULL; END;
 IF NOT EXISTS(SELECT 1 FROM lnz_repl112c_journal WHERE run_id='legacy' AND response='r' AND completion_generation IS NULL) THEN RAISE EXCEPTION 'legacy altered'; END IF;
END $$;
