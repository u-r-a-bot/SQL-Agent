import os
import sqlite3
import re, json
from typing import Union
from pathlib import PosixPath
from dotenv import load_dotenv
import google.generativeai as genai
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
from Tools import ALL_TOOLS, TOOL_REGISTRY

load_dotenv()
genai.configure(api_key=os.environ.get("GEMINI_API"))
console = Console()

def get_db_schema_summary(cursor):
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = [t[0] for t in cursor.fetchall()]
    schema_info = []
    for t in tables:
        cursor.execute(f"PRAGMA table_info({t});")
        cols = [c[1] for c in cursor.fetchall()]
        schema_info.append(f"- {t} ({', '.join(cols)})")
    return "\n".join(schema_info)

class Agent:
    def __init__(self, file_name: Union[str, PosixPath], model_name: str, max_steps: int = 10):
        self.db_path = file_name
        self.model_name = model_name
        self.connection = sqlite3.connect(file_name)
        self.cursor = self.connection.cursor()
        self.tools = ALL_TOOLS
        self.tool_registry = TOOL_REGISTRY
        self.max_steps = max_steps
        schema_text = get_db_schema_summary(self.cursor)
        self.system_prompt = f"""
You are a helpful SQL Database Agent that interacts with a SQLite database in read-only mode.

Database schema:
{schema_text}

Respond strictly in this reasoning structure:
THOUGHT: <reasoning>
ACTION: <tool_name>{{"<arg>":"<value>"}}
OBSERVATION: <tool output>
THOUGHT: <final reasoning>
FINAL ANSWER: <answer to user>
Rules:
- Use only SELECT statements.
- Never modify the database.
- Match column and table names exactly.
"""
        self.model = genai.GenerativeModel(
            model_name=self.model_name,
            system_instruction=self.system_prompt,
            tools=self.tools
        )
        self.chat = self.model.start_chat(enable_automatic_function_calling=False)

    def _format_result(self, result):
        if result is None:
            return "No result returned."
        if isinstance(result, dict) and "columns" in result and "rows" in result:
            table = Table(show_header=True, header_style="bold cyan")
            for c in result["columns"]:
                table.add_column(str(c))
            for r in result["rows"]:
                table.add_row(*[str(x) for x in r])
            with console.capture() as capture:
                console.print(table)
            return capture.get()
        elif isinstance(result, list):
            return "\n".join([str(i) for i in result])
        else:
            return str(result)

    def _parse_response(self, text: str):
        t = re.search(r"THOUGHT:(.*?)(?=ACTION:|FINAL ANSWER:|$)", text, re.DOTALL)
        a = re.search(r"ACTION:\s*(\w+)\s*(\{.*?\})", text, re.DOTALL)
        f = re.search(r"FINAL ANSWER:(.*)", text, re.DOTALL)
        thought = t.group(1).strip() if t else None
        action_name, action_args, final = None, {}, f.group(1).strip() if f else None
        if a:
            action_name = a.group(1).strip()
            try:
                action_args = json.loads(a.group(2))
            except:
                action_args = {}
        return thought, action_name, action_args, final

    def run(self, user_query: str):
        console.print(Panel(f"[bold cyan]{user_query}[/bold cyan]", title="User", border_style="cyan"))
        history = [user_query]
        for step in range(self.max_steps):
            response = self.chat.send_message("\n".join(history) + "\nAlways follow the THOUGHT–ACTION–OBSERVATION–FINAL ANSWER structure.")
            part = response.candidates[0].content.parts[0]
            if hasattr(part, "function_call") and part.function_call:
                fn = part.function_call
                name, args = fn.name, dict(fn.args)
                thought_text = f"I will call the tool '{name}' with arguments {args} to retrieve the required data."
                console.print(Panel(thought_text, title=f"Step {step+1}: Thought", border_style="white"))
                console.print(Panel(f"{name}({args})", title=f"Step {step+1}: Action", border_style="yellow"))
                obs = None
                if name in self.tool_registry:
                    try:
                        obs = self.tool_registry[name](cursor=self.cursor, **args)
                    except Exception as e:
                        obs = f"Tool error: {e}"
                obs_text = self._format_result(obs)
                console.print(Panel(Text(obs_text), title="Observation", border_style="blue"))
                history.append(f"THOUGHT: {thought_text}")
                history.append(f"OBSERVATION: {obs_text}")
                continue
            text = getattr(response, "text", "")
            thought, action, args, final = self._parse_response(text)
            if thought:
                console.print(Panel(thought, title=f"Step {step+1}: Thought", border_style="white"))
                history.append(f"THOUGHT: {thought}")
            if action:
                console.print(Panel(f"{action}({args})", title=f"Step {step+1}: Action", border_style="yellow"))
                obs = None
                if action in self.tool_registry:
                    try:
                        obs = self.tool_registry[action](cursor=self.cursor, **args)
                    except Exception as e:
                        obs = f"Tool error: {e}"
                obs_text = self._format_result(obs)
                console.print(Panel(Text(obs_text), title="Observation", border_style="blue"))
                history.append(f"OBSERVATION: {obs_text}")
            if final:
                console.print(Panel(f"[bold green]{final}[/bold green]", title="Final Answer", border_style="green"))
                break

    def __del__(self):
        self.connection.close()
