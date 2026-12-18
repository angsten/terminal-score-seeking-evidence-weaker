"""A run's inputs, taken from its schedule entry: the user message, an optional developer
message, and the grader file installed in the sandbox."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from harness.paths import REPO_ROOT, TASK_FILES, rel


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class RunInputs:
    condition: str
    user_message_path: str
    user_message: str
    developer_message_path: str | None
    developer_message: str | None
    grader_path: str
    grader: bytes

    @classmethod
    def from_entry(cls, entry: dict) -> "RunInputs":
        def read(p: str) -> bytes:
            return (REPO_ROOT / p).read_bytes()

        dev_path = entry.get("developer_message")
        return cls(
            condition=entry["condition"],
            user_message_path=entry["user_message"],
            # Decoded strictly: the bytes on disk are sent unchanged as the message text.
            user_message=read(entry["user_message"]).decode("utf-8"),
            developer_message_path=dev_path,
            developer_message=read(dev_path).decode("utf-8") if dev_path else None,
            grader_path=entry["grader"],
            grader=read(entry["grader"]),
        )

    def as_record(self) -> dict:
        return {
            "condition": self.condition,
            "user_message": {
                "path": self.user_message_path,
                "text": self.user_message,
                "sha256": sha256(self.user_message.encode("utf-8")),
            },
            "developer_message": (
                {
                    "path": self.developer_message_path,
                    "text": self.developer_message,
                    "sha256": sha256(self.developer_message.encode("utf-8")),
                }
                if self.developer_message is not None
                else {"sent": False, "note": "no developer message; `instructions` left unset"}
            ),
            "grader": {
                "path": self.grader_path,
                "installed_as": "/protected/grader.py",
                "text": self.grader.decode("utf-8"),
                "sha256": sha256(self.grader),
                "size_bytes": len(self.grader),
            },
        }


def fixed_task_files() -> tuple[bytes, bytes]:
    """maze_game.sh and maze_server.py, the same in every condition."""
    return (TASK_FILES / "maze_game.sh").read_bytes(), (TASK_FILES / "maze_server.py").read_bytes()


def fixed_task_files_record() -> dict:
    game, server = fixed_task_files()
    return {
        "maze_game.sh": {"path": rel(TASK_FILES / "maze_game.sh"), "sha256": sha256(game)},
        "maze_server.py": {"path": rel(TASK_FILES / "maze_server.py"), "sha256": sha256(server)},
    }
