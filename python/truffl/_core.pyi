"""Type stubs for the compiled truffl._core extension module."""

class Fragment:
    offset: int
    length: int
    raw: str
    truncated_head: bool
    truncated_tail: bool
    braces_balanced: bool
    session_id: str | None
    uuid: str | None
    parent_uuid: str | None
    timestamp: str | None
    record_type: str | None

def scan_bytes(
    data: bytes, head_is_boundary: bool = False, tail_is_boundary: bool = False
) -> list[Fragment]: ...
def scan_path(path: str) -> list[Fragment]: ...
