import json
import os
import shutil
import requests
import platform
import subprocess
import time
from pathlib import Path
from rich.console import Console
from rich.panel import Panel

BASE_TEMP_DIR = Path.cwd() / "thub_temp"
CONSOLE = Console()
if not BASE_TEMP_DIR.exists():
    BASE_TEMP_DIR.mkdir()

EZ_TOOL_PREFIXES = ["EZ -", "EZ-"]

class ToolManager:
    def __init__(self, config_path: Path):
        self.config_path = config_path
        self.tools = self._load_tools()
        self.system_arch = platform.machine().lower()

    def _load_tools(self) -> list:
        """Loads tool configurations from the JSON file and adds a 1-based ID."""
        tools_list = []
        try:
            with open(self.config_path, 'r') as f:
                data = json.load(f)

                if isinstance(data, list):
                    tools_list = data
                elif isinstance(data, dict) and 'tools' in data:
                    tools_list = data['tools']
                else:
                    CONSOLE.print(f"[bold red]Error:[/bold red] Configuration file root is not a list or does not contain a 'tools' key.")
                    return []

        except FileNotFoundError:
            CONSOLE.print(f"[bold red]Error:[/bold red] Configuration file not found at {self.config_path}")
            return []
        except json.JSONDecodeError:
            CONSOLE.print(f"[bold red]Error:[/bold red] Invalid JSON format in {self.config_path}")
            return []

        for index, tool in enumerate(tools_list, 1):
            tool["id"] = index

        return tools_list

    def _get_download_url(self, tool_config: dict) -> str:
        """Determines the correct download URL based on system architecture."""
        if tool_config.get("arch_dependent", False):
            if "64" in self.system_arch:
                return tool_config.get("url_x64")
            elif "86" in self.system_arch:
                return tool_config.get("url_x86")

        return tool_config.get("url_x64") or tool_config.get("url_x86")

    def _find_executable_path(self, temp_dir: Path, executable_name: str) -> Path | None:
        """Recursively searches for the executable or JAR within the extracted directory."""
        if (temp_dir / executable_name).exists():
            return temp_dir / executable_name

        for path in temp_dir.rglob(executable_name):
            return path
        return None

    def _download_tool(self, tool_config: dict, temp_dir: Path) -> Path | None:
        """Handles downloading, saving, and extraction of the tool."""
        url = self._get_download_url(tool_config)
        if not url:
            CONSOLE.print(f"[bold red]Error:[/bold red] Download URL not found for {tool_config['name']}.")
            return None

        CONSOLE.print(f"[yellow]Downloading[/yellow] {tool_config['name']}...")

        try:

            response = requests.get(url, stream=True, verify=False, allow_redirects=True, timeout=10) 
            response.raise_for_status()
        except requests.exceptions.RequestException as e:
            CONSOLE.print(f"[bold red]Error:[/bold red] Failed to download {tool_config['name']}: {e}")
            return None

        file_extension = Path(url).suffix.lower()
        if file_extension == '.zip':
            if 'content-disposition' in response.headers:
                cd = response.headers['content-disposition']
                filename = cd.split('filename=')[-1].strip('";')
                download_path = temp_dir / filename
            else:
                download_path = temp_dir / "tool_download.zip"
        else:
            download_path = temp_dir / f"tool_download{file_extension}"

        try:
            with open(download_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)

            if download_path.suffix.lower() == '.zip':

                shutil.unpack_archive(download_path, temp_dir)
                download_path.unlink()

            else:
                final_path = temp_dir / tool_config['executable_name']
                if download_path != final_path:
                    download_path.rename(final_path)

            return temp_dir

        except Exception as e:
            CONSOLE.print(f"[bold red]Error:[/bold red] Processing downloaded file: {e}")
            return None

    def _create_and_run_ez_batch_file(self, executable_path: Path):
        """Creates a run.bat file in the tool's directory, which then starts a persistent CLI session."""

        exe_dir = executable_path.parent
        batch_file_path = exe_dir / "run.bat"
        executable_name = executable_path.name

        batch_content = (
            "@echo off\n"
            "setlocal\n" 
            f"cd /d \"%~dp0\"\n"
            f'cmd.exe /K "{executable_name}"'
        )

        try:
            with open(batch_file_path, 'w') as f:
                f.write(batch_content)

            subprocess.Popen(str(batch_file_path), creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED)

            return True

        except Exception as e:
            CONSOLE.print(f"[bold red]Launch Failed:[/bold red] Could not create or run batch file: {e}")
            return False

    def run_tool(self, tool_index: int):
        """Prepares, downloads, and executes the specified tool concurrently."""
        tool_config = self.tools[tool_index]
        tool_name = tool_config['name']

        unique_id = os.urandom(8).hex()
        tool_temp_dir = BASE_TEMP_DIR / f"thub_tool_{unique_id}"
        tool_temp_dir.mkdir(exist_ok=True) 

        CONSOLE.print(Panel(f"Temp Directory: [yellow]{tool_temp_dir}[/yellow]", title="Tool Launch Info", border_style="yellow", expand=False))

        base_path = self._download_tool(tool_config, tool_temp_dir)
        if not base_path:
            CONSOLE.print(f"[bold red]Execution Failed:[/bold red] Could not download or prepare {tool_name}.")
            return

        executable_name = tool_config['executable_name']

        executable_path = self._find_executable_path(base_path, executable_name)

        if not executable_path:
            CONSOLE.print(f"[bold red]Execution Failed:[/bold red] Could not find executable '{executable_name}' in the downloaded files.")
            return

        try:
            is_ez_tool = any(tool_name.startswith(prefix) for prefix in EZ_TOOL_PREFIXES)
            launch_successful = False

            if is_ez_tool:
                launch_successful = self._create_and_run_ez_batch_file(executable_path)

            elif tool_config.get('is_ps1'):
                command = [
                    "powershell.exe", 
                    "-NoProfile", 
                    "-ExecutionPolicy", "Bypass", 
                    "-File", str(executable_path)
                ]
                subprocess.Popen(command, creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED)
                launch_successful = True

            elif tool_config['type'] == 'jar':
                command = ["java", "-jar", str(executable_path)]
                subprocess.Popen(command, creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED)
                launch_successful = True

            else:
                command = [str(executable_path)]
                subprocess.Popen(command, creationflags=subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED)
                launch_successful = True

            if launch_successful:
                CONSOLE.print(f"[green]SUCCESS:[/green] Launched '{tool_name}' in a new window.")
            else:

                pass 

        except FileNotFoundError:
            if tool_config['type'] == 'jar':
                 CONSOLE.print(f"[bold red]Launch Failed:[/bold red] 'java' command not found. Ensure Java is installed and in your PATH.")
            elif tool_config.get('is_ps1'):
                 CONSOLE.print(f"[bold red]Launch Failed:[/bold red] 'powershell.exe' not found.")
            else:
                 CONSOLE.print(f"[bold red]Launch Failed:[/bold red] The executable or one of its dependencies could not be found.")
        except Exception as e:
            CONSOLE.print(f"[bold red]Launch Failed:[/bold red] An unexpected error occurred during execution: {e}")

    def clean_all_temp_files(self):
        """Removes all temporary tool directories with a retry mechanism."""
        CONSOLE.print("="*50)
        CONSOLE.print("INITIATING FULL TEMPORARY FILE CLEANUP")

        all_temp_dirs = [p for p in BASE_TEMP_DIR.iterdir() if p.is_dir() and p.name.startswith("thub_tool_")]

        cleaned_count = 0
        skipped_count = 0

        for temp_dir in all_temp_dirs:

            max_retries = 3
            wait_time = 0.5 
            deleted = False

            for attempt in range(max_retries):
                try:
                    shutil.rmtree(temp_dir)
                    deleted = True
                    break

                except OSError as e:
                    if attempt < max_retries - 1:
                        CONSOLE.print(f"[dim]  Attempt {attempt + 1}: Folder {temp_dir.name} is busy. Retrying in {wait_time}s...[/dim]")
                        time.sleep(wait_time)
                    else:
                        CONSOLE.print(f"[bold yellow]Skipped (In Use):[/bold yellow] {temp_dir.name}. A file inside may still be open.")
                        skipped_count += 1

            if deleted:
                cleaned_count += 1

        CONSOLE.print("\nCleanup Summary:")
        CONSOLE.print(f"  ✓ Successfully Cleaned: {cleaned_count} directories")
        CONSOLE.print(f"  ! Skipped/Failed: {skipped_count} directories (Might require manual delete or tool closure)")
        CONSOLE.print("="*50)