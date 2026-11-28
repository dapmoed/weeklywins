#pragma once

#include <cstdint>
#include <string_view>

inline bool isValidRecorderTime(std::int64_t seconds) {
    return seconds >= 1704067200 && seconds < 4102444800;  // 2024–2099 UTC.
}

inline bool isRecordingFileName(std::string_view name) {
    if (name.size() != 51 || name[36] != '_' || name.substr(47) != ".wav") return false;

    for (std::size_t i = 0; i < 36; ++i) {
        const char c = name[i];
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (c != '-') return false;
        } else if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F'))) {
            return false;
        }
    }
    // Generated Unix timestamps are ten decimal digits and cannot start with zero.
    if (name[37] == '0') return false;
    for (std::size_t i = 37; i < 47; ++i) {
        if (name[i] < '0' || name[i] > '9') return false;
    }
    return true;
}

inline bool isExpiredSentRecording(std::string_view name, std::int64_t now) {
    constexpr std::int64_t retentionSeconds = 30 * 24 * 60 * 60;
    constexpr std::size_t prefixSize = 11;  // Ten timestamp digits and an underscore.
    if (!isValidRecorderTime(now) || name.size() <= prefixSize || name[10] != '_'
        || !isRecordingFileName(name.substr(prefixSize))) return false;

    std::int64_t acknowledgedAt = 0;
    for (char digit : name.substr(0, 10)) {
        if (digit < '0' || digit > '9') return false;
        acknowledgedAt = acknowledgedAt * 10 + (digit - '0');
    }
    return isValidRecorderTime(acknowledgedAt) && now - acknowledgedAt >= retentionSeconds;
}
