-- Row count and an order-independent content hash of every ordinary table. Read only.
\set QUIET on
\pset format unaligned
\pset tuples_only on
set timezone='UTC'; set jit=off; set statement_timeout='10min'; set idle_session_timeout=0;
set default_transaction_read_only=on;
select format($q$select %L, count(*), coalesce(sum(hashtextextended(t::text,0)::numeric),0) from only %I.%I t;$q$, n.nspname||'.'||c.relname, n.nspname, c.relname)
from pg_class c join pg_namespace n on n.oid=relnamespace
where relkind='r' and nspname !~ '^pg_' and nspname<>'information_schema'
  and not exists(select 1 from pg_depend d where d.objid=c.oid and d.classid='pg_class'::regclass and deptype='e')
order by 1 \gexec
select 'seq '||schemaname||'.'||sequencename, last_value from pg_sequences order by 1;
