#pragma once

#include <cstdint>
#include <iosfwd>
#include <utility>
#include <vector>

namespace mmbench {

struct Sample {
    std::uint64_t frames;
    double seconds;
    double fps;
};

struct Distribution {
    double median;
    double min;
    double max;
};

struct Comparison {
    std::uint64_t frames;
    Distribution a;
    Distribution b;
    double delta_pct;
};

// A single invocation must report exactly one summary. Errors throw std::runtime_error.
Sample parse(std::istream& input);

// Every sample is assumed to use the same input stream and timing scope.
Comparison compare(const std::vector<std::pair<Sample, Sample>>& pairs);

} // namespace mmbench
