"""WSGI server used by local CLI entry points and browser fixtures."""
from socket import SOMAXCONN
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer


class LocalServer(ThreadingMixIn, WSGIServer):
    # A browser may reserve a connection before it has a request to send.
    daemon_threads = True
    request_queue_size = SOMAXCONN
