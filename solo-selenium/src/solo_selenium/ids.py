"""File and page ID helpers.

A file's ID is the EFTA number of its first page, read from the file name.
A page is identified by its file plus a 1-based page number; the EFTA number
expected on that page is the file ID plus the page number minus 1.
"""
import re

FILE_NAME_RE = re.compile(r"^EFTA(\d{8})\.pdf$", re.IGNORECASE)


def file_id_from_name(fileName):
    """Return the integer EFTA number in a file name such as EFTA00048963.pdf, or None."""
    match = FILE_NAME_RE.match(fileName)
    return int(match.group(1)) if match else None


def file_name_from_id(fileId):
    """Return the standard file name for a file ID."""
    return f"EFTA{int(fileId):08d}.pdf"


def efta_label(number):
    """Return an EFTA number in its printed form, for example EFTA00048963."""
    return f"EFTA{int(number):08d}"


def expected_efta_number(fileId, pageNo):
    """Return the EFTA number expected on page pageNo (1-based) of a file."""
    if pageNo < 1:
        raise ValueError("pageNo is 1-based")
    return int(fileId) + int(pageNo) - 1
