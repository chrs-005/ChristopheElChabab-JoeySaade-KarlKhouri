import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import time


def main():
    parser = argparse.ArgumentParser(description='Local threat-feed provider for Sprint II execution and failure demonstrations.')
    parser.add_argument('--port', type=int, default=8204)
    parser.add_argument('--mode', choices=('valid', 'invalid', 'timeout', 'unavailable'), default='valid')
    args = parser.parse_args()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if args.mode == 'timeout':
                time.sleep(5)
            body = {'source': 'Christophe ElChabab mock feed', 'indicators': [
                {'type': 'Domain', 'value': 'FEED.EXAMPLE.TEST.', 'description': 'Mock feed indicator', 'severity': 'High'},
                {'type': 'IP Address', 'value': '192.0.2.20', 'description': 'Mock feed address', 'severity': 'Medium'}]}
            if args.mode == 'invalid':
                body['indicators'][0]['value'] = 'invalid domain'
            self.send_response(503 if args.mode == 'unavailable' else 200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            try:
                self.wfile.write(json.dumps(body).encode())
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

    print(f'Local mock feed: http://127.0.0.1:{args.port}/ | mode={args.mode}', flush=True)
    ThreadingHTTPServer(('0.0.0.0', args.port), Handler).serve_forever()


if __name__ == '__main__':
    main()
