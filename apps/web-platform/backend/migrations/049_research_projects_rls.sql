-- Research Board project persistence table with strict owner isolation RLS.
CREATE TABLE IF NOT EXISTS public.research_projects (
  id TEXT PRIMARY KEY,
  owner_id TEXT DEFAULT current_setting('request.jwt.claim.sub', true),
  title TEXT NOT NULL,
  notes TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'inbox' CHECK (status IN ('inbox', 'researching', 'ready')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.research_projects
  ADD COLUMN IF NOT EXISTS owner_id TEXT DEFAULT current_setting('request.jwt.claim.sub', true);

CREATE INDEX IF NOT EXISTS idx_research_projects_owner_created
  ON public.research_projects(owner_id, created_at DESC);

ALTER TABLE public.research_projects ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS cognix_anon_deny_research_projects ON public.research_projects;
CREATE POLICY cognix_anon_deny_research_projects
  ON public.research_projects FOR ALL TO anon
  USING (false)
  WITH CHECK (false);

DROP POLICY IF EXISTS cognix_authenticated_research_projects ON public.research_projects;
CREATE POLICY cognix_authenticated_research_projects
  ON public.research_projects FOR ALL TO authenticated
  USING (owner_id IS NOT NULL AND owner_id = current_setting('request.jwt.claim.sub', true))
  WITH CHECK (owner_id IS NOT NULL AND owner_id = current_setting('request.jwt.claim.sub', true));
