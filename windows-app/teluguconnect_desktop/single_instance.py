"""One running copy per user: a second launch asks the first one to show itself."""

from __future__ import annotations

import getpass

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


def _server_name() -> str:
    return f"TeluguConnect-{getpass.getuser()}"


class SingleInstance(QObject):
    activated = Signal()  # another launch asked us to show the window

    def __init__(self, name: str | None = None):
        super().__init__()
        self.name = name or _server_name()
        self._server: QLocalServer | None = None

    def notify_running_instance(self) -> bool:
        """True if another instance is running (it has been told to show itself)."""
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(300):
            return False
        socket.write(b"show")
        socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
        return True

    def listen(self) -> None:
        QLocalServer.removeServer(self.name)  # clean up after a crash
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)  # this user only
        self._server.newConnection.connect(self._on_connection)
        self._server.listen(self.name)

    def _on_connection(self) -> None:
        assert self._server is not None
        while (socket := self._server.nextPendingConnection()) is not None:
            socket.readyRead.connect(lambda s=socket: self._on_ready(s))

    def _on_ready(self, socket: QLocalSocket) -> None:
        if bytes(socket.readAll().data()).strip() == b"show":
            self.activated.emit()
        socket.disconnectFromServer()
