import typer
import sys
import platform
import os
import msvcrt
from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from pathlib import Path
from math import ceil

from core_manager import ToolManager

CONFIG_PATH = Path(__file__).parent.parent / "tools.json"
APP_NAME = "ToolHub" 
CONSOLE = Console()
APP = typer.Typer(help=APP_NAME)
MAX_TOOLS_PER_PAGE = 10 
VIEW_ALL_MODE = False 
manager: ToolManager = None 

def getch_or_input(prompt: str) -> str:
    """Captures input using standard input (requires ENTER)."""

    if os.name == 'nt' and msvcrt.kbhit():
        try:
            char = msvcrt.getch().decode().lower()
            return char
        except UnicodeDecodeError:
            return ""

    try:
        selection = typer.prompt(prompt, default="", show_default=False).strip().lower()
        return selection
    except typer.Abort:
        return "q"

def get_tool_list(tool_manager: ToolManager) -> list:
    """Retrieves the list of tools."""
    return tool_manager.tools

def show_header(tool_manager: ToolManager, current_page: int, total_pages: int):
    """Displays the stylized main application header."""
    global VIEW_ALL_MODE
    CONSOLE.clear()

    total_tools = len(get_tool_list(tool_manager)) 

    if VIEW_ALL_MODE:
        status_title = f"[cyan]Viewing ALL Tools[/cyan] | [yellow]Total Tools: {total_tools}[/yellow]"
    else:
        status_title = f"[cyan]Paginated View[/cyan] | [yellow]Page {current_page}/{total_pages}[/yellow]"

    CONSOLE.print(
        Panel(
            "[dim]ToolHub made by hheury[/dim]",
            title=status_title,
            border_style="cyan",
            expand=False,
        )
    )
    CONSOLE.print(f"[bold white]System Architecture: [yellow]{platform.machine()}[/yellow][/bold white]\n")

def show_tool_menu(tool_manager: ToolManager, page: int):
    """Generates and displays the interactive tool selection menu with pagination/full view."""
    global MAX_TOOLS_PER_PAGE, VIEW_ALL_MODE

    all_tools = get_tool_list(tool_manager)
    total_tools = len(all_tools)

    tools_per_page = total_tools if VIEW_ALL_MODE else MAX_TOOLS_PER_PAGE
    total_pages = 1 if VIEW_ALL_MODE else ceil(total_tools / tools_per_page)
    current_page = 1 if VIEW_ALL_MODE else max(1, min(page, total_pages))

    start_index = (current_page - 1) * tools_per_page
    end_index = start_index + tools_per_page
    tools_on_page = all_tools[start_index:end_index]

    show_header(tool_manager, current_page, total_pages) 

    tool_table = Table(title="Available Tools", show_header=True, header_style="bold green")
    tool_table.add_column("ID", style="dim", width=4)
    tool_table.add_column("Tool Name", style="white")
    tool_table.add_column("Type", style="yellow")

    for tool in tools_on_page:
        tool_table.add_row(
            str(tool["id"]),
            tool["name"],
            tool["type"].upper(),
        )
    CONSOLE.print(tool_table)
    CONSOLE.print("")

    CONSOLE.print("[bold blue]OPTIONS:[/bold blue]")
    CONSOLE.print(" [ID] [yellow]Run Tool[/yellow]") 
    CONSOLE.print(" [C] [red]Cleanup Temp Files[/red]") 

    if VIEW_ALL_MODE:
         CONSOLE.print(" [L] [magenta]Limit View[/magenta]") 
    else:
         CONSOLE.print(" [A] [magenta]View All[/magenta]") 

    if not VIEW_ALL_MODE and total_pages > 1:
        if current_page > 1:
            CONSOLE.print(" [P] [magenta]Previous Page[/magenta]") 
        if current_page < total_pages:
            CONSOLE.print(" [N] [magenta]Next Page[/magenta]") 

    CONSOLE.print(" [Q] [gray]Quit[/gray]") 
    CONSOLE.print("")

    return current_page, total_pages 

@APP.callback(invoke_without_command=True)
def main(ctx: typer.Context):
    """Main entry point for the ToolHub application."""
    global VIEW_ALL_MODE, manager

    try:
        manager = ToolManager(config_path=CONFIG_PATH)
        current_page = 1

        while True:
            current_page, total_pages = show_tool_menu(manager, current_page)

            selection = getch_or_input("Select an option or Tool ID: ") 

            if selection in ('q', 'n', 'p', 'c', 'a', 'l'):

                if selection == 'q':
                    CONSOLE.print("\n[bold green]Exiting ToolHub. Goodbye![/bold green]")
                    break

                elif selection == 'c':
                    CONSOLE.print("\n" + "="*50, style="red")
                    manager.clean_all_temp_files()
                    CONSOLE.print("="*50, style="red")
                    typer.prompt("Press ENTER to return to the main menu...", default="", show_default=False)
                    current_page = 1 
                    continue

                elif selection == 'a' and not VIEW_ALL_MODE:
                    VIEW_ALL_MODE = True
                    current_page = 1 
                    continue

                elif selection == 'l' and VIEW_ALL_MODE:
                    VIEW_ALL_MODE = False
                    current_page = 1 
                    continue

                elif selection == 'n' and not VIEW_ALL_MODE and current_page < total_pages:
                    current_page += 1
                    continue

                elif selection == 'p' and not VIEW_ALL_MODE and current_page > 1:
                    current_page -= 1
                    continue

                elif selection in ('n', 'p'):
                    continue 

            if not selection:
                continue

            try:
                tool_id = int(selection)

                if 1 <= tool_id <= len(manager.tools):

                    tool_config = next(t for t in manager.tools if t['id'] == tool_id)
                    tool_index = manager.tools.index(tool_config)

                    CONSOLE.print(f"\n[bold cyan]-- RUNNING SELECTED TOOL: {tool_config['name']} --[/bold cyan]")

                    manager.run_tool(tool_index)

                    CONSOLE.print("\n[bold yellow]Execution Started![/bold yellow] The tool is running in a separate window.")
                    CONSOLE.print("[dim]You may now select another tool or choose 'C' to perform cleanup later.[/dim]")
                else:
                    CONSOLE.print("[bold red]Error:[/bold red] Invalid Tool ID selected or tool index out of range.", style="red")

            except ValueError:
                CONSOLE.print(f"[bold red]Invalid selection:[/bold red] '{selection}'. Please enter a valid Tool ID, 'C', 'A/L', 'N', 'P', or 'Q'.", style="red")
            except Exception as e:
                CONSOLE.print(f"[bold red]An unexpected error occurred:[/bold red] {e}", style="red")

            typer.prompt("Press ENTER to return to the main menu...", default="", show_default=False)

    except Exception as e:
        CONSOLE.print(f"[bold red]A critical error occurred at startup:[/bold red] {e}", style="red")
        sys.exit(1)

if __name__ == "__main__":
    APP()