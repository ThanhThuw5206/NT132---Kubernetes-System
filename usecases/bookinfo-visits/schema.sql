BEGIN;
SELECT pg_advisory_xact_lock(13205);

CREATE TABLE IF NOT EXISTS public.bookinfo_page_views (
    id uuid PRIMARY KEY,
    visited_at timestamptz NOT NULL
);

CREATE INDEX IF NOT EXISTS bookinfo_page_views_visited_at_idx
    ON public.bookinfo_page_views (visited_at);

SELECT format('CREATE ROLE bookinfo_visit_writer LOGIN PASSWORD %L', :'writer_password')
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'bookinfo_visit_writer')
\gexec
SELECT format('ALTER ROLE bookinfo_visit_writer LOGIN PASSWORD %L', :'writer_password')
\gexec
GRANT USAGE ON SCHEMA public TO bookinfo_visit_writer;
GRANT INSERT (id, visited_at) ON public.bookinfo_page_views TO bookinfo_visit_writer;

COMMIT;
