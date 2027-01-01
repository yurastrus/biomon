-- One line per object: everything a working database consists of. Run on both sides, then diff.
\set QUIET on
\pset format unaligned
\pset tuples_only on
\pset fieldsep '|'
set search_path = pg_catalog; set timezone = 'UTC';
create function pg_temp.skip(o oid, c regclass) returns bool language sql stable as
 $$select exists(select 1 from pg_depend where objid=o and classid=c and deptype='e')$$;
with ns as (select oid, nspname from pg_namespace where nspname !~ '^pg_' and nspname<>'information_schema')
select 'extension', extname, extversion, '' from pg_extension
union all select 'schema', nspname, pg_get_userbyid(nspowner), nspacl::text from pg_namespace where oid in (select oid from ns)
union all select 'relation '||relkind::text, nspname||'.'||relname, pg_get_userbyid(relowner)||' '||relpersistence::text||' rls='||relrowsecurity, (select string_agg(x::text, ',' order by x::text) from unnest(relacl) x)
  from pg_class c join ns on ns.oid=relnamespace where relkind in ('r','v','m','S','f','p') and not pg_temp.skip(c.oid,'pg_class')
union all select 'column', nspname||'.'||relname||'.'||attname, format_type(atttypid,atttypmod)||' notnull='||attnotnull||' id='||attidentity::text||' gen='||attgenerated::text, pg_get_expr(adbin,adrelid)
  from pg_attribute a join pg_class c on c.oid=attrelid join ns on ns.oid=relnamespace left join pg_attrdef d on adrelid=attrelid and adnum=attnum
  where attnum>0 and not attisdropped and relkind in ('r','v','m','f','p') and not pg_temp.skip(c.oid,'pg_class')
union all select 'index', nspname||'.'||c.relname, pg_get_indexdef(i.indexrelid), 'valid='||indisvalid
  from pg_index i join pg_class c on c.oid=indexrelid join ns on ns.oid=relnamespace where not pg_temp.skip(i.indrelid,'pg_class')
union all select 'constraint '||contype::text, nspname||'.'||coalesce(conrelid::regclass::text,'')||'.'||conname, pg_get_constraintdef(k.oid), 'validated='||convalidated
  from pg_constraint k join ns on ns.oid=connamespace where not pg_temp.skip(k.oid,'pg_constraint') and not pg_temp.skip(conrelid,'pg_class')
union all select 'trigger', tgrelid::regclass::text||'.'||tgname, pg_get_triggerdef(oid), 'enabled='||tgenabled::text from pg_trigger t where not tgisinternal and not pg_temp.skip(oid,'pg_trigger')
union all select 'function', nspname||'.'||proname||'('||pg_get_function_identity_arguments(p.oid)||')', md5(prosrc||coalesce(probin,''))||' '||pg_get_userbyid(proowner), proacl::text
  from pg_proc p join ns on ns.oid=pronamespace where not pg_temp.skip(p.oid,'pg_proc')
union all select 'view', nspname||'.'||relname, md5(pg_get_viewdef(c.oid)), '' from pg_class c join ns on ns.oid=relnamespace where relkind in ('v','m') and not pg_temp.skip(c.oid,'pg_class')
union all select 'type', nspname||'.'||typname, typtype::text, (select string_agg(enumlabel,',' order by enumsortorder) from pg_enum where enumtypid=t.oid)
  from pg_type t join ns on ns.oid=typnamespace where typtype in ('e','d') and not pg_temp.skip(t.oid,'pg_type')
union all select 'foreign server', srvname, (select string_agg(x::text, ',' order by x::text) from unnest(srvoptions) x), pg_get_userbyid(srvowner) from pg_foreign_server
union all select 'user mapping', srvname||'.'||usename, md5((select string_agg(x::text, ',' order by x::text) from unnest(umoptions) x)), '' from pg_user_mappings
union all select 'policy', polrelid::regclass::text||'.'||polname, pg_get_expr(polqual,polrelid), '' from pg_policy
union all select 'comment', classoid::regclass::text||' '||coalesce(to_regclass(objoid::regclass::text)::text,'')||'.'||objsubid, md5(description), '' from pg_description where classoid='pg_class'::regclass and objoid>=16384 and not pg_temp.skip(objoid,'pg_class')
union all select 'default acl', coalesce(n.nspname,'*'), defaclobjtype::text||' '||pg_get_userbyid(defaclrole), (select string_agg(x::text, ',' order by x::text) from unnest(defaclacl) x) from pg_default_acl left join pg_namespace n on n.oid=defaclnamespace
union all select 'DATABASE', datname, pg_get_userbyid(datdba)||' '||datcollate||' '||pg_encoding_to_char(encoding), datacl::text from pg_database where datname=current_database()
union all select 'DATABASE setting', current_database(), unnest(setconfig), coalesce(setrole::regrole::text,'') from pg_db_role_setting where setdatabase=(select oid from pg_database where datname=current_database())
order by 1,2,3,4;
