#include "scanner.hpp"

#include <string_view>

namespace truffl {

namespace {

constexpr std::string_view kAnchor = "\"sessionId\"";

// Finds the start of the "line" containing `anchor_pos`: the byte right
// after the nearest preceding '\n', or 0 if none exists in [0, anchor_pos).
// Sets `truncated_head` if we hit buffer start without finding a '\n'
// (meaning we can't be sure the record actually starts here).
size_t find_line_start(const uint8_t* data, size_t anchor_pos, bool head_is_boundary,
                        bool& truncated_head) {
    size_t i = anchor_pos;
    while (i > 0) {
        if (data[i - 1] == '\n') {
            truncated_head = false;
            return i;
        }
        --i;
    }
    // Reached offset 0 without finding a newline: not truncated iff offset 0
    // is a known boundary (e.g. true start of a live file).
    truncated_head = !head_is_boundary;
    return 0;
}

// Finds the end of the line containing `anchor_pos`: the position of the
// next '\n' at or after anchor_pos, or `len` if none exists.
size_t find_line_end(const uint8_t* data, size_t len, size_t anchor_pos, bool tail_is_boundary,
                      bool& truncated_tail) {
    size_t i = anchor_pos;
    while (i < len) {
        if (data[i] == '\n') {
            truncated_tail = false;
            return i;
        }
        ++i;
    }
    // Reached end of buffer without finding a newline: not truncated iff
    // `len` is a known boundary (e.g. true end of a live file).
    truncated_tail = !tail_is_boundary;
    return len;
}

}  // namespace

std::vector<Fragment> scan_buffer(const uint8_t* data, size_t len, bool head_is_boundary,
                                   bool tail_is_boundary) {
    std::vector<Fragment> out;
    if (data == nullptr || len == 0) return out;

    std::string_view hay(reinterpret_cast<const char*>(data), len);

    size_t search_from = 0;
    size_t last_line_end = 0;  // end offset (exclusive) of the last fragment we emitted

    while (true) {
        size_t anchor_pos = hay.find(kAnchor, search_from);
        if (anchor_pos == std::string_view::npos) break;

        // If this anchor falls inside the fragment we just emitted, it's the
        // same record (a line can only contain one top-level sessionId key in
        // practice, but defend against re-scanning the same line twice).
        if (anchor_pos < last_line_end) {
            search_from = anchor_pos + kAnchor.size();
            continue;
        }

        bool truncated_head = false;
        bool truncated_tail = false;
        size_t line_start = find_line_start(data, anchor_pos, head_is_boundary, truncated_head);
        size_t line_end = find_line_end(data, len, anchor_pos, tail_is_boundary, truncated_tail);

        std::string_view line(hay.data() + line_start, line_end - line_start);

        // Require at least a `{` somewhere before the anchor on this line;
        // otherwise this is a stray match (e.g. the key name appearing
        // inside a string value elsewhere) rather than a record start.
        if (line.find('{') == std::string_view::npos) {
            search_from = anchor_pos + kAnchor.size();
            last_line_end = line_end;
            continue;
        }

        Fragment frag;
        frag.offset = line_start;
        frag.length = line_end - line_start;
        frag.raw.assign(line.data(), line.size());
        frag.truncated_head = truncated_head;
        frag.truncated_tail = truncated_tail;
        frag.braces_balanced = braces_are_balanced(line);

        frag.session_id = extract_string_field(line, "sessionId");
        frag.uuid = extract_string_field(line, "uuid");
        frag.parent_uuid = extract_string_field(line, "parentUuid");
        frag.timestamp = extract_string_field(line, "timestamp");
        frag.record_type = extract_string_field(line, "type");

        out.push_back(std::move(frag));

        last_line_end = line_end;
        search_from = anchor_pos + kAnchor.size();
    }

    return out;
}

}  // namespace truffl
