-- Applied to the shared Supabase project on 2026-11-27.
-- Semantic search for the assistant: Open-weight embeddings (Qwen3-Embedding-0.6B, 1024 dims) of call summaries and transcript windows.
create extension if not exists vector with schema extensions;

create table public.call_embeddings (
  id bigint generated always as identity primary key,
  call_id uuid not null references public.calls(id) on delete cascade,
  company_id uuid not null references public.companies(id) on delete cascade,
  kind text not null check (kind in ('summary', 'transcript')),
  seg_from integer,
  seg_to integer,
  start_sec numeric,
  content text not null,
  embedding extensions.vector(1024) not null,
  created_at timestamptz not null default now()
);

create index call_embeddings_call_id_idx on public.call_embeddings (call_id);
create index call_embeddings_company_id_idx on public.call_embeddings (company_id);
create index call_embeddings_embedding_idx on public.call_embeddings
  using hnsw (embedding extensions.vector_cosine_ops);

alter table public.call_embeddings enable row level security;
-- Same access model as the other Spectral tables: only the backend's key reaches them.
create policy "spectral backend all" on public.call_embeddings for all to anon using (true) with check (true);

-- Nearest chunks for one company, optionally inside one call.
create or replace function public.match_call_embeddings(
  p_company_id uuid,
  p_query extensions.vector(1024),
  p_count integer default 20,
  p_call_id uuid default null
)
returns table (
  id bigint,
  call_id uuid,
  kind text,
  seg_from integer,
  seg_to integer,
  start_sec numeric,
  content text,
  similarity double precision
)
language plpgsql
set search_path = ''
as $$
begin
  -- Keep scanning the HNSW index until enough rows pass the company filter.
  perform set_config('hnsw.iterative_scan', 'relaxed_order', true);
  return query
  select e.id, e.call_id, e.kind, e.seg_from, e.seg_to, e.start_sec, e.content,
         1 - (e.embedding operator(extensions.<=>) p_query) as similarity
  from public.call_embeddings e
  where e.company_id = p_company_id
    and (p_call_id is null or e.call_id = p_call_id)
  order by e.embedding operator(extensions.<=>) p_query
  limit least(greatest(p_count, 1), 100);
end;
$$;

revoke execute on function public.match_call_embeddings(uuid, extensions.vector, integer, uuid) from public, authenticated;
grant execute on function public.match_call_embeddings(uuid, extensions.vector, integer, uuid) to anon, service_role;
