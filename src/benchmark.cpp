#include "benchmark.h"

#include <algorithm>
#include <charconv>
#include <cmath>
#include <limits>
#include <locale>
#include <optional>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>

namespace mmbench {
namespace {

std::string_view trim(std::string_view text)
{
    constexpr auto spaces = " \t\r\n";
    auto first = text.find_first_not_of(spaces);
    if (first == text.npos) return {};
    return text.substr(first, text.find_last_not_of(spaces) - first + 1);
}

std::uint64_t frame_count(std::string_view text)
{
    if (text.empty()) throw std::runtime_error("missing frame count");
    std::uint64_t frames = 0;
    auto end = text.data() + text.size();
    auto result = std::from_chars(text.data(), end, frames);
    if (result.ec != std::errc{} || result.ptr != end || frames == 0)
        throw std::runtime_error("expected a positive integer frame count");
    return frames;
}

struct Measurement {
    double value;
    double error;
};

// Each field has been printed with its own precision. For example, the original
// duration behind "5.236 s" may have been anywhere from 5.2355 to 5.2365 s.
Measurement decimal(std::string_view text)
{
    const auto point = text.find('.');
    if (text.empty() || text.find_first_not_of("0123456789.") != text.npos ||
        text.back() == '.' || (point != text.npos && text.find('.', point + 1) != text.npos))
        throw std::runtime_error("expected a decimal number");

    std::istringstream stream{std::string(text)};
    stream.imbue(std::locale::classic());
    double value = 0;
    if (!(stream >> value) || !std::isfinite(value) || value <= 0)
        throw std::runtime_error("expected a positive, finite value");

    auto places = point == text.npos ? 0 : text.size() - point - 1;
    return {value, 0.5 * std::pow(0.1, static_cast<double>(places))};
}

Distribution summarize(std::vector<double>& rates)
{
    std::sort(rates.begin(), rates.end());
    const auto lower = rates[(rates.size() - 1) / 2];
    const auto upper = rates[rates.size() / 2];
    return {lower + (upper - lower) / 2, rates.front(), rates.back()};
}

} // namespace

Sample parse(std::istream& input)
{
    std::optional<std::uint64_t> frames;
    std::optional<Measurement> seconds, fps;
    std::string line;
    std::size_t number = 0;
    while (std::getline(input, line)) {
        ++number;
        std::string_view row = line;
        if (number == 1 && row.substr(0, 3) == "\xEF\xBB\xBF") row.remove_prefix(3);
        const auto split = row.find(':');
        if (split == row.npos) continue;
        const auto key = trim(row.substr(0, split));
        const auto value = trim(row.substr(split + 1));
        try {
            if (key == "Total frames") {
                if (frames) throw std::runtime_error("duplicate field");
                frames = frame_count(value);
            } else if (key == "Decoding time") {
                if (seconds) throw std::runtime_error("duplicate field");
                if (value.empty() || value.back() != 's')
                    throw std::runtime_error("expected seconds with unit 's'");
                seconds = decimal(trim(value.substr(0, value.size() - 1)));
            } else if (key == "FPS") {
                if (fps) throw std::runtime_error("duplicate field");
                fps = decimal(value);
            }
        } catch (const std::runtime_error& error) {
            throw std::runtime_error("line " + std::to_string(number) + " (" +
                                     std::string(key) + "): " + error.what());
        }
    }
    if (input.bad() || !input.eof()) throw std::runtime_error("error reading log");
    if (!frames) throw std::runtime_error("missing Total frames");
    if (!seconds) throw std::runtime_error("missing Decoding time");
    if (!fps) throw std::runtime_error("missing FPS");

    // The frame count is exact. Test whether it lies in the interval spanned
    // by the product of the two rounded measurements.
    const double n = static_cast<double>(*frames);
    const double tolerance = 8 * std::numeric_limits<double>::epsilon() * n;
    const double low = (seconds->value - seconds->error) * (fps->value - fps->error);
    const double high = (seconds->value + seconds->error) * (fps->value + fps->error);
    if (n < low - tolerance || n > high + tolerance)
        throw std::runtime_error("inconsistent Total frames, Decoding time and FPS");
    return {*frames, seconds->value, fps->value};
}

Comparison compare(const std::vector<std::pair<Sample, Sample>>& pairs)
{
    if (pairs.empty()) throw std::runtime_error("at least one A/B pair is required");
    const auto frames = pairs.front().first.frames;
    std::vector<double> a, b;
    for (const auto& pair : pairs) {
        if (pair.first.frames != frames || pair.second.frames != frames)
            throw std::runtime_error("frame count mismatch in pair " + std::to_string(a.size() + 1));
        a.push_back(pair.first.fps);
        b.push_back(pair.second.fps);
    }
    const auto baseline = summarize(a);
    const auto candidate = summarize(b);
    const double delta = (candidate.median - baseline.median) / baseline.median * 100;
    if (!std::isfinite(delta)) throw std::runtime_error("FPS change is outside the numeric range");
    return {frames, baseline, candidate, delta};
}

} // namespace mmbench
