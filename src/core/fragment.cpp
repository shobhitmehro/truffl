#include "fragment.hpp"

namespace truffl {

std::optional<std::string> extract_string_field(std::string_view text, std::string_view key) {
    // Build the needle `"key":` and allow optional whitespace after the colon,
    // matching how JSON.stringify / serde output it (no space) as well as
    // pretty-printed variants (space after colon) just in case.
    std::string needle;
    needle.reserve(key.size() + 3);
    needle.push_back('"');
    needle.append(key);
    needle.append("\":");

    size_t pos = text.find(needle);
    if (pos == std::string_view::npos) return std::nullopt;
    size_t i = pos + needle.size();
    while (i < text.size() && (text[i] == ' ' || text[i] == '\t')) ++i;
    if (i >= text.size() || text[i] != '"') return std::nullopt;  // not a string value
    ++i;

    std::string value;
    bool escaped = false;
    for (; i < text.size(); ++i) {
        char c = text[i];
        if (escaped) {
            // Keep escape sequences as-is (raw); callers only need the text,
            // not a fully unescaped JSON string, for identifier-style fields.
            value.push_back(c);
            escaped = false;
            continue;
        }
        if (c == '\\') {
            value.push_back(c);
            escaped = true;
            continue;
        }
        if (c == '"') return value;  // closing quote found
        value.push_back(c);
    }
    return std::nullopt;  // ran off the end without a closing quote -> truncated value
}

bool braces_are_balanced(std::string_view text) {
    int depth = 0;
    bool in_string = false;
    bool escaped = false;
    bool saw_brace = false;

    for (char c : text) {
        if (in_string) {
            if (escaped) {
                escaped = false;
            } else if (c == '\\') {
                escaped = true;
            } else if (c == '"') {
                in_string = false;
            }
            continue;
        }
        if (c == '"') {
            in_string = true;
        } else if (c == '{') {
            ++depth;
            saw_brace = true;
        } else if (c == '}') {
            --depth;
            if (depth < 0) return false;  // unmatched close
        }
    }
    return saw_brace && depth == 0 && !in_string;
}

}  // namespace truffl
