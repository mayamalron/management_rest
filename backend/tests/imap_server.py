"""A tiny IMAP server for tests: enough for reading a mailbox, over a real connection."""

import re
import socketserver
import threading
from email.utils import format_datetime

from app.core.timeutil import utcnow


class FakeMailbox:
    def __init__(self, password: str = "abcdabcdabcdabcd") -> None:
        self.password = password
        self.messages: dict[int, bytes] = {}
        self.validity = 1
        self.commands: list[str] = []
        self.break_on_uid: int | None = None  # drops the connection at this message
        mailbox = self

        class Handler(socketserver.StreamRequestHandler):
            def handle(self) -> None:
                self.wfile.write(b"* OK ready\r\n")
                while line := self.rfile.readline():
                    tag, command = line.decode().strip().split(" ", 1)
                    mailbox.commands.append(re.sub(r"^LOGIN .*", "LOGIN", command))
                    reply = mailbox.answer(command)
                    if reply is None:
                        return
                    self.wfile.write(reply[0] + f"{tag} {reply[1]}\r\n".encode())

        self.server = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def add(self, message) -> int:
        if "Date" not in message:
            message["Date"] = format_datetime(utcnow())
        uid = max(self.messages, default=0) + 1
        self.messages[uid] = message.as_bytes()
        return uid

    def answer(self, command: str) -> tuple[bytes, str] | None:
        if command.startswith("CAPABILITY"):
            return b"* CAPABILITY IMAP4rev1\r\n", "OK done"
        if command.startswith("LOGIN"):
            return b"", "OK in" if f'"{self.password}"' in command else "NO wrong"
        if command.startswith("EXAMINE"):
            head = f"* {len(self.messages)} EXISTS\r\n* OK [UIDVALIDITY {self.validity}] ok\r\n"
            return head.encode(), "OK [READ-ONLY] done"
        if command.startswith("UID SEARCH"):
            uids = sorted(self.messages)
            if first := re.search(r"UID (\d+):\*", command[10:]):  # always gives the last one too
                uids = [u for u in uids if u >= int(first[1])] or uids[-1:]
            return f"* SEARCH {' '.join(map(str, uids))}\r\n".encode(), "OK done"
        if fetch := re.match(r"UID FETCH (\d+) \((.+)\)", command):
            uid = int(fetch[1])
            if uid == self.break_on_uid:
                return None
            raw = self.messages[uid]
            if fetch[2] == "RFC822.SIZE":
                return f"* 1 FETCH (UID {uid} RFC822.SIZE {len(raw)})\r\n".encode(), "OK done"
            if "HEADER" in fetch[2]:
                raw = raw.split(b"\n\n", 1)[0] + b"\n\n"
            head = f"* 1 FETCH (UID {uid} BODY[] {{{len(raw)}}}\r\n".encode()
            return head + raw + b")\r\n", "OK done"
        if command.startswith("LOGOUT"):
            return b"* BYE\r\n", "OK bye"
        return b"", "BAD unknown"
