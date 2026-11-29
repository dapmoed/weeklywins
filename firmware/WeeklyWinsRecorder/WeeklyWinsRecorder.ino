#include <Arduino.h>
#include <ESP_I2S.h>
#include <SD.h>
#include <SPI.h>
#include <esp_random.h>
#include <sys/time.h>
#include <time.h>

#include "RecorderBluetooth.h"
#include "RecorderButton.h"
#include "RecordingFileName.h"

namespace {
const int clockPin = 7;
const int wordSelectPin = 8;
const int dataPin = 9;
const int bootButtonPin = 0;
const int switchPin = 6;
const int ledPin = 48;
const int sdChipSelectPin = 10;
const int sdMosiPin = 11;
const int sdClockPin = 12;
const int sdMisoPin = 13;
const uint32_t sdFrequencyHz = 4000000;
const int sampleRate = 16000;
constexpr uint32_t maxRecordingSeconds = 3 * 60;
constexpr uint32_t maxRecordingMs = maxRecordingSeconds * 1000;
const size_t maxAudioBytes = maxRecordingSeconds * sampleRate * sizeof(int16_t);
const size_t fileSystemReserve = 64 * 1024;
const char *recordingDirectory = "/weeklywins";
const char *sentDirectory = "/weeklywins/sent";
const char *partialPath = "/weeklywins/capture.part";
constexpr uint32_t archiveScanIntervalMs = 60UL * 60 * 1000;

I2SClass microphone;
File capture;
File downloads;
File listing;
File sentListing;
String finalPath;
size_t audioBytes = 0;
size_t audioLimit = 0;
uint32_t captureStartedAtMs = 0;
bool initialized = false;
bool clockSynchronized = false;
bool archiveScanStarted = false;
uint32_t lastArchiveScanMs = 0;
RecorderButton recordButton;
bool pairingIndicatorOn = false;
uint32_t transferSession = UINT32_MAX;

struct WavHeader {
    char riff[4] = {'R', 'I', 'F', 'F'};
    uint32_t riffSize = 36;
    char format[8] = {'W', 'A', 'V', 'E', 'f', 'm', 't', ' '};
    uint32_t formatSize = 16;
    uint16_t encoding = 1;
    uint16_t channels = 1;
    uint32_t sampleRateHz = sampleRate;
    uint32_t byteRate = sampleRate * sizeof(int16_t);
    uint16_t alignment = sizeof(int16_t);
    uint16_t bits = 16;
    char data[4] = {'d', 'a', 't', 'a'};
    uint32_t dataSize = 0;
};
static_assert(sizeof(WavHeader) == 44, "WAV header layout");

void indicator(uint8_t red, uint8_t green, uint8_t blue) {
    rgbLedWrite(ledPin, red, green, blue);
}

void signalFailure(const char *message) {
    Serial.println(message);
    indicator(24, 10, 0);
}

String generateID() {
    uint8_t bytes[16];
    esp_fill_random(bytes, sizeof(bytes));
    bytes[6] = (bytes[6] & 0x0F) | 0x40;
    bytes[8] = (bytes[8] & 0x3F) | 0x80;
    char id[37];
    snprintf(id, sizeof(id), "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
             bytes[0], bytes[1], bytes[2], bytes[3], bytes[4], bytes[5], bytes[6], bytes[7],
             bytes[8], bytes[9], bytes[10], bytes[11], bytes[12], bytes[13], bytes[14], bytes[15]);
    return id;
}

void startCapture() {
    RecorderBluetooth::closePairingWindow();
    const time_t now = time(nullptr);
    if (!isValidRecorderTime(now)) {
        signalFailure("Set the clock from WeeklyWins before recording.");
        return;
    }
    const uint64_t totalBytes = SD.totalBytes();
    const uint64_t usedBytes = SD.usedBytes();
    const uint64_t freeBytes = totalBytes > usedBytes ? totalBytes - usedBytes : 0;
    if (freeBytes < fileSystemReserve + sampleRate * sizeof(int16_t)) {
        signalFailure("Storage full. Free space on the microSD card.");
        return;
    }

    capture = SD.open(partialPath, FILE_WRITE);
    const WavHeader header;
    if (!capture || capture.write(reinterpret_cast<const uint8_t *>(&header), sizeof(header)) != sizeof(header)) {
        capture.close();
        SD.remove(partialPath);
        signalFailure("Can't allocate a recording.");
        return;
    }
    if (!microphone.begin(I2S_MODE_STD, sampleRate, I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_STEREO)) {
        capture.close();
        SD.remove(partialPath);
        signalFailure("Can't start the microphone.");
        return;
    }
    finalPath = String(recordingDirectory) + "/" + generateID() + "_" + String(static_cast<unsigned long>(now)) + ".wav";
    audioBytes = 0;
    audioLimit = static_cast<size_t>(min<uint64_t>(maxAudioBytes, freeBytes - fileSystemReserve));
    captureStartedAtMs = millis();
    indicator(24, 0, 0);
}

void finishCapture() {
    microphone.end();
    WavHeader header;
    header.riffSize += audioBytes;
    header.dataSize = audioBytes;
    bool finalized = audioBytes > 0 && capture.seek(0)
        && capture.write(reinterpret_cast<const uint8_t *>(&header), sizeof(header)) == sizeof(header);
    capture.close();
    if (!finalized || !SD.rename(partialPath, finalPath)) {
        SD.remove(partialPath);
        signalFailure("Can't finalize the recording.");
        return;
    }
    indicator(0, 0, 0);
    RecorderBluetooth::recordingAvailable();
}

void captureSamples() {
    const uint32_t nowMs = millis();
    if (nowMs - captureStartedAtMs >= maxRecordingMs) {
        finishCapture();
        return;
    }
    int32_t stereo[256 * 2];
    int16_t mono[256];
    const size_t readBytes = microphone.readBytes(reinterpret_cast<char *>(stereo), sizeof(stereo));
    if (readBytes == 0) {
        finishCapture();
        return;
    }
    const size_t frames = readBytes / (2 * sizeof(int32_t));
    const size_t count = min(frames, (audioLimit - audioBytes) / sizeof(int16_t));
    for (size_t index = 0; index < count; ++index) {
        // INMP441 uses the left slot. Give speech 18 dB of gain before reducing to PCM16.
        const int32_t sample = stereo[index * 2] >> 13;
        mono[index] = static_cast<int16_t>(constrain(sample, -32768, 32767));
    }
    if (capture.write(reinterpret_cast<const uint8_t *>(mono), count * sizeof(int16_t)) != count * sizeof(int16_t)) {
        // Keep only frames that were fully written before the error.
        finishCapture();
        return;
    }
    audioBytes += count * sizeof(int16_t);
    if (audioLimit - audioBytes < sizeof(int16_t)) finishCapture();
}

String nextRecordingPath(File &directory) {
    bool isDirectory = false;
    for (String path = directory.getNextFileName(&isDirectory); !path.isEmpty();
         path = directory.getNextFileName(&isDirectory)) {
        const int separator = path.lastIndexOf('/');
        if (!isDirectory && isRecordingFileName(path.c_str() + (separator + 1))) return path;
    }
    return "";
}

String pathForID(const uint8_t *id) {
    File directory = SD.open(recordingDirectory);
    for (String path = nextRecordingPath(directory); !path.isEmpty(); path = nextRecordingPath(directory)) {
        const int start = path.lastIndexOf('/') + 1;
        uint8_t existing[16];
        recorderParseUUID(path.c_str() + start, existing);
        if (memcmp(existing, id, sizeof(existing)) == 0) return path;
    }
    return "";
}

bool archiveAcknowledgedRecording(const String &path) {
    const time_t now = time(nullptr);
    if (!clockSynchronized || !isValidRecorderTime(now)) return false;
    if (!SD.exists(sentDirectory) && !SD.mkdir(sentDirectory)) return false;

    const String archivePath = String(sentDirectory) + "/" + String(static_cast<unsigned long>(now))
        + "_" + (path.c_str() + (path.lastIndexOf('/') + 1));
    return !SD.exists(archivePath) && SD.rename(path, archivePath);
}

void cleanExpiredArchiveEntry() {
    if (!clockSynchronized) return;
    const time_t now = time(nullptr);
    if (!isValidRecorderTime(now)) return;

    if (!sentListing) {
        const uint32_t currentMs = millis();
        if (archiveScanStarted && currentMs - lastArchiveScanMs < archiveScanIntervalMs) return;
        archiveScanStarted = true;
        lastArchiveScanMs = currentMs;
        sentListing = SD.open(sentDirectory);
        if (!sentListing || !sentListing.isDirectory()) {
            sentListing.close();
            return;
        }
    }

    // Inspect one directory entry per iteration so a large archive doesn't block capture or BLE.
    bool isDirectory = false;
    const String path = sentListing.getNextFileName(&isDirectory);
    if (path.isEmpty()) {
        sentListing.close();
        return;
    }
    const char *name = path.c_str() + (path.lastIndexOf('/') + 1);
    if (!isDirectory && isExpiredSentRecording(name, now) && !SD.remove(path)) {
        Serial.println("Can't remove an expired recording from the archive.");
    }
}

void handleTransfer(const RecorderBluetooth::Request &request) {
    using namespace RecorderBluetooth;
    const auto command = static_cast<RecorderCommand>(request.bytes[1]);
    const uint8_t argumentSize = request.size - 2;
    const uint8_t *arguments = request.bytes + 2;
    uint8_t *output = responseBuffer();
    if (capture) {
        reply(request, RecorderReply::busy);
        return;
    }
    switch (command) {
        case RecorderCommand::clock: {
            if (argumentSize != 4) break;
            const time_t seconds = recorderReadUInt32(arguments);
            if (!isValidRecorderTime(seconds)) break;
            const timeval timeOfDay = {seconds, 0};
            const bool updated = settimeofday(&timeOfDay, nullptr) == 0;
            if (updated) clockSynchronized = true;
            reply(request, updated ? RecorderReply::success : RecorderReply::storage);
            return;
        }
        case RecorderCommand::list: {
            if (argumentSize != 1 || arguments[0] > 1) break;
            if (arguments[0] == 1) {
                listing.close();
                listing = SD.open(recordingDirectory);
            }
            if (!listing || !listing.isDirectory()) {
                reply(request, RecorderReply::storage);
                return;
            }
            uint8_t count = 0;
            while (count < pageSize) {
                const String path = nextRecordingPath(listing);
                if (path.isEmpty()) {
                    listing.close();
                    break;
                }
                const char *name = path.c_str() + (path.lastIndexOf('/') + 1);
                auto *entry = output + count * entrySize;
                recorderParseUUID(name, entry);
                recorderWriteUInt32(entry + 16, strtoul(name + 37, nullptr, 10));
                ++count;
            }
            reply(request, RecorderReply::success, count * entrySize);
            return;
        }
        case RecorderCommand::open: {
            if (argumentSize != 16) break;
            downloads.close();
            const String path = pathForID(arguments);
            if (!path.isEmpty()) downloads = SD.open(path, FILE_READ);
            if (!downloads || downloads.size() > UINT32_MAX) {
                reply(request, RecorderReply::storage);
                return;
            }
            recorderWriteUInt32(output, downloads.size());
            reply(request, RecorderReply::success, 4);
            return;
        }
        case RecorderCommand::read: {
            if (argumentSize != 4 || !downloads) break;
            const uint32_t offset = recorderReadUInt32(arguments);
            if (offset >= downloads.size()) break;
            const uint16_t bytes = min<size_t>(maxWindow, downloads.size() - offset);
            if (!downloads.seek(offset) || downloads.read(output, bytes) != bytes) {
                reply(request, RecorderReply::storage);
                return;
            }
            reply(request, RecorderReply::success, bytes);
            return;
        }
        case RecorderCommand::acknowledge: {
            if (argumentSize != 16) break;
            downloads.close();
            const String path = pathForID(arguments);
            const bool acknowledged = path.isEmpty() || archiveAcknowledgedRecording(path);
            reply(request, acknowledged ? RecorderReply::success : RecorderReply::storage);
            return;
        }
    }
    reply(request, RecorderReply::invalid);
}

void checkButton() {
    const bool bootPressed = digitalRead(bootButtonPin) == LOW;
    const bool switchPressed = digitalRead(switchPin) == LOW;
    const auto action = recordButton.update(bootPressed, switchPressed, millis(), static_cast<bool>(capture));
    if (action == RecorderButton::openPairingWindow) {
        RecorderBluetooth::openPairingWindow();
        return;
    }
    if (action != RecorderButton::toggleRecording) return;

    if (capture) finishCapture();
    else startCapture();
}

void updatePairingIndicator() {
    const bool pairing = RecorderBluetooth::pairingWindowActive();
    if (capture || pairing == pairingIndicatorOn) return;
    pairingIndicatorOn = pairing;
    indicator(0, 0, pairing ? 24 : 0);
}
}  // namespace

void setup() {
    Serial.begin(115200);
    pinMode(bootButtonPin, INPUT_PULLUP);
    pinMode(switchPin, INPUT_PULLUP);
    indicator(0, 0, 0);
    SPI.begin(sdClockPin, sdMisoPin, sdMosiPin, sdChipSelectPin);
    if (!SD.begin(sdChipSelectPin, SPI, sdFrequencyHz, "/sd", 5, false)) {
        signalFailure("Can't mount microSD. Insert a FAT32 card and restart.");
        return;
    }
    if (!SD.exists(recordingDirectory) && !SD.mkdir(recordingDirectory)) {
        signalFailure("Can't create the WeeklyWins directory on microSD.");
        return;
    }
    if (SD.exists(partialPath) && !SD.remove(partialPath)) {
        signalFailure("Can't remove the unfinished recording on microSD.");
        return;
    }
    if (!RecorderBluetooth::begin()) {
        signalFailure("Can't start Bluetooth.");
        return;
    }
    microphone.setPins(clockPin, wordSelectPin, -1, dataPin);
    initialized = true;
}

void loop() {
    if (!initialized) {
        delay(50);
        return;
    }
    checkButton();
    updatePairingIndicator();
    if (capture) captureSamples();
    const uint32_t currentSession = RecorderBluetooth::session();
    if (transferSession != currentSession) {
        listing.close();
        downloads.close();
        transferSession = currentSession;
    }
    RecorderBluetooth::poll();
    RecorderBluetooth::Request request;
    if (RecorderBluetooth::receive(request)) handleTransfer(request);
    if (!capture) {
        cleanExpiredArchiveEntry();
        delay(1);
    }
}
