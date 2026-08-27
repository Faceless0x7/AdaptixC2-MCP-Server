"""
MCP Tools — Filesystem
Tools for file operations on agents.

Based on ax_config.axs (authoritative beacon command definitions):
  - cat  <path>              : Read first 2048 bytes of a file
  - cd   <path>              : Change working directory
  - cp   <src> <dst>         : Copy file
  - mv   <src> <dst>         : Move file
  - mkdir <path>             : Create directory
  - rm   <path>              : Remove file or folder
  - ls   [path]              : List directory (default ".")
  - pwd                      : Print working directory
  - download <file>          : Download file from agent to teamserver
  - disks                    : List mounted drives
"""

from __future__ import annotations
import base64
from pathlib import Path

from mcp.server.fastmcp import FastMCP

from tools._context  import ToolContext
from tools._helpers  import exec_cmd
from utils.validation import validate_nonempty, ValidationError
from utils.logging   import get_logger

log = get_logger("tools.filesystem")

# Never dump more than this into the LLM context via get_downloaded_file
MAX_INLINE_FILE_BYTES = 1024 * 1024  # 1 MiB


def register_filesystem_tools(mcp: FastMCP, ctx: ToolContext) -> None:
    """Register all filesystem MCP tools."""

    @mcp.tool(
        description=(
            "List contents of a directory or details of a file on the agent.\n"
            "Usage: ls [path]\n"
            "Arguments:\n"
            "  path : STRING (optional, default '.') — Directory or file path to list.\n"
            "Example: ls C:\\\\Users"
        )
    )
    async def list_directory(agent_id: str, path: str = ".") -> str:
        return await exec_cmd(ctx, agent_id, f"ls {path}", {
            "command": "ls",
            "path": path,
            "message": "Task: list files",
        }, log_name="ls")

    @mcp.tool(
        description=(
            "Print the current working directory of the agent process.\n"
            "Usage: pwd\n"
            "Returns the absolute path of the agent's current directory."
        )
    )
    async def get_working_directory(agent_id: str) -> str:
        return await exec_cmd(ctx, agent_id, "pwd",
                              {"command": "pwd", "message": "Task: print working directory"},
                              log_name="pwd")

    @mcp.tool(
        description=(
            "Read first 2048 bytes of a file on the agent.\n"
            "Usage: cat <path>\n"
            "Arguments:\n"
            "  path : STRING (required) — Absolute path to the file to read.\n"
            "Example: cat C:\\\\Windows\\\\System32\\\\drivers\\\\etc\\\\hosts"
        )
    )
    async def read_file(agent_id: str, path: str) -> str:
        path = validate_nonempty(path, "path")
        return await exec_cmd(ctx, agent_id, f"cat {path}", {
            "command": "cat",
            "path": path,
            "message": "Task: read file",
        }, log_name="cat")

    @mcp.tool(
        description=(
            "Change the current working directory of the agent process.\n"
            "Usage: cd <path>\n"
            "Arguments:\n"
            "  path : STRING (required) — Target directory path.\n"
            "Example: cd C:\\\\Windows\\\\System32"
        )
    )
    async def change_directory(agent_id: str, path: str) -> str:
        path = validate_nonempty(path, "path")
        return await exec_cmd(ctx, agent_id, f"cd {path}", {
            "command": "cd",
            "path": path,
            "message": "Task: change working directory",
        }, log_name="cd")

    @mcp.tool(
        description=(
            "Copy a file on the agent.\n"
            "Usage: cp <src> <dst>\n"
            "Arguments:\n"
            "  src : STRING (required) — Source file path.\n"
            "  dst : STRING (required) — Destination file path.\n"
            "Example: cp C:\\\\Temp\\\\file.txt C:\\\\Temp\\\\backup.txt"
        )
    )
    async def copy_file(agent_id: str, src: str, dst: str) -> str:
        src = validate_nonempty(src, "src")
        dst = validate_nonempty(dst, "dst")
        return await exec_cmd(ctx, agent_id, f"cp {src} {dst}", {
            "command": "cp",
            "src": src,
            "dst": dst,
            "message": "Task: copy file",
        }, log_name="cp")

    @mcp.tool(
        description=(
            "Move (rename) a file on the agent.\n"
            "Usage: mv <src> <dst>\n"
            "Arguments:\n"
            "  src : STRING (required) — Source file path.\n"
            "  dst : STRING (required) — Destination file path.\n"
            "Example: mv C:\\\\Temp\\\\old.txt C:\\\\Temp\\\\new.txt"
        )
    )
    async def move_file(agent_id: str, src: str, dst: str) -> str:
        src = validate_nonempty(src, "src")
        dst = validate_nonempty(dst, "dst")
        return await exec_cmd(ctx, agent_id, f"mv {src} {dst}", {
            "command": "mv",
            "src": src,
            "dst": dst,
            "message": "Task: move file",
        }, log_name="mv")

    @mcp.tool(
        description=(
            "Create a directory on the agent.\n"
            "Usage: mkdir <path>\n"
            "Arguments:\n"
            "  path : STRING (required) — Directory path to create.\n"
            "Example: mkdir C:\\\\Temp\\\\newdir"
        )
    )
    async def make_directory(agent_id: str, path: str) -> str:
        path = validate_nonempty(path, "path")
        return await exec_cmd(ctx, agent_id, f"mkdir {path}", {
            "command": "mkdir",
            "path": path,
            "message": "Task: make directory",
        }, log_name="mkdir")

    @mcp.tool(
        description=(
            "Remove a file or folder on the agent.\n"
            "Usage: rm <path>\n"
            "Arguments:\n"
            "  path : STRING (required) — Path to file or directory to remove.\n"
            "Example: rm C:\\\\Temp\\\\file.txt"
        )
    )
    async def remove_file(agent_id: str, path: str) -> str:
        path = validate_nonempty(path, "path")
        return await exec_cmd(ctx, agent_id, f"rm {path}", {
            "command": "rm",
            "path": path,
            "message": "Task: remove file or directory",
        }, log_name="rm")

    @mcp.tool(
        description=(
            "Task the agent to download a file to the teamserver.\n"
            "Usage: download <file>\n"
            "Arguments:\n"
            "  remote_path : STRING (required) — Full path to the file on the agent to download.\n"
            "Example: download C:\\\\Temp\\\\secrets.txt\n"
            "Use list_downloads to see completed downloads and get_downloaded_file to retrieve content."
        )
    )
    async def download_file(agent_id: str, remote_path: str) -> str:
        remote_path = validate_nonempty(remote_path, "remote_path")
        return await exec_cmd(ctx, agent_id, f"download {remote_path}", {
            "command": "download",
            "file": remote_path,
            "message": "Task: download file",
        }, log_name="download")

    @mcp.tool(
        description=(
            "Upload a file from the MCP host (operator machine) to the agent.\n"
            "Usage: upload <local_path> [remote_path]\n"
            "Arguments:\n"
            "  local_path  : STRING (required) — path to the file on the machine running this MCP server.\n"
            "  remote_path : STRING (optional) — destination path on the agent;\n"
            "                defaults to the file's name in the agent's current directory.\n"
            "Example: upload /opt/tools/Rubeus.exe C:\\Temp\\Rubeus.exe"
        )
    )
    async def upload_file(agent_id: str, local_path: str, remote_path: str = "") -> str:
        local_path = validate_nonempty(local_path, "local_path")
        src = Path(local_path).expanduser()
        if not src.is_file():
            raise ValidationError(
                f"local_path '{local_path}' does not exist on the MCP host"
            )
        if not remote_path:
            remote_path = src.name  # into the agent's current directory

        content = src.read_bytes()
        file_id = await ctx.client.upload_temp_file(src.name, content)
        log.info("tool.upload", agent_id=agent_id, src=str(src),
                 dst=remote_path, size=len(content))
        return await exec_cmd(ctx, agent_id, f"upload {src.name} {remote_path}", {
            "command": "upload",
            "local_file": {"__file_ref": file_id},
            "remote_path": remote_path,
            "message": "Task: upload file",
        }, log_name="upload")

    @mcp.tool(
        description=(
            "List mounted drives on the agent system.\n"
            "Usage: disks\n"
            "Returns: list of mounted drives (e.g. C:\\\\, D:\\\\)."
        )
    )
    async def list_disks(agent_id: str) -> str:
        return await exec_cmd(ctx, agent_id, "disks",
                              {"command": "disks", "message": "Task: show mounted disks"},
                              log_name="disks")

    @mcp.tool(
        description=(
            "List all files that have been downloaded from agents to the teamserver."
        )
    )
    async def list_downloads() -> str:
        # State values from adaptix.DownloadData (d_state): 1..4
        dl_states = {1: "RUNNING", 2: "STOPPED", 3: "FINISHED", 4: "CANCELED"}
        downloads = await ctx.client.list_downloads_raw()
        if not downloads:
            return "No downloads available."
        lines = [f"Found {len(downloads)} download(s):"]
        for d in downloads:
            # Field names match adaptix.DownloadData json tags (d_* prefix)
            fid   = d.get("d_file_id", "?")
            rpath = d.get("d_remote_path", "?")
            total = d.get("d_total_size", 0)
            recv  = d.get("d_recv_size", 0)
            state = dl_states.get(d.get("d_state", 0), "UNKNOWN")
            agent = d.get("d_agent_id", "?")
            comp  = d.get("d_computer", "?")
            lines.append(
                f"  [{fid}] {rpath} ({recv}/{total} bytes) [{state}] from agent {agent} @ {comp}"
            )
        return "\n".join(lines)

    @mcp.tool(
        description=(
            "Retrieve the content of a file previously downloaded from an agent.\n"
            "Returns the file content as base64-encoded text (truncated to "
            f"{MAX_INLINE_FILE_BYTES // 1024} KiB — larger files stay on the teamserver).\n"
            "Use list_downloads to get file IDs."
        )
    )
    async def get_downloaded_file(file_id: str) -> str:
        file_id = validate_nonempty(file_id, "file_id")
        log.info("tool.sync_download", file_id=file_id)
        filename, content = await ctx.client.sync_download(file_id)
        truncated = len(content) > MAX_INLINE_FILE_BYTES
        if truncated:
            content = content[:MAX_INLINE_FILE_BYTES]
        b64 = base64.b64encode(content).decode()
        note = (
            f"\n[TRUNCATED — file is larger than {MAX_INLINE_FILE_BYTES} bytes; "
            f"only the first {MAX_INLINE_FILE_BYTES} bytes are included]"
            if truncated else ""
        )
        return (
            f"File: {filename}\n"
            f"Size: {len(content)} bytes\n"
            f"Content (base64):\n{b64}{note}"
        )
