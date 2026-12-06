#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <fstream>
#include <vector>

#include "core/scanner.hpp"

namespace py = pybind11;
using truffl::Fragment;

namespace {

std::vector<Fragment> scan_bytes(py::bytes data, bool head_is_boundary, bool tail_is_boundary) {
    py::buffer_info info(py::buffer(data).request());
    const uint8_t* ptr = reinterpret_cast<const uint8_t*>(info.ptr);
    return truffl::scan_buffer(ptr, static_cast<size_t>(info.size), head_is_boundary,
                                tail_is_boundary);
}

std::vector<Fragment> scan_path(const std::string& path) {
    std::ifstream f(path, std::ios::binary | std::ios::ate);
    if (!f) throw std::runtime_error("truffl: cannot open file: " + path);
    std::streamsize size = f.tellg();
    if (size < 0) throw std::runtime_error("truffl: cannot determine size of: " + path);
    f.seekg(0, std::ios::beg);
    std::vector<uint8_t> buf(static_cast<size_t>(size));
    if (size > 0 && !f.read(reinterpret_cast<char*>(buf.data()), size)) {
        throw std::runtime_error("truffl: read failed: " + path);
    }
    // A whole live file has known boundaries at both ends: offset 0 is truly
    // the first byte of the file and offset `size` is truly EOF.
    return truffl::scan_buffer(buf.data(), buf.size(), /*head_is_boundary=*/true,
                                /*tail_is_boundary=*/true);
}

}  // namespace

PYBIND11_MODULE(_core, m) {
    m.doc() = "truffl native scanning core";

    py::class_<Fragment>(m, "Fragment")
        .def_readonly("offset", &Fragment::offset)
        .def_readonly("length", &Fragment::length)
        .def_readonly("raw", &Fragment::raw)
        .def_readonly("truncated_head", &Fragment::truncated_head)
        .def_readonly("truncated_tail", &Fragment::truncated_tail)
        .def_readonly("braces_balanced", &Fragment::braces_balanced)
        .def_readonly("session_id", &Fragment::session_id)
        .def_readonly("uuid", &Fragment::uuid)
        .def_readonly("parent_uuid", &Fragment::parent_uuid)
        .def_readonly("timestamp", &Fragment::timestamp)
        .def_readonly("record_type", &Fragment::record_type)
        .def("__repr__", [](const Fragment& f) {
            return "<Fragment offset=" + std::to_string(f.offset) +
                   " length=" + std::to_string(f.length) +
                   " type=" + (f.record_type ? *f.record_type : "?") +
                   " balanced=" + (f.braces_balanced ? "1" : "0") +
                   " head_cut=" + (f.truncated_head ? "1" : "0") +
                   " tail_cut=" + (f.truncated_tail ? "1" : "0") + ">";
        });

    m.def("scan_bytes", &scan_bytes, py::arg("data"), py::arg("head_is_boundary") = false,
          py::arg("tail_is_boundary") = false,
          "Scan an in-memory byte buffer for candidate Claude Code JSONL records.\n\n"
          "head_is_boundary/tail_is_boundary: set True if offset 0 / the end of "
          "`data` is a *known* record boundary (e.g. true file start/end) rather "
          "than an arbitrary cut point in a scanned chunk of unallocated space. "
          "Defaults assume neither edge is known, which is the conservative, "
          "correct choice when scanning raw disk/unallocated bytes.");
    m.def("scan_path", &scan_path, py::arg("path"),
          "Scan a file on disk for candidate Claude Code JSONL records.");
}
