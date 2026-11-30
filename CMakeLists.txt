cmake_minimum_required(VERSION 3.15)
project(truffl_core LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if(NOT CMAKE_BUILD_TYPE)
  set(CMAKE_BUILD_TYPE RelWithDebInfo)
endif()

option(TRUFFL_BUILD_TESTS "Build C++ unit tests (requires network for FetchContent)" OFF)

find_package(Python 3.11 REQUIRED COMPONENTS Interpreter Development.Module)
find_package(pybind11 CONFIG REQUIRED)

add_library(truffl_core_lib STATIC
  src/core/scanner.cpp
  src/core/fragment.cpp
)
target_include_directories(truffl_core_lib PUBLIC src/core)
target_compile_options(truffl_core_lib PRIVATE -Wall -Wextra -O3)

pybind11_add_module(_core src/bindings.cpp)
target_link_libraries(_core PRIVATE truffl_core_lib)

install(TARGETS _core LIBRARY DESTINATION truffl)

if(TRUFFL_BUILD_TESTS)
  enable_testing()
  add_subdirectory(tests/cpp)
endif()
