#include "../WeeklyWinsRecorder/RecordingFileName.h"
#include <cassert>

int main() {
    assert(isRecordingFileName("9fa9e63a-75bc-4074-913a-c821b291970b_1795622000.wav"));
    assert(isRecordingFileName("9FA9E63A-75BC-4074-913A-C821B291970B_1795622000.wav"));
    assert(!isRecordingFileName("capture.part"));
    assert(!isRecordingFileName("9fa9e63a-75bc-4074-913a-c821b291970b_179562200x.wav"));
    assert(!isRecordingFileName("9fa9e63a-75bc-4074-913a-c821b291970b_1795622000.txt"));
    assert(!isRecordingFileName(R"(9fa9e63a-75bc-4074-913a-c821b291970"_1795622000.wav)"));
    assert(!isRecordingFileName("/weeklywins/9fa9e63a-75bc-4074-913a-c821b291970b_1795622000.wav"));

    const std::string_view archived = "1795622100_9fa9e63a-75bc-4074-913a-c821b291970b_1795622000.wav";
    assert(!isRecordingFileName(archived));
    assert(!isExpiredSentRecording(archived, 1798214099));
    assert(isExpiredSentRecording(archived, 1798214100));
    assert(!isExpiredSentRecording(archived, 0));
    assert(!isExpiredSentRecording(archived, 1795622099));
    assert(!isExpiredSentRecording("9fa9e63a-75bc-4074-913a-c821b291970b_1795622000.wav", 1798214100));
    assert(!isExpiredSentRecording("1795622100_other.wav", 1798214100));
    assert(!isExpiredSentRecording("9999999999_9fa9e63a-75bc-4074-913a-c821b291970b_1795622000.wav", 1798214100));
}
