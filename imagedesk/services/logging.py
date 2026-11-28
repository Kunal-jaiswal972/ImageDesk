from __future__ import annotations

import logging as std_logging
import logging.handlers
import sys
import threading
import tempfile
from pathlib import Path

from PySide6.QtCore import QtMsgType, qInstallMessageHandler

from imagedesk.core.models.conversion import ConversionResult

APPLICATION_LOG_NAME = "imagedesk.log"
_QT_MESSAGE_HANDLER_INSTALLED = False
_PREVIOUS_QT_MESSAGE_HANDLER = None
_PREVIOUS_SYS_HOOK = None
_PREVIOUS_THREAD_HOOK = None
_PREVIOUS_UNRAISABLE_HOOK = None


def configure_application_logging(log_directory: Path) -> Path:
    """Configure a bounded file-only application logger and return its file."""
    logger = std_logging.getLogger("imagedesk")
    logger.setLevel(std_logging.INFO)
    logger.propagate = False
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    try:
        log_directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        log_directory = Path(tempfile.gettempdir()) / "ImageDesk" / "logs"
        log_directory.mkdir(parents=True, exist_ok=True)
    path = log_directory / APPLICATION_LOG_NAME
    handler = std_logging.handlers.RotatingFileHandler(
        path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(std_logging.Formatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    logger.addHandler(handler)
    return path


def close_application_logging() -> None:
    """Flush and close application log files when the event loop exits."""
    global _QT_MESSAGE_HANDLER_INSTALLED
    global _PREVIOUS_QT_MESSAGE_HANDLER, _PREVIOUS_SYS_HOOK
    global _PREVIOUS_THREAD_HOOK, _PREVIOUS_UNRAISABLE_HOOK
    if _QT_MESSAGE_HANDLER_INSTALLED:
        qInstallMessageHandler(_PREVIOUS_QT_MESSAGE_HANDLER)
        _QT_MESSAGE_HANDLER_INSTALLED = False
    if _PREVIOUS_SYS_HOOK is not None:
        sys.excepthook = _PREVIOUS_SYS_HOOK
        _PREVIOUS_SYS_HOOK = None
    if _PREVIOUS_THREAD_HOOK is not None:
        threading.excepthook = _PREVIOUS_THREAD_HOOK
        _PREVIOUS_THREAD_HOOK = None
    if _PREVIOUS_UNRAISABLE_HOOK is not None:
        sys.unraisablehook = _PREVIOUS_UNRAISABLE_HOOK
        _PREVIOUS_UNRAISABLE_HOOK = None
    logger = std_logging.getLogger("imagedesk")
    for handler in tuple(logger.handlers):
        logger.removeHandler(handler)
        handler.flush()
        handler.close()


def log_exception(context: str, error: BaseException) -> None:
    """Write a handled exception and traceback to ImageDesk's file log."""
    std_logging.getLogger("imagedesk").error(
        "%s: %s", context, error,
        exc_info=(type(error), error, error.__traceback__),
    )


def log_error(context: str, detail: str) -> None:
    """Write a handled operational failure that has no exception object."""
    std_logging.getLogger("imagedesk").error("%s: %s", context, detail)


def install_exception_hooks() -> None:
    """Route uncaught Python, thread, unraisable, and Qt messages to the file."""
    global _QT_MESSAGE_HANDLER_INSTALLED
    global _PREVIOUS_SYS_HOOK, _PREVIOUS_THREAD_HOOK, _PREVIOUS_UNRAISABLE_HOOK
    logger = std_logging.getLogger("imagedesk")
    _PREVIOUS_SYS_HOOK = sys.excepthook
    _PREVIOUS_THREAD_HOOK = threading.excepthook
    _PREVIOUS_UNRAISABLE_HOOK = sys.unraisablehook

    def sys_hook(exc_type, exc_value, traceback) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            _PREVIOUS_SYS_HOOK(exc_type, exc_value, traceback)
            return
        logger.critical(
            "Uncaught main-thread exception",
            exc_info=(exc_type, exc_value, traceback),
        )

    def thread_hook(args: threading.ExceptHookArgs) -> None:
        logger.critical(
            "Uncaught exception in thread %s", args.thread.name if args.thread else "unknown",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    def unraisable_hook(args) -> None:
        logger.error(
            "Unraisable exception in %s: %s", args.object, args.err_msg or "",
            exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
        )

    sys.excepthook = sys_hook
    threading.excepthook = thread_hook
    sys.unraisablehook = unraisable_hook

    if not _QT_MESSAGE_HANDLER_INSTALLED:
        def qt_message_handler(message_type, context, message) -> None:
            source = f"Qt {context.category}" if context and context.category else "Qt"
            if message_type == QtMsgType.QtDebugMsg:
                logger.debug("%s: %s", source, message)
            elif message_type == QtMsgType.QtInfoMsg:
                logger.info("%s: %s", source, message)
            elif message_type == QtMsgType.QtWarningMsg:
                logger.warning("%s: %s", source, message)
            elif message_type == QtMsgType.QtCriticalMsg:
                logger.error("%s: %s", source, message)
            else:
                logger.critical("%s: %s", source, message)

        global _PREVIOUS_QT_MESSAGE_HANDLER
        _PREVIOUS_QT_MESSAGE_HANDLER = qInstallMessageHandler(qt_message_handler)
        _QT_MESSAGE_HANDLER_INSTALLED = True


def write_conversion_failures(
    result: ConversionResult, config_directory: Path
) -> Path:
    path = config_directory / "conversion-errors.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        log.write(f"\n--- Conversion {result.output_dir} ---\n")
        for filename, error in result.failures:
            log.write(f"{filename}\n{error}\n\n")
            log_error(f"Image conversion failed for {filename} in {result.output_dir}", error)
        if result.error:
            log_error(f"Image conversion batch failed in {result.output_dir}", result.error)
    return path
