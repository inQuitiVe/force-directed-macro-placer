CXX      ?= g++
CXXFLAGS ?= -std=c++11 -O2 -Wall

all: build/dmp build/dmp2pl

build/%: src/%.cpp
	@mkdir -p build
	$(CXX) $(CXXFLAGS) $< -o $@

test: all
	python3 tests/run_tests.py build/dmp build/dmp2pl

.PHONY: all test
