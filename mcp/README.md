# MemoryMesh MCP server

Gives Claude (or any MCP-capable AI agent) MemoryMesh as long-term memory. Every write still goes through the
decision engine, so an agent can't silently overwrite a fact: duplicates are skipped, dated changes keep history,
and contradictions are held until the user decides.

## Tools

| Tool | What it does |
|---|---|
| `recall` | Answers a question from verified memory, with sources. Optional `as_of` date for point-in-time answers. |
| `remember` | Stores a fact. Reports whether it was saved, replaced an older value, skipped as a duplicate, or held as a conflict. |
| `list_conflicts` | Shows contradictions waiting for a decision. |
| `resolve_conflict` | Records the user's decision on a conflict. |
| `memory_history` | Shows every version of a fact over time. |

## Setup

1. Start the MemoryMesh backend (see the main README).
2. Install the server's dependencies into the project virtual environment (Python 3.10+):

   ```powershell
   .\.venv\Scripts\python -m pip install -r mcp\requirements.txt
   ```

3. Add it to your MCP client. For Claude Desktop, edit `claude_desktop_config.json`:

   ```json
   {
     "mcpServers": {
       "memorymesh": {
         "command": "C:\\path\\to\\MemoryMesh\\.venv\\Scripts\\python.exe",
         "args": ["C:\\path\\to\\MemoryMesh\\mcp\\memorymesh_mcp.py"],
         "env": {
           "MEMORYMESH_URL": "http://localhost:8000",
           "MEMORYMESH_EMAIL": "you@example.com",
           "MEMORYMESH_PASSWORD": "your-password"
         }
       }
     }
   }
   ```

   Leave out the email and password to use the demo workspace. You can also pass `MEMORYMESH_TOKEN` instead.

4. Restart the client and ask something like "What Python version does the staging server use?" or tell it
   "The billing API now uses PostgreSQL".
