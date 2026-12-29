-- RAG chatbot data (#26, #33). Run in the Supabase SQL editor; safe to re-run after a change.
-- RLS is on with no policies: the browser (publishable/anon key) can't read or write;
-- only the server and tools/supabase_seed.mjs (secret key) can.

create table if not exists projects (
  id             text primary key,          -- project slug, e.g. bishan-terraces
  name           text not null,
  town           text,
  status         text,                      -- upcoming / launched / ...
  launch         text,                      -- e.g. "Oct 2025"
  kind           text,
  classification text,
  units          int,
  flat_types     text[],
  data           jsonb not null,            -- prices, value, commute, amenities, ... (see KEEP in the seed)
  updated        date
);

create table if not exists chunks (
  id         text primary key,              -- hash of source + chunk number
  kind       text not null check (kind in ('hdb', 'app')),
  source     text not null,                 -- repo path
  source_url text,
  title      text not null,
  section    text,                          -- markdown heading (app docs)
  page       int,                           -- PDF page (hdb docs)
  n          int not null,
  text       text not null,
  fetched    date,
  fts        tsvector generated always as (to_tsvector('english', coalesce(title, '') || ' ' || text)) stored
);
create index if not exists chunks_fts on chunks using gin (fts);
create index if not exists chunks_kind on chunks (kind);

-- Keyword search (#26 decision 2: no embeddings). Ranked by how many different query words a chunk holds, then by
-- ts_rank, so a full question still finds something and one repeated word can't win. Identical text shows once.
create or replace function search_chunks(query text, kind text, k int default 6)
returns table (title text, section text, page int, text text, source text, source_url text, fetched date)
language sql stable set search_path = public as $$
  with q as (
    select replace(plainto_tsquery('english', query)::text, '&', '|')::tsquery as any_word,
           tsvector_to_array(to_tsvector('english', query)) as words
  ), hits as (
    select distinct on (md5(c.text)) c.*, ts_rank(c.fts, q.any_word, 1) as score,
           (select count(*) from unnest(q.words) w where w = any(tsvector_to_array(c.fts))) as matched
    from chunks c, q
    where c.kind = search_chunks.kind and c.fts @@ q.any_word
    order by md5(c.text), c.fetched desc, c.id
  )
  select h.title, h.section, h.page, h.text, h.source, h.source_url, h.fetched
  from hits h order by h.matched desc, h.score desc, h.id limit least(greatest(k, 1), 20)
$$;

-- Daily question limits for /api/chat: one row per visitor (keyed hash of the IP, never the address) plus '*' for the
-- whole site. Rows from earlier days are deleted by the next question.
create table if not exists chat_usage (
  day date not null,
  who text not null,
  n   int  not null,
  primary key (day, who)
);

-- Counts one question. 'ok', or which limit is used up: 'visitor' or 'day'.
create or replace function chat_allow(visitor text, per_visitor int, per_day int) returns text
language plpgsql set search_path = public as $$
declare
  today date := (now() at time zone 'Asia/Singapore')::date;
  used int;
begin
  delete from chat_usage u where u.day < today;
  insert into chat_usage as u values (today, visitor, 1) on conflict (day, who) do update set n = u.n + 1 returning u.n into used;
  if used > per_visitor then return 'visitor'; end if;            -- not counted against everyone else
  insert into chat_usage as u values (today, '*', 1) on conflict (day, who) do update set n = u.n + 1 returning u.n into used;
  if used > per_day then return 'day'; end if;
  return 'ok';
end $$;

alter table chat_usage enable row level security;
alter table projects enable row level security;
alter table chunks enable row level security;

-- the Data API only sees granted tables; grant the secret key's role only, never anon/authenticated
grant select, insert, update, delete on projects, chunks, chat_usage to service_role;
revoke execute on function search_chunks(text, text, int) from public, anon, authenticated;
grant execute on function search_chunks(text, text, int) to service_role;
revoke execute on function chat_allow(text, int, int) from public, anon, authenticated;
grant execute on function chat_allow(text, int, int) to service_role;
