# Reading Hermes sessions from state.db

Open read-only: `sqlite3 'file:/Users/<u>/.hermes/state.db?mode=ro'` (Python: `uri=True`).

Tables: `sessions(id, title, source, started_at, cwd, parent_session_id, archived, …)`,
`messages(session_id, role, content, tool_calls JSON, tool_name, timestamp, active, …)`.
Use `active=1` only (inactive rows are rewound/compacted). `tool_calls` is a JSON list of
`{function:{name, arguments}}`; tool results are `role='tool'` rows with `tool_name`.

## Sessions of a workstream / project dir
```sql
select id, title, datetime(started_at,'unixepoch') from sessions
where cwd like '<dir>%' and parent_session_id is null order by started_at;
```

## Duration
```sql
select (max(timestamp)-min(timestamp))/60.0 from messages where session_id='<id>' and active=1;
```
