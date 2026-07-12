# Office Information Agent with Oracle and Vector Search

The office agent converts a natural-language office question into a selection from an approved Oracle SQL catalog. It never generates or executes arbitrary SQL.

## How it works

1. Administrators define approved read-only Oracle queries in `config/oracle_queries.json`.
2. The agent embeds each query description and its example questions with `sentence-transformers/all-MiniLM-L6-v2`.
3. Vectors are stored locally in `data/office_query_index.npz`.
4. A user's question is embedded and compared with the catalog using cosine similarity.
5. The best query must meet `OFFICE_MIN_SCORE`.
6. Required bind parameters are validated.
7. Oracle executes the pre-approved SQL with bind variables.
8. At most `OFFICE_MAX_ROWS` rows are returned.

This vector index contains query descriptions, examples, IDs, and embeddings—not office database rows.

## Oracle configuration

Add credentials to `.env`:

```dotenv
ORACLE_USER=office_readonly
ORACLE_PASSWORD=replace-with-secret
ORACLE_DSN=database.company.local:1521/ORCLPDB1

OFFICE_QUERY_CATALOG=./config/oracle_queries.json
OFFICE_VECTOR_INDEX=./data/office_query_index.npz
OFFICE_EMBED_MODEL=sentence-transformers/all-MiniLM-L6-v2
OFFICE_MIN_SCORE=0.35
OFFICE_MAX_ROWS=100
```

Use a dedicated Oracle account that has `SELECT` access only to approved views. Do not use a schema owner, DBA account, or write-capable application account.

The default Python Oracle driver uses Thin mode, so Oracle Instant Client is not normally required. Your company network must allow access to the Oracle host and port.

## Configure approved queries

Edit `config/oracle_queries.json`. The included examples are disabled because their view names are placeholders.

Example:

```json
{
  "id": "employee_by_id",
  "enabled": true,
  "description": "Find office employee information using an employee ID.",
  "examples": [
    "Who is employee 1042?",
    "Show the job title and office for an employee."
  ],
  "parameters": ["employee_id"],
  "sql": "SELECT employee_id, full_name, job_title, department_name FROM approved_employee_directory_v WHERE employee_id = :employee_id"
}
```

Each entry requires:

- A unique `id`.
- A clear `description` used for semantic routing.
- Several realistic `examples` matching how employees ask questions.
- An explicit `parameters` list.
- Read-only `SELECT` or `WITH` SQL using Oracle bind variables.
- `enabled: true` only after the SQL has been reviewed.

The server rejects catalogs containing write or DDL keywords such as `INSERT`, `UPDATE`, `DELETE`, `MERGE`, `DROP`, `ALTER`, and `TRUNCATE`.

## Build the vector index

After enabling or changing queries, call the MCP tool:

```text
rebuild_office_vector_index
```

Or call the HTTP endpoint:

```text
POST /v1/office/rebuild-index
```

If the index is missing or its query IDs no longer match the catalog, it is rebuilt automatically on the next office question. The embedding model is public and downloads anonymously from Hugging Face on first use.

## Ask through MCP

Tool:

```text
office_agent
```

Arguments:

```json
{
  "question": "Who is employee 1042?",
  "parameters_json": "{\"employee_id\": 1042}"
}
```

The response includes the selected query ID, semantic match score, returned row count, and rows.

## Ask through HTTP

Endpoint:

```text
POST /v1/office/query
```

Request:

```json
{
  "question": "Who is employee 1042?",
  "parameters": {
    "employee_id": 1042
  }
}
```

Example response shape:

```json
{
  "query_id": "employee_by_id",
  "match_score": 0.82,
  "row_count": 1,
  "rows": [
    {
      "employee_id": 1042,
      "full_name": "Example Employee",
      "job_title": "Example Title",
      "department_name": "Example Department"
    }
  ]
}
```

## Parameter handling

The agent intentionally does not ask the language model to write SQL. The calling application supplies structured bind parameters after collecting them from the user. Missing or unexpected parameters are rejected before opening an Oracle connection.

For a conversational UI, use this flow:

1. Send the natural-language question to the office endpoint.
2. If it reports required parameters, ask the user for them.
3. Resubmit with the `parameters` object.
4. Render the returned rows or ask the local chat model to summarize them.

## Security requirements

- Use a read-only Oracle user.
- Prefer curated database views that hide sensitive columns.
- Do not store passwords in committed files; `.env` is ignored by Git.
- Restrict API access before exposing it beyond localhost.
- Add employee authorization checks if different users may see different records.
- Log query IDs and requesting identities, but avoid logging passwords or unnecessary personal data.
- Review every enabled SQL definition.
- Keep `OFFICE_MAX_ROWS` conservative.
- Treat vector similarity as routing, not authorization.

The query catalog prevents arbitrary SQL, but it does not replace database privileges, row-level security, authentication, auditing, or organizational access policy.
