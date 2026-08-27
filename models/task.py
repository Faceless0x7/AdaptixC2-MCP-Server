from __future__ import annotations
from pydantic import BaseModel, ConfigDict, Field

# Message type constants — mirror the teamserver's CONSOLE_OUT_* values
# (AdaptixServer/core/server/utils.go). Values 1-4 are server-side LOCAL
# messages; 5-10 come from agent task output.
MSG_TYPE_LOCAL          = 1   # CONSOLE_OUT_LOCAL
MSG_TYPE_LOCAL_INFO     = 2   # CONSOLE_OUT_LOCAL_INFO
MSG_TYPE_LOCAL_ERROR    = 3   # CONSOLE_OUT_LOCAL_ERROR
MSG_TYPE_LOCAL_SUCCESS  = 4   # CONSOLE_OUT_LOCAL_SUCCESS
MSG_TYPE_INFO           = 5   # CONSOLE_OUT_INFO
MSG_TYPE_ERROR          = 6   # CONSOLE_OUT_ERROR
MSG_TYPE_SUCCESS        = 7   # CONSOLE_OUT_SUCCESS
MSG_TYPE_CONSOLE        = 10  # CONSOLE_OUT

# Backwards-compatible aliases
MSG_TYPE_GOOD = MSG_TYPE_SUCCESS
MSG_TYPE_WARNING = MSG_TYPE_ERROR  # the teamserver has no separate WARNING type


class Task(BaseModel):
    """Represents a completed task in the AdaptixC2 task history.

    Field aliases match the actual API response JSON (a_* prefix) of the
    TaskListItem struct returned by GET /agent/task/list.
    """

    model_config = ConfigDict(populate_by_name=True)

    task_id: str      = Field(default="", alias="a_task_id")
    agent_id: str     = Field(default="", alias="a_id")
    client: str       = Field(default="", alias="a_client")
    user: str         = Field(default="", alias="a_user")
    computer: str     = Field(default="", alias="a_computer")
    command_line: str = Field(default="", alias="a_cmdline")
    message_type: int = Field(default=0,  alias="a_msg_type")
    message: str      = Field(default="", alias="a_message")
    clear_text: str   = Field(default="", alias="a_text")
    completed: bool   = Field(default=False, alias="a_completed")
    start_time: int   = Field(default=0, alias="a_start_time")
    finish_time: int  = Field(default=0, alias="a_finish_time")

    @property
    def is_error(self) -> bool:
        """True when the task completed with an error."""
        return self.message_type == MSG_TYPE_ERROR

    @property
    def output(self) -> str:
        """
        Return the plaintext output for the LLM.
        Prefer clear_text when available (formatted output),
        fall back to message.
        """
        return self.clear_text if self.clear_text else self.message
