import sys
from Agent import Agent
from rich.console import Console
from rich.panel import Panel
from rich.text import Text

# --- CONFIGURATION ---
DATABASE_FILE = "chinook.db"
MODEL_NAME = "gemini-2.5-flash"
MAX_STEPS = 10


# ---------------------

def main():
    console = Console()

    console.print(Panel(
        Text(
            "ReAct SQL Agent\nType 'exit' or 'quit' to end session.",
            justify="center",
            style="bold magenta"
        ),
        title="Welcome",
        border_style="magenta"
    ))

    try:
        agent = Agent(
            file_name=DATABASE_FILE,
            model_name=MODEL_NAME,
            max_steps=MAX_STEPS
        )

        while True:
            query = console.input(
                Text("\n[Query] ", style="bold cyan"),
            )

            if query.lower().strip() in ["exit", "quit"]:
                console.print(Panel(
                    "[bold green]Session ended. Goodbye![/bold green]",
                    title="Exit",
                    border_style="green"
                ))
                break

            if not query:
                continue

            agent.run(query)

    except FileNotFoundError:
        console.print(Panel(
            f"[bold red]Error: Database file '{DATABASE_FILE}' not found.\nPlease run 'python setup_db.py' to create it.[/bold red]",
            title="Database Error",
            border_style="red"
        ))
    except KeyboardInterrupt:
        console.print(Panel(
            "\n[bold yellow]Session interrupted by user. Goodbye![/bold yellow]",
            title="Exit",
            border_style="yellow"
        ))
    except Exception as e:
        console.print(Panel(
            f"[bold red]An unexpected error occurred: {e}[/bold red]",
            title="Critical Error",
            border_style="red"
        ))
    finally:
        sys.exit(0)


if __name__ == "__main__":
    main()