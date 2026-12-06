#pragma once
#include <cstdint>
#include <vector>

#include "fragment.hpp"

namespace truffl {

// Scans a contiguous byte buffer for candidate Claude Code JSONL records.
//
// Strategy: every record type observed on disk carries a `"sessionId"` key
// (confirmed empirically across all 10 record `type` values seen in a real
// transcript -- see docs/formats/claude-code.md), so that string is used as
// the anchor. From each anchor occurrence we expand outward to the nearest
// newline (or buffer edge) on each side, then validate brace balance.
//
// `data`/`len` is treated as one contiguous extent -- the caller is
// responsible for splitting a disk image into contiguous unallocated runs
// before calling this (a record split across two non-contiguous runs is not
// reassembled at this layer; that's the job of the Python-side reassembler
// once fragments from multiple runs are available).
//
// `head_is_boundary`/`tail_is_boundary` tell the scanner whether offset 0 /
// offset len are *known* boundaries (e.g. true start/end of a live file) as
// opposed to an arbitrary cut point in a scanned chunk of unallocated space.
// A record touching a known boundary without a newline is NOT truncated
// there (it's simply the first/last record); a record touching an *unknown*
// boundary is flagged truncated on that side, because we genuinely don't
// know what preceded/followed it on disk. Pass false/false (the default)
// when scanning raw unallocated extents; scan_path on a whole file passes
// true/true.
std::vector<Fragment> scan_buffer(const uint8_t* data, size_t len,
                                   bool head_is_boundary = false,
                                   bool tail_is_boundary = false);

}  // namespace truffl
