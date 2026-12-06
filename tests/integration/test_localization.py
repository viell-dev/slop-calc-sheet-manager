"""Exercise the UNO interface-language read and look for the panel's fallback error."""

from pathlib import Path

from main_thread import close_document
from sheet_list_view import open_list

from sheet_manager.uno_panel import interface_language


def exercise(context, desktop, directory, output, *, headless):
    if not headless:
        return {"headless_check": False}

    locale = interface_language(context)
    document = desktop.loadComponentFromURL("private:factory/scalc", "_blank", 0, ())
    try:
        panel, tree = open_list(context, document)
        assert panel is not None and tree is not None
        logs = list(Path(output).glob("soffice-True-*.log"))
        assert logs
        assert all(
            "selecting the Sheet Manager interface language failed"
            not in log.read_text(encoding="utf-8", errors="replace")
            for log in logs
        ), logs
    finally:
        close_document(context, document)
    return {"interface_language": locale}
