import sqlite3

ROW_LIMIT = 100

# Tool 1: List Tables
def list_tables(cursor: sqlite3.Cursor):
    """Lets you list all the tables from the database"""
    query = "SELECT name FROM sqlite_master where type='table';"
    cursor.execute(query)
    tables = cursor.fetchall()
    table_names = [table[0] for table in tables]
    return table_names

list_tables_tool = {
    "name":"list_tables_tool",
    "description":"Lets you list all the tables from the database. Returns a list of table names.",
    "parameters":{
        "type":"object",
        "properties": {}
    }
}
# Tool 2: Describe Table

def describe_table(cursor:sqlite3.Cursor, table_name:str):
    """Gets schema (columns, types) and row count for a specific table."""
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    valid_tables = [row[0] for row in cursor.fetchall()]
    if table_name not in valid_tables:
        return f"Error: Table '{table_name}' does not exist. Use list_tables() to see available tables."
    schema_query = f"PRAGMA table_info({table_name})"
    cursor.execute(schema_query)
    columns = cursor.fetchall()
    column_details = [f"{col[1]} ({col[2]})" for col in columns]
    count_query = f"SELECT COUNT(*) FROM {table_name};"
    cursor.execute(count_query)
    row_count = cursor.fetchone()[0]
    return f"Table '{table_name}' has {row_count} rows. Columns: [{', '.join(column_details)}]"

describe_table_tool = {
    "name":"describe_table_tool",
    "description":"Gets schema details (columns and types) and row count for a specific table.",
    "parameters":{
        "type":"object",
        "properties":{
            "table_name":{
                "type":"string",
                "description":"The name of the table to describe."
            }
        },
        "required":["table_name"]
    }
}


def query_database(cursor:sqlite3.Cursor, query:str):
    """Executes a safe, read-only SELECT query. Enforces a {ROW_LIMIT} row limit."""
    if not query.strip().lower().startswith('select'):
        return "Error Only Select queries are allowed"
    enforced_query = query.strip()
    if "limit" not in enforced_query.lower():
        if enforced_query.endswith(";"):
            enforced_query = enforced_query[:-1] + f" LIMIT {ROW_LIMIT};"
        else:
            enforced_query = enforced_query + f" LIMIT {ROW_LIMIT};"
    try:
        cursor.execute(enforced_query)
        rows = cursor.fetchall()

        if not rows:
            return "Query Executed Successfully but returned no results"
        column_names = [desc[0] for desc in cursor.description]
        return {"columns": column_names, "rows": rows}
    except sqlite3.Error as e:
        return f"SQL Error: {e}"

query_database_tool = {
    "name":"query_database_tool",
    "description":"Executes a safe, read-only SELECT query. Enforces a {ROW_LIMIT} row limit.",
    "parameters":{
        "type":"object",
        "properties":{
            "query":{
                "type":"string",
                "description":"The SELECT-only SQL query to execute."
            }
        },
        "required":["query"]
    }
}

ALL_TOOLS = [
    list_tables_tool,
    query_database_tool,
    describe_table_tool
]

TOOL_REGISTRY = {
    "list_tables": list_tables,
    "describe_table": describe_table,
    "query_database": query_database,
}

