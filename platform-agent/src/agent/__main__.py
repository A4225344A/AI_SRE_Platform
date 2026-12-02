"""Start the HTTP server and its alert worker."""
import threading
from .app import app
from .queue import worker_loop

def main():
    threading.Thread(target=worker_loop, daemon=True).start()
    app.run(host="0.0.0.0", port=8080, threaded=True)

if __name__ == "__main__":
    main()
