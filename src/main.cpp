#include "benchmark.h"

#include <filesystem>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <stdexcept>
#include <string>

namespace {

constexpr auto usage =
    "Usage: mmbench parse LOG\n"
    "       mmbench compare A1.log B1.log [A2.log B2.log ...]\n"
    "Use - to read a single log from stdin. Output is JSON.\n";

mmbench::Sample read_log(const std::filesystem::path& path)
{
    try {
        if (path == "-") return mmbench::parse(std::cin);
        std::ifstream file(path, std::ios::binary);
        if (!file) throw std::runtime_error("cannot open log");
        return mmbench::parse(file);
    } catch (const std::runtime_error& error) {
        throw std::runtime_error(path.u8string() + ": " + error.what());
    }
}

void print_distribution(const mmbench::Distribution& data)
{
    std::cout << "{\"median\":" << data.median << ",\"min\":" << data.min
              << ",\"max\":" << data.max << '}';
}

} // namespace

#ifdef _WIN32
int wmain(int argc, wchar_t** argv)
#else
int main(int argc, char** argv)
#endif
{
    try {
        const std::filesystem::path command = argc > 1 ? argv[1] : std::filesystem::path{};
        std::cout << std::setprecision(std::numeric_limits<double>::max_digits10);
        if (command == "--help" || command == "-h") {
            std::cout << usage;
        } else if (command == "parse" && argc == 3) {
            const auto sample = read_log(argv[2]);
            std::cout << "{\"frames\":" << sample.frames << ",\"seconds\":" << sample.seconds
                      << ",\"fps\":" << sample.fps << "}\n";
        } else if (command == "compare" && argc >= 4 && argc % 2 == 0) {
            std::vector<std::pair<mmbench::Sample, mmbench::Sample>> pairs;
            for (int i = 2; i < argc; i += 2) {
                auto a = read_log(argv[i]);
                auto b = read_log(argv[i + 1]);
                pairs.emplace_back(a, b);
            }
            const auto result = mmbench::compare(pairs);
            std::cout << "{\"frames\":" << result.frames << ",\"pairs\":" << pairs.size()
                      << ",\"a\":";
            print_distribution(result.a);
            std::cout << ",\"b\":";
            print_distribution(result.b);
            std::cout << ",\"delta_pct\":" << result.delta_pct << "}\n";
        } else {
            std::cerr << usage;
            return 2;
        }
    } catch (const std::exception& error) {
        std::cerr << "mmbench: " << error.what() << '\n';
        return 1;
    }
    return 0;
}
