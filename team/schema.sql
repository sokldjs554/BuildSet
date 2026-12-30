CREATE SCHEMA IF NOT EXISTS bs;
SET LOCAL search_path TO bs, pg_catalog;
CREATE TABLE IF NOT EXISTS accounts(
 org text NOT NULL, handle text NOT NULL, salt bytea NOT NULL, verifier bytea NOT NULL,
 owner boolean NOT NULL DEFAULT false, PRIMARY KEY(org,handle));
CREATE TABLE IF NOT EXISTS sessions(
 org text NOT NULL, id text NOT NULL, handle text NOT NULL, expiry timestamptz NOT NULL,
 PRIMARY KEY(org,id), FOREIGN KEY(org,handle) REFERENCES accounts);
CREATE TABLE IF NOT EXISTS projects(
 org text NOT NULL,id uuid NOT NULL,label text NOT NULL, PRIMARY KEY(org,id), UNIQUE(org,label));
CREATE TABLE IF NOT EXISTS members(
 org text NOT NULL,project uuid NOT NULL,handle text NOT NULL, access text NOT NULL CHECK(access IN ('admin','author','reviewer','reader')),
 PRIMARY KEY(org,project,handle), FOREIGN KEY(org,project) REFERENCES projects, FOREIGN KEY(org,handle) REFERENCES accounts);
CREATE TABLE IF NOT EXISTS tickets(
 org text NOT NULL, id text NOT NULL, project uuid NOT NULL, access text NOT NULL CHECK(access IN ('author','reviewer','reader')),
 expiry timestamptz NOT NULL, PRIMARY KEY(org,id), FOREIGN KEY(org,project) REFERENCES projects);
CREATE TABLE IF NOT EXISTS runs(
 org text NOT NULL,project uuid NOT NULL,id uuid NOT NULL, actor text NOT NULL, label text NOT NULL,
 made timestamptz NOT NULL DEFAULT now(), sha text NOT NULL, payload bytea NOT NULL,
 PRIMARY KEY(org,project,id), FOREIGN KEY(org,project) REFERENCES projects, FOREIGN KEY(org,actor) REFERENCES accounts);
CREATE TABLE IF NOT EXISTS decisions(
 org text NOT NULL,project uuid NOT NULL,run uuid NOT NULL, actor text NOT NULL,
 outcome text NOT NULL CHECK(outcome IN ('reviewed','revise')),made timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(org,project,run), FOREIGN KEY(org,project,run) REFERENCES runs, FOREIGN KEY(org,actor) REFERENCES accounts);
CREATE TABLE IF NOT EXISTS audit(
 org text NOT NULL,event uuid NOT NULL, project uuid, actor text NOT NULL, action text NOT NULL,
 target text, made timestamptz NOT NULL DEFAULT clock_timestamp(), PRIMARY KEY(org,event));
CREATE TABLE IF NOT EXISTS throttle(org text NOT NULL, id text NOT NULL, tries int NOT NULL, PRIMARY KEY(org,id));
CREATE OR REPLACE FUNCTION readonly_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'append only'; END $$;
DO $setup$
DECLARE t text;
BEGIN
 FOREACH t IN ARRAY ARRAY['accounts','sessions','projects','members','tickets','runs','decisions','audit','throttle']
 LOOP
   EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
   EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
   IF NOT EXISTS(SELECT 1 FROM pg_policies WHERE schemaname='bs' AND tablename=t AND policyname='org_guard') THEN
    EXECUTE format('CREATE POLICY org_guard ON %I USING (org=current_setting(''bs.org'',true)) WITH CHECK (org=current_setting(''bs.org'',true))', t);
   END IF;
 END LOOP;
 FOREACH t IN ARRAY ARRAY['audit','runs','decisions'] LOOP
   EXECUTE format('CREATE OR REPLACE TRIGGER immutable BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION bs.readonly_event()',t);
 END LOOP;
END $setup$;
CREATE TABLE IF NOT EXISTS public.bs_reference(id text primary key, packet bytea not null);
