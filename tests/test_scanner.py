"""Unit tests for the truffl._core scanning layer.

These test the carver against synthetic buffers designed to exercise the
properties that matter for forensic carving: mid-buffer records surrounded
by noise, records cut at a buffer edge, escaped quotes inside string
values, and the boundary-awareness semantics (known file edges vs. an
arbitrary unallocated-space cut point).
"""

from __future__ import annotations

import json

import pytest

import truffl


def make_record(**fields: str) -> bytes:
    return json.dumps(fields, separators=(",", ":")).encode() + b"\n"


class TestKnownFields:
    def test_extracts_all_core_fields(self) -> None:
        rec = make_record(
            type="user",
            sessionId="sess-1",
            uuid="u1",
            parentUuid="u0",
            timestamp="2026-01-01T00:00:00Z",
        )
        (frag,) = truffl.scan_bytes(rec, head_is_boundary=True, tail_is_boundary=True)
        assert frag.session_id == "sess-1"
        assert frag.uuid == "u1"
        assert frag.parent_uuid == "u0"
        assert frag.timestamp == "2026-01-01T00:00:00Z"
        assert frag.record_type == "user"
        assert frag.braces_balanced is True

    def test_missing_optional_fields_are_none(self) -> None:
        rec = make_record(type="mode", sessionId="sess-1")
        (frag,) = truffl.scan_bytes(rec, head_is_boundary=True, tail_is_boundary=True)
        assert frag.uuid is None
        assert frag.parent_uuid is None
        assert frag.timestamp is None


class TestMidBufferCarving:
    """The core forensic case: a real record surrounded by unrelated noise,
    simulating a record sitting in a chunk of unallocated space."""

    def test_record_surrounded_by_noise(self) -> None:
        noise_before = b"random leftover bytes from a previous file\x00\x00\x00"
        noise_after = b"\xff\xfe more leftover bytes not json"
        rec_line = json.dumps({"type": "assistant", "sessionId": "sess-2", "uuid": "u5"}).encode()
        buf = noise_before + b"\n" + rec_line + b"\n" + noise_after

        frags = truffl.scan_bytes(buf)
        assert len(frags) == 1
        frag = frags[0]
        assert frag.session_id == "sess-2"
        assert frag.truncated_head is False  # preceded by a real newline
        assert frag.truncated_tail is False  # followed by a real newline too

    def test_record_with_no_trailing_newline_before_noise_is_tail_truncated(self) -> None:
        # No newline between the record and the following noise -> we
        # genuinely can't tell where the record ends, so it must be flagged.
        noise_before = b"leftover bytes\x00\x00\x00\n"
        rec_line = json.dumps({"type": "assistant", "sessionId": "sess-2", "uuid": "u5"}).encode()
        noise_after = b"more_trailing_garbage_no_separator"
        buf = noise_before + rec_line + noise_after

        (frag,) = truffl.scan_bytes(buf)
        assert frag.truncated_head is False
        assert frag.truncated_tail is True

    def test_multiple_records_in_one_buffer(self) -> None:
        rec1 = make_record(type="user", sessionId="s1", uuid="a")
        rec2 = make_record(type="assistant", sessionId="s1", uuid="b", parentUuid="a")
        buf = b"junk\n" + rec1 + rec2 + b"more junk"

        frags = truffl.scan_bytes(buf)
        assert len(frags) == 2
        assert frags[0].uuid == "a"
        assert frags[1].uuid == "b"
        assert frags[1].parent_uuid == "a"

    def test_no_anchor_yields_nothing(self) -> None:
        buf = b"no json here at all, just plain text\n" * 5
        assert truffl.scan_bytes(buf) == []

    def test_sessionid_substring_without_object_is_ignored(self) -> None:
        # "sessionId" appearing inside a string value, with no '{' on the
        # line, should not be mistaken for a record start.
        buf = b'some text mentions "sessionId" in prose but is not json\n'
        assert truffl.scan_bytes(buf) == []


class TestTruncation:
    def test_truncated_at_buffer_start_when_unknown_boundary(self) -> None:
        rec = make_record(type="user", sessionId="s1", uuid="a")
        # Record sits right at the start of an arbitrary scanned chunk with
        # no information about what preceded it.
        frags = truffl.scan_bytes(rec)  # defaults: no known boundaries
        (frag,) = frags
        assert frag.truncated_head is True
        assert frag.truncated_tail is False  # trailing \n is a real delimiter

    def test_not_truncated_at_known_file_start(self) -> None:
        rec = make_record(type="user", sessionId="s1", uuid="a")
        (frag,) = truffl.scan_bytes(rec, head_is_boundary=True, tail_is_boundary=True)
        assert frag.truncated_head is False

    def test_truncated_tail_with_no_trailing_newline(self) -> None:
        # Last record in a live file with no trailing newline is NOT
        # truncated at a known tail boundary (it's simply the last line).
        rec = json.dumps({"type": "user", "sessionId": "s1"}).encode()
        (frag,) = truffl.scan_bytes(rec, head_is_boundary=True, tail_is_boundary=True)
        assert frag.truncated_tail is False

        # The same bytes, scanned as an unallocated-space chunk with unknown
        # tail, must be flagged truncated: we don't actually know if more
        # of the record followed on disk.
        (frag2,) = truffl.scan_bytes(rec)
        assert frag2.truncated_tail is True

    def test_value_split_mid_record_is_unbalanced(self) -> None:
        # Simulates a record cut off partway through a value -- e.g. the
        # trailing half of the line was overwritten. Braces won't balance.
        full = json.dumps({"type": "user", "sessionId": "s1", "content": "hello world"})
        cut = full[: len(full) - 8].encode()  # chop off the closing braces/quotes
        (frag,) = truffl.scan_bytes(cut)
        assert frag.braces_balanced is False


class TestEscaping:
    def test_escaped_quote_inside_string_value(self) -> None:
        rec = make_record(type="user", sessionId="s1", uuid='has"quote')
        (frag,) = truffl.scan_bytes(rec, head_is_boundary=True, tail_is_boundary=True)
        assert frag.braces_balanced is True
        # raw (still-escaped) form is preserved
        assert frag.uuid == 'has\\"quote'

    def test_brace_characters_inside_string_values_dont_confuse_balance(self) -> None:
        rec = make_record(type="user", sessionId="s1", content="{not real braces}}}")
        (frag,) = truffl.scan_bytes(rec, head_is_boundary=True, tail_is_boundary=True)
        assert frag.braces_balanced is True


class TestScanPath:
    def test_scan_path_reads_whole_file_with_known_boundaries(self, tmp_path) -> None:
        rec1 = make_record(type="user", sessionId="s1", uuid="a")
        rec2 = make_record(type="assistant", sessionId="s1", uuid="b", parentUuid="a")
        f = tmp_path / "transcript.jsonl"
        f.write_bytes(rec1 + rec2)

        frags = truffl.scan_path(str(f))
        assert len(frags) == 2
        assert all(not frag.truncated_head and not frag.truncated_tail for frag in frags)

    def test_scan_path_missing_file_raises(self, tmp_path) -> None:
        with pytest.raises(RuntimeError):
            truffl.scan_path(str(tmp_path / "does_not_exist.jsonl"))


class TestRealWorldShape:
    """Regression guard against the actual Claude Code 2.1.332 record shapes
    observed on a real install (see docs/formats/claude-code.md). Every
    sampled record `type` carried a `sessionId` key -- this is the anchor
    the whole carver depends on, so pin it with a fixture."""

    @pytest.mark.parametrize(
        "line",
        [
            '{"mode":"default","sessionId":"65a6c972-3298","type":"mode"}',
            '{"permissionMode":"ask","sessionId":"65a6c972-3298","type":"permission-mode"}',
            (
                '{"content":"hi","cwd":"/x","entrypoint":"cli","gitBranch":"main",'
                '"isMeta":false,"isSidechain":false,"level":"info","parentUuid":null,'
                '"sessionId":"65a6c972-3298","subtype":"text","timestamp":'
                '"2026-01-01T00:00:00Z","type":"user","userType":"external",'
                '"uuid":"u1","version":"2.1.332"}'
            ),
        ],
    )
    def test_minimal_and_full_record_shapes_both_carve(self, line: str) -> None:
        buf = (line + "\n").encode()
        (frag,) = truffl.scan_bytes(buf, head_is_boundary=True, tail_is_boundary=True)
        assert frag.session_id == "65a6c972-3298"
        assert frag.braces_balanced is True
