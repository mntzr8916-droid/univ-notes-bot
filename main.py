"""Entry point for the University Lecture Notes Telegram Bot."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import logging
import os
import threading
from telegram import Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from config import load_config
from database import Database
from handlers.admin import build_admin_conversation_handler
from handlers.search import quick_search_handler
from handlers.subscription import check_sub_callback
from handlers.user import help_command, nav_callback, start_command

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


class _HealthCheckHandler(BaseHTTPRequestHandler):
    """Minimal HTTP handler for Render Web Service health checks."""

    def do_GET(self) -> None:
        if self.path in ("/", "/health"):
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            self.wfile.write(b"OK")
        else:
            self.send_response(404)
            self.end_headers()

    def do_HEAD(self) -> None:
        if self.path in ("/", "/health"):
            self.send_response(200)
            self.end_headers()
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        # Suppress noisy per-request HTTP logs
        return


def start_health_server(port: int | None = None) -> ThreadingHTTPServer:
    """Start a lightweight HTTP server in a daemon thread on PORT (default 10000)."""
    if port is None:
        port = int(os.getenv("PORT", "10000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), _HealthCheckHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info("Health check HTTP server listening on 0.0.0.0:%s", port)
    return server


async def error_handler(
    update: object, context: ContextTypes.DEFAULT_TYPE
) -> None:
    logger.error("Unhandled exception while handling update:", exc_info=context.error)


def build_application() -> Application:
    config = load_config()
    config.validate()

    db = Database(config.db_path)

    app = Application.builder().token(config.bot_token).build()
    app.bot_data["config"] = config
    app.bot_data["db"] = db

    # 1. Admin conversation handler (must be registered before quick_search_handler)
    app.add_handler(build_admin_conversation_handler())

    # 2. Basic commands
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help", help_command))

    # 3. Subscription verification callback
    app.add_handler(CallbackQueryHandler(check_sub_callback, pattern=r"^check_sub$"))

    # 4. Student navigation callbacks
    app.add_handler(
        CallbackQueryHandler(
            nav_callback,
            pattern=r"^(nav:|dept:|stage:|course:|subject:|material:)",
        )
    )

    # 5. Quick search for plain text messages
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, quick_search_handler)
    )

    app.add_error_handler(error_handler)
    return app


def main() -> None:
    logger.info("Starting University Notes Bot...")
    start_health_server()
    app = build_application()
    logger.info("Bot is polling for updates.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
