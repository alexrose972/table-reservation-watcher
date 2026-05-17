import os, sys
from http.server import HTTPServer, SimpleHTTPRequestHandler

os.chdir(os.path.join(os.path.dirname(__file__), "static"))
HTTPServer(("", 4242), SimpleHTTPRequestHandler).serve_forever()
