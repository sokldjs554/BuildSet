GRANT USAGE ON SCHEMA bs TO team_web;
GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA bs TO team_web;
GRANT UPDATE ON bs.throttle,bs.members TO team_web;
GRANT DELETE ON bs.sessions,bs.tickets,bs.members,bs.throttle TO team_web;
GRANT SELECT,INSERT ON public.bs_reference TO team_web;
GRANT UPDATE(salt,verifier) ON bs.accounts TO team_web;
