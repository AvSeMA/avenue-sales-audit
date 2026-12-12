SET LOCAL lock_timeout='3s';
ALTER FUNCTION public.prevent_version_mutation() SET search_path TO pg_catalog, public, pg_temp;