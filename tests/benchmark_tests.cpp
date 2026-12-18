#include "benchmark.h"

#include <cmath>
#include <iostream>
#include <sstream>
#include <stdexcept>
#include <string>

namespace {

void check(bool condition, const std::string& message)
{
    if (!condition) throw std::runtime_error(message);
}

template <class Function>
void rejects(Function operation, const std::string& message)
{
    try {
        operation();
    } catch (const std::runtime_error&) {
        return;
    }
    throw std::runtime_error("expected rejection: " + message);
}

mmbench::Sample read(const std::string& log)
{
    std::istringstream input(log);
    return mmbench::parse(input);
}

void test_log()
{
    const std::string log = "\xEF\xBB\xBF" "Total frames: 300\r\n"
        "Unrelated line: 4\r\n Decoding time: 5.236 s\r\n\tFPS: 57.295 ";
    auto sample = read(log);
    check(sample.frames == 300 && std::abs(sample.seconds - 5.236) < 1e-10 &&
          std::abs(sample.fps - 57.295) < 1e-10,
          "canonical summary, BOM, noise, CRLF and rounding");
    check(read("FPS: 20\nTotal frames: 10\nDecoding time: 0.50s\n").fps == 20,
          "field order and compact seconds unit");
    rejects([] { read(""); }, "empty");
    rejects([] { read("Total frames: 10\nFPS: 10"); }, "missing duration");
    for (auto field : {"Total frames: 300", "Decoding time: 5.236 s", "FPS: 57.295"}) {
        rejects([&] { read(log + "\n" + field); }, "duplicate summary field");
    }
    for (auto frames : {"", "0", "-1", "100.0", "100x", "18446744073709551616"}) {
        rejects([&] { read(std::string("Total frames: ") + frames +
                           "\nDecoding time: 1.00 s\nFPS: 100"); }, "invalid frame count");
    }
    for (auto duration : {"", "0 s", "1", "1 ms", "nan s", "Inf s", "1.0.0s", "-1s"}) {
        rejects([&] { read(std::string("Total frames: 100\nFPS: 100\nDecoding time: ") +
                           duration); }, "invalid time");
    }
    for (auto fps : {"", "0", "-100", "nan", "inf", "100 fps", "1.0.0", "99.900"}) {
        rejects([&] { read(std::string("Total frames: 100\nDecoding time: 1.000 s\nFPS: ") +
                           fps); }, "invalid or inconsistent FPS");
    }
}

void test_compare()
{
    using mmbench::Sample;
    const Sample slow{120, 4, 30}, normal{120, 2, 60}, fast{120, 1, 120};
    const auto odd = mmbench::compare({{normal, fast}, {slow, normal}, {fast, fast}});
    check(odd.frames == 120 && odd.a.median == 60 && odd.a.min == 30 && odd.a.max == 120 &&
          odd.b.median == 120 && odd.delta_pct == 100, "odd median and range");
    const auto even = mmbench::compare({{normal, slow}, {fast, normal}});
    check(even.a.median == 90 && even.b.median == 45 && even.delta_pct == -50,
          "even median and regression");
    rejects([] { mmbench::compare({}); }, "empty comparison");
    const Sample short_run{60, 1, 60};
    rejects([&] { mmbench::compare({{normal, short_run}}); }, "different frames within pair");
    rejects([&] { mmbench::compare({{normal, fast}, {short_run, short_run}}); },
            "different frames across pairs");
}

} // namespace

int main()
{
    try {
        test_log();
        test_compare();
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
