"""Serve a disposable campaign for browser integration tests on loopback."""
import json
import os
from pathlib import Path
import sys
from threading import Thread
from unittest.mock import patch
from wsgiref.simple_server import make_server, WSGIRequestHandler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from local_http import LocalServer
from test_shop_world_selection import ShopSelectionApiTests


class QuietHandler(WSGIRequestHandler):
    def log_message(self, *args):
        pass


if __name__ == "__main__":
    fixture = ShopSelectionApiTests()
    try:
        fixture.setUp()
        fixture.enterContext(patch.dict(os.environ, {"RIM_DISCORD_CLIENT_ID": ""}))
        with make_server("127.0.0.1", 0, server.application, server_class=LocalServer, handler_class=QuietHandler) as http:
            worker = Thread(target=http.serve_forever, daemon=True)
            worker.start()
            try:
                print(json.dumps({"port": http.server_port, "sessions": {
                    role: fixture.login(role)["token"] for role in fixture.identities
                }}), flush=True)
                sys.stdin.readline()
            finally:
                http.shutdown()
                worker.join()
    finally:
        fixture.doCleanups()
