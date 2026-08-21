"""Server AI local cho annong-docs.html
Chạy: python3 ai-server.py
Mở:  http://localhost:5199/annong-docs.html
"""
import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

PORT = 5199
ROOT = Path(__file__).parent


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Bỏ log thừa, chỉ in lỗi
        if args and str(args[1]) not in ('200', '304'):
            print(f"[{args[1]}] {args[0]}" if len(args) > 1 else fmt % args)

    def send_cors(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_cors()
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path
        if path == '/api/ping':
            self.send_response(200)
            self.send_cors()
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(b'{"ok":true}')
            return
        # Serve static files
        file_path = ROOT / path.lstrip('/')
        if file_path.is_dir():
            file_path = file_path / 'index.html'
        if not file_path.exists():
            self.send_response(404)
            self.end_headers()
            return
        ctype = {
            '.html': 'text/html; charset=utf-8',
            '.js': 'application/javascript',
            '.css': 'text/css',
            '.png': 'image/png',
            '.jpg': 'image/jpeg',
        }.get(file_path.suffix, 'application/octet-stream')
        data = file_path.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != '/api/research':
            self.send_response(404)
            self.end_headers()
            return

        length = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(length))
        prompt = body.get('prompt', '')

        self.send_response(200)
        self.send_cors()
        self.send_header('Content-Type', 'text/event-stream')
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('X-Accel-Buffering', 'no')
        self.end_headers()

        def write_sse(text):
            data = json.dumps({'text': text})
            self.wfile.write(f'data: {data}\n\n'.encode('utf-8'))
            self.wfile.flush()

        try:
            proc = subprocess.Popen(
                ['claude', '-p',
                 '--output-format', 'stream-json',
                 '--no-session-persistence',
                 '--strict-mcp-config',
                 '--tools', ''],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True, encoding='utf-8'
            )
            proc.stdin.write(prompt)
            proc.stdin.close()

            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    ev = json.loads(line)
                    # stream-json events
                    if ev.get('type') == 'content_block_delta':
                        text = ev.get('delta', {}).get('text', '')
                        if text:
                            write_sse(text)
                    elif ev.get('type') == 'result':
                        # fallback: kết quả cuối nếu stream-json không có delta
                        result = ev.get('result', '')
                        if result:
                            write_sse(result)
                except Exception:
                    pass
            proc.wait()
        except BrokenPipeError:
            pass
        except Exception as e:
            write_sse(f'\n\n[Lỗi server: {e}]')
        finally:
            try:
                self.wfile.write(b'data: [DONE]\n\n')
                self.wfile.flush()
            except Exception:
                pass


if __name__ == '__main__':
    server = HTTPServer(('localhost', PORT), Handler)
    print(f'✅ AI Server đang chạy tại http://localhost:{PORT}')
    print(f'   Mở app: http://localhost:{PORT}/annong-docs.html')
    print('   Ctrl+C để dừng\n')
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print('\nServer đã dừng.')
