#pragma once
#include <cstdint>
#include <optional>
#include <string>
#include <string_view>

namespace truffl {

// A candidate JSONL record recovered from a byte buffer (a live file or a
// chunk of unallocated space). Field extraction is done with lightweight
// scanning rather than a strict JSON parser so that truncated/partial
// fragments still yield whatever keys survived.
struct Fragment {
    uint64_t offset = 0;   // byte offset of the fragment within the scanned buffer
    uint64_t length = 0;   // length in bytes of the candidate record (incl. delimiters trimmed)
    std::string raw;       // raw bytes of the candidate record

    // Boundary classification. A fragment is "truncated" on a side when that
    // side is cut off by the edge of the scanned buffer rather than by a
    // newline / balanced brace -- i.e. we actually don't know what, if
    // anything, preceded/followed it on disk.
    bool truncated_head = false;
    bool truncated_tail = false;
    bool braces_balanced = false;

    // Extracted fields, present only if found in the raw text.
    std::optional<std::string> session_id;
    std::optional<std::string> uuid;
    std::optional<std::string> parent_uuid;
    std::optional<std::string> timestamp;
    std::optional<std::string> record_type;
};

// Extracts the string value of a `"key":"value"` pair from `text`, honoring
// JSON string escaping. Returns std::nullopt if the key is absent or its
// value is not a JSON string (e.g. it's an object/array/number/bool/null).
std::optional<std::string> extract_string_field(std::string_view text, std::string_view key);

// Scans `text` left-to-right tracking brace depth and string state. Returns
// true iff every `{` has a matching `}` by the end of `text` (depth reaches
// exactly 0) and the text does not end mid-string.
bool braces_are_balanced(std::string_view text);

}  // namespace truffl
