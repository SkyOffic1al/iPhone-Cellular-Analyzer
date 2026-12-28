"""Run the built program in a Unix pseudo-terminal using a synthetic archive."""

import errno
import fcntl
import io
import os
from pathlib import Path
import pty
import re
import select
import struct
import subprocess
import sys
import tarfile
import tempfile
import termios
import time


def read_until(fd, expected):
    deadline = time.monotonic() + 15
    # Ratatui may reposition the cursor between adjacent wide characters.
    escape = rb"(?:\x1b\[[0-?]*[ -/]*[@-~])*"
    pattern = re.compile(escape.join(re.escape(char.encode()) for char in expected))
    tail = b""
    while (remaining := deadline - time.monotonic()) > 0:
        if not select.select([fd], [], [], remaining)[0]:
            break
        try:
            data = os.read(fd, 65536)
        except OSError as error:
            if error.errno != errno.EIO:
                raise
            break  # Linux reports EIO when the process closes the terminal.
        if not data:
            break
        output = tail + data
        if pattern.search(output):
            return
        tail = output[-4096:]
    raise AssertionError(f"Terminal did not display {expected!r}: {tail!r}")


def main(executable):
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        archive = root / "合成 诊断.tar.gz"
        report = root / "合成 报告.html"
        data = b'''{"events":[{"eventTime":103,
            "connectedInterfaceType":"INTERFACE_TYPE_CELLULAR",
            "transportProtocol":"NW_TRANSPORT_PROTOCOL_TCP","currentRTT":19}]}'''
        with tarfile.open(archive, "w:gz") as tar:
            entry = tarfile.TarInfo("diagnostic/crashes_and_spins/SFA-networking.ips")
            entry.size = len(data)
            tar.addfile(entry, io.BytesIO(data))

        master, slave = pty.openpty()
        try:
            fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 30, 120, 0, 0))
            with subprocess.Popen(
                [executable], stdin=slave, stdout=slave, stderr=slave,
                env={**os.environ, "TERM": "xterm-256color"},
            ) as program:
                try:
                    read_until(master, "开始生成")
                    # Send the same bracketed-paste events as a terminal emulator.
                    os.write(master, f"\x1b[200~{archive}\x1b[201~\t".encode())
                    os.write(master, f"\x1b[200~{report}\x1b[201~\r".encode())
                    read_until(master, "报告已生成")
                    assert 'id="report"' in report.read_text(encoding="utf-8")
                    os.write(master, b"\x03")  # Ctrl+C exits the finished form in raw mode.
                    assert program.wait(timeout=5) == 0
                finally:
                    if program.poll() is None:
                        program.kill()
        finally:
            os.close(slave)
            os.close(master)


if __name__ == "__main__":
    main(sys.argv[1])
