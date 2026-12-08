ALTER TABLE lnz_repl112c_journal ADD CONSTRAINT lnz_c8_completion_pair CHECK ((response IS NULL) = (completion_generation IS NULL)) NOT VALID;
CREATE FUNCTION lnz_c8_guard() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP = 'DELETE' THEN RAISE EXCEPTION 'journal deletion forbidden' USING ERRCODE='23514'; END IF;
 IF TG_OP = 'UPDATE' THEN
  IF ROW(OLD.run_id,OLD.seq,OLD.command,OLD.command_hash,OLD.generation) IS DISTINCT FROM ROW(NEW.run_id,NEW.seq,NEW.command,NEW.command_hash,NEW.generation) THEN RAISE EXCEPTION 'journal identity immutable' USING ERRCODE='23514'; END IF;
  IF OLD.response IS NOT NULL AND NEW IS DISTINCT FROM OLD THEN RAISE EXCEPTION 'completed journal immutable' USING ERRCODE='23514'; END IF;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER lnz_c8_guard_trigger BEFORE UPDATE OR DELETE ON lnz_repl112c_journal FOR EACH ROW EXECUTE FUNCTION lnz_c8_guard();

CREATE FUNCTION lnz_c8_no_truncate() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE EXCEPTION 'journal truncate forbidden' USING ERRCODE='23514'; END $$;
CREATE TRIGGER lnz_c8_truncate_trigger BEFORE TRUNCATE ON lnz_repl112c_journal FOR EACH STATEMENT EXECUTE FUNCTION lnz_c8_no_truncate();
