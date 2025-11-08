import os
import sqlite3
import re, json
from typing import Union
from pathlib import Path, PosixPath
from dotenv import load_dotenv
import google.generativeai as genai
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from Tools import ALL_TOOLS, TOOL_REGISTRY, ROW_LIMIT

load_dotenv()

genai.configure(api_key=os.environ.get("GEMINI_API"))

console = Console()

SYSTEM_PROMPT = f"""
You are a helpful, read-only SQL-Database Agent. 
Your Task is to answer user questions by generating SQL queries and interacting with database.
You must always follow the ReAct (Reason-Act-Observe) loop.
You must strictly follow this format:
THOUGHT: <Your reasoning and plan>
ACTION: <tool_name>{{"<arg_name>": "<arg_value>"}}
OBSERVATION: <The result of the tool call>
... (repeat THOUGHT/ACTION/OBSERVATION)
THOUGHT: <Final reasoning before answering>
FINAL ANSWER: <Your final answer to the user>

You have {len(ALL_TOOLS)} tools available. You must not use any other tools.
Your SQL queries must be SELECT-only. A row limit of {ROW_LIMIT} is enforced.
A simple example:
User: How many tables are there?
THOUGHT: I need to list the tables in the database to count them.
ACTION: list_tables{{}}
OBSERVATION: ['employees', 'departments']
THOUGHT: There are 2 tables. I can now answer the user's question.
FINAL ANSWER: There are 2 tables in the database: 'employees' and 'departments'.
"""


class Agent:
    def __init__(self, file_name: Union[str, PosixPath], model_name: str, max_steps: int = 10):
        self.db_path = file_name
        self.model_name = model_name
        self.connection = sqlite3.connect(file_name)
        self.cursor = self.connection.cursor()
        self.tools = ALL_TOOLS
        self.tool_registry = TOOL_REGISTRY
        self.system_prompt = SYSTEM_PROMPT
        self.max_steps = max_steps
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

        action_name = None
        action_args = {}
        if action_match:
            action_name = action_match.group(1).strip()
            try:
                action_args = json.loads(action_match.group(2).strip())
            except json.JSONDecodeError:
                console.print(f"[red]Error: Could not parse JSON arguments from action.[/red]")

        return thought, action_name, action_args, final_answer

    def run(self, user_query: str):
        console.print(Panel(f"[bold cyan]Query:[/bold cyan] {user_query}", title="User", border_style="cyan"))
        current_step = 0
        message_history = [user_query]

        while current_step < self.max_steps:
            current_step += 1
            prompt = "\n".join(message_history)

            try:
                response = self.chat.send_message(prompt)
                response_text = response.text
            except Exception as e:
                console.print(f"[red]LLM API Error: {e}[/red]")
                break

            thought, action_name, action_args, final_answer = self._parse_response(response_text)

            if thought:
                console.print(Panel(thought, title=f"Step {current_step}: Thought", border_style="dim white"))

            if final_answer:
                console.print(Panel(f"[bold green]Success:[/bold green] {final_answer}", title="Final Answer",
                                    border_style="green"))
                break

            if action_name:
                console.print(Panel(f"[bold yellow]{action_name}[/bold yellow]({action_args})",
                                    title=f"Step {current_step}: Action", border_style="yellow"))

                if action_name not in self.tool_registry:
                    observation = f"Error: Tool '{action_name}' not found."
                else:
                    try:
                        function_to_call = self.tool_registry[action_name]
                        observation = function_to_call(cursor=self.cursor, **action_args)

                        if isinstance(observation, dict):
                            observation = json.dumps(observation, indent=2)

                    except Exception as e:
                        observation = f"Tool Error: {e}"

                console.print(Panel(str(observation), title=f"Step {current_step}: Observation", border_style="blue"))
                message_history.append(f"OBSERVATION: {observation}")
            else:
                console.print("[red]Error: No valid ACTION or FINAL ANSWER found. Retrying...[/red]")
                message_history.append(
                    "OBSERVATION: Your last response was not formatted correctly. Please provide a THOUGHT and an ACTION, or a THOUGHT and a FINAL ANSWER.")

            if current_step >= self.max_steps:
                console.print(Panel("[bold red]Agent stopped: Maximum step limit reached.[/bold red]", title="Error",
                                    border_style="red"))
                break

    def __del__(self):
        self.connection.close()