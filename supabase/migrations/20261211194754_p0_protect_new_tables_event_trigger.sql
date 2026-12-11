CREATE OR REPLACE FUNCTION public.p0_protect_new_tables()
RETURNS event_trigger LANGUAGE plpgsql SECURITY INVOKER SET search_path = pg_catalog AS $$
DECLARE t record;
BEGIN
  FOR t IN SELECT DISTINCT n.nspname, c.relname, c.relrowsecurity
    FROM pg_event_trigger_ddl_commands() d
    JOIN pg_class c ON d.classid = 'pg_class'::regclass AND d.objid = c.oid
    JOIN pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname IN ('public','analytics') AND c.relkind IN ('r','p')
  LOOP
    IF NOT t.relrowsecurity THEN
      EXECUTE format('ALTER TABLE %I.%I ENABLE ROW LEVEL SECURITY', t.nspname,t.relname);
    END IF;
    EXECUTE format('REVOKE ALL PRIVILEGES ON TABLE %I.%I FROM PUBLIC, anon, authenticated',t.nspname,t.relname);
  END LOOP;
END $$;
REVOKE ALL ON FUNCTION public.p0_protect_new_tables() FROM PUBLIC, anon, authenticated;
CREATE EVENT TRIGGER p0_protect_new_tables ON ddl_command_end
WHEN TAG IN ('CREATE TABLE','CREATE TABLE AS','SELECT INTO','ALTER TABLE')
EXECUTE FUNCTION public.p0_protect_new_tables();
