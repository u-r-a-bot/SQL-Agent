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
from Tools import ALL_TOOLS, TOOL_REGISTRY, ROW_LIMIT


load_dotenv()
genai.configure(api_key=os.environ.get("GEMINI_API"))

console = Console()


def get_db_schema_summary(cursor):
    """Fetch table names and column names for schema-aware prompting."""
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

        # Load schema info dynamically
        schema_text = get_db_schema_summary(self.cursor)

        self.system_prompt = f"""
You are a helpful, read-only SQL Database Agent for a SQLite database.

Below is the database schema (tables and columns):

{schema_text}

Use the schema above to ensure you always use correct column and table names.

Your job is to answer user questions by generating SQL queries and interacting with the database using the provided tools.

Follow this strict format (ReAct loop):

THOUGHT: <Your reasoning>
ACTION: <tool_name>{{"<arg_name>": "<arg_value>"}}
OBSERVATION: <The tool result>
(repeat if needed)
THOUGHT: <Final reasoning before answering>
FINAL ANSWER: <Your final answer>

⚠️ Rules:
- Only use SELECT statements.
- Column names and table names are case-sensitive. Match them *exactly*.
- Use proper JOINs and aliases based on the schema.
- Never assume column names; always refer to the schema above.
"""

        self.model = genai.GenerativeModel(
            model_name=self.model_name,
            system_instruction=self.system_prompt,
            tools=self.tools
        )


        self.chat = self.model.start_chat(enable_automatic_function_calling=False)


    def _parse_response(self, response_text: str):
        thought_match = re.search(r"THOUGHT:(.*?)(?=ACTION:|FINAL ANSWER:|$)", response_text, re.DOTALL)
        action_match = re.search(r"ACTION:\s*(\w+)\s*(\{.*?\})", response_text, re.DOTALL)
        final_answer_match = re.search(r"FINAL ANSWER:(.*)", response_text, re.DOTALL)

        thought = thought_match.group(1).strip() if thought_match else None
        final_answer = final_answer_match.group(1).strip() if final_answer_match else None

        action_name, action_args = None, {}
        if action_match:
            action_name = action_match.group(1).strip()
            try:
                action_args = json.loads(action_match.group(2).strip())
            except json.JSONDecodeError:
                console.print("[red]Error: Failed to parse JSON args from ACTION block.[/red]")

        return thought, action_name, action_args, final_answer

    def _handle_function_call(self, response):
        try:
            part = response.candidates[0].content.parts[0]
            if hasattr(part, "function_call") and part.function_call:
                fn = part.function_call
                name = fn.name
                args = dict(fn.args) if fn.args else {}

                console.print(Panel(
                    f"Structured Function Call: {name}({args})",
                    title="Detected Function Call",
                    border_style="yellow"
                ))

                if name not in self.tool_registry:
                    return f"Error: Unknown tool '{name}'."

                func = self.tool_registry[name]
                obs = func(cursor=self.cursor, **args)
                return obs
            return None
        except Exception as e:
            return f"Error handling structured call: {e}"

    def _pretty_print_result(self, result):
        if isinstance(result, dict) and "columns" in result and "rows" in result:
            table = Table(show_header=True, header_style="bold cyan")
            for col in result["columns"]:
                table.add_column(str(col))
            for row in result["rows"]:
                table.add_row(*[str(x) for x in row])
            console.print(table)
        elif isinstance(result, list):
            table = Table(show_header=True, header_style="bold cyan")
            table.add_column("Items")
            for item in result:
                table.add_row(str(item))
            console.print(table)
        else:
            console.print(str(result))


    def run(self, user_query: str):
        console.print(Panel(f"[bold cyan]{user_query}[/bold cyan]", title="User", border_style="cyan"))
        current_step = 0
        message_history = [user_query]

        while current_step < self.max_steps:
            current_step += 1
            prompt = "\n".join(message_history)

            try:
                response = self.chat.send_message(prompt)
            except Exception as e:
                console.print(f"[red]LLM API Error: {e}[/red]")
                break


            if hasattr(response.candidates[0].content.parts[0], "function_call"):
                obs = self._handle_function_call(response)
                if obs is not None:
                    console.print(Panel("Tool Output:", border_style="blue"))
                    self._pretty_print_result(obs)
                    console.print(Panel("[green]Final Answer:[/green] Successfully executed tool call.",
                                        border_style="green"))
                    break
                continue


            response_text = getattr(response, "text", "")
            thought, action_name, action_args, final_answer = self._parse_response(response_text)

            if thought:
                console.print(Panel(thought, title=f"Step {current_step}: Thought", border_style="dim white"))

            if final_answer:
                console.print(Panel(f"[bold green]{final_answer}[/bold green]", title="Final Answer", border_style="green"))
                break

            if action_name:
                console.print(Panel(f"{action_name}({action_args})", title=f"Step {current_step}: Action", border_style="yellow"))
                func = self.tool_registry.get(action_name)
                if not func:
                    obs = f"Error: Tool '{action_name}' not found."
                else:
                    try:
                        obs = func(cursor=self.cursor, **action_args)
                        console.print(Panel("Tool Output:", border_style="blue"))
                        self._pretty_print_result(obs)
                    except Exception as e:
                        obs = f"Tool Error: {e}"
                console.print(Panel("[green]Final Answer:[/green] Successfully executed tool call.",
                                    border_style="green"))
                break

            current_step += 1

    def __del__(self):
        self.connection.close()
