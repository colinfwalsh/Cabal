"""Runs a program with a text as its input."""
import subprocess
import tempfile


def run_with_input(command, given: bytes | str, **more):
    """`subprocess.run(command, input=given, capture_output=True, …)`, with the input in a file.

    With `input` Python writes to a pipe while the program writes to another. When macOS is short of memory for pipes,
    Python can get stuck in a write that should not have had to wait. Then nobody reads the answers, the program waits
    too, and `timeout` never fires. Nobody waits for a file.
    """
    with tempfile.TemporaryFile() as file:
        file.write(given.encode() if isinstance(given, str) else given)
        file.seek(0)
        return subprocess.run(command, stdin=file, capture_output=True, **more)
