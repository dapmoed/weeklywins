import SwiftUI

struct TranscriptView: View {
    let recording: Recording
    private let isReadOnly: Bool
    @ObservedObject var recordingService: RecordingService
    @Environment(\.dismiss) private var dismiss
    @Environment(\.dynamicTypeSize) private var dynamicTypeSize
    @State private var isTranscribing = false
    @State private var errorMessage: String?
    @State private var showFullTranscript = false
    @State private var showSettings = false
    @State private var confirmDeletion = false
    @State private var audioUnavailableMessage: String?
    @State private var isSeeking = false
    @State private var seekPosition: TimeInterval = 0
    @State private var previewHeight: CGFloat = 0
    @State private var fullTranscriptHeight: CGFloat = 0

    init(recording: Recording, recordingService: RecordingService, isReadOnly: Bool = false) {
        self.recording = recording
        self.isReadOnly = isReadOnly
        self.recordingService = recordingService
    }

    private var isBusy: Bool { isTranscribing || recordingService.transcribingRecordingIDs.contains(recording.id) }
    private var isLoaded: Bool { recordingService.playingRecordingID == recording.id }
    private var isAudioBlocked: Bool { recordingService.isRecording || recordingService.isStarting }

    var body: some View {
        NavigationStack {
            details
                .padding(20)
                .background(StudioTheme.background)
                .foregroundStyle(StudioTheme.text)
                .navigationTitle("Запись")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .topBarLeading) {
                        Button {
                            recordingService.resumeAutomaticTranscription()
                            dismiss()
                        } label: {
                            Label("Назад", systemImage: "chevron.backward")
                        }
                        .accessibilityIdentifier("recording-details-back")
                    }
                    if !isReadOnly {
                        ToolbarItem(placement: .topBarTrailing) {
                            Menu {
                                Button("Удалить запись", role: .destructive) { confirmDeletion = true }
                                    .disabled(isBusy)
                            } label: {
                                Image(systemName: "ellipsis")
                            }
                            .accessibilityLabel("Действия записи")
                            .accessibilityIdentifier("recording-details-actions")
                        }
                    }
                }
            .sheet(isPresented: $showSettings) { SettingsView() }
            .sheet(isPresented: $showFullTranscript) { fullTranscript }
            .task(id: isAudioBlocked) {
                if !isAudioBlocked { prepareAudio() }
            }
            .onChange(of: isLoaded) { _, loaded in
                if !loaded { isSeeking = false }
            }
            .onDisappear { recordingService.stopPlayback() }
            .confirmationDialog("Удалить запись?", isPresented: $confirmDeletion, titleVisibility: .visible) {
                Button("Удалить запись", role: .destructive) {
                    do {
                        try recordingService.deleteRecording(id: recording.id)
                        dismiss()
                    } catch { errorMessage = error.localizedDescription }
                }
            } message: {
                Text("Аудио, расшифровка и связанные события будут удалены.")
            }
        }.tint(StudioTheme.mint).preferredColorScheme(.dark)
    }

    private var currentRecording: Recording {
        recordingService.recordings.first(where: { $0.id == recording.id }) ?? recording
    }

    private var savedText: String { currentRecording.transcript ?? "" }

    private var details: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text("Записано \(recording.recordedAt.formatted(.dateTime.day().month(.wide).year().hour().minute().locale(Locale(identifier: "ru_RU"))))")
                    .font(.subheadline).foregroundStyle(StudioTheme.secondary)
                if let audioUnavailableMessage {
                    VStack(alignment: .leading, spacing: 6) {
                        Text(audioUnavailableMessage).font(.headline)
                            .accessibilityIdentifier("recording-audio-unavailable")
                    }
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(16)
                    .background(StudioTheme.surface, in: RoundedRectangle(cornerRadius: StudioTheme.cornerRadius))
                } else {
                    player
                }
                transcriptPreview
                if let message = errorMessage ?? currentRecording.errorMessage {
                    Text(message).font(.footnote).foregroundStyle(StudioTheme.coral)
                }
                if isBusy {
                    ProgressView("Расшифровывается…")
                        .frame(minHeight: 44)
                } else if !isReadOnly && audioUnavailableMessage == nil && savedText.isEmpty {
                    Button("Расшифровать") { Task { await transcribe() } }
                        .frame(minHeight: 44)
                }
                if !isReadOnly && currentRecording.processingState == .failed && audioUnavailableMessage == nil {
                    Button("Настройки распознавания") { showSettings = true }
                        .frame(minHeight: 44)
                }
            }
        }
    }

    private var transcriptPreview: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("Расшифровка").font(.headline).accessibilityAddTraits(.isHeader)
            if isReadOnly {
                Text(savedText.isEmpty ? "Расшифровки нет" : savedText)
                    .foregroundStyle(savedText.isEmpty ? StudioTheme.secondary : StudioTheme.text)
                    .fixedSize(horizontal: false, vertical: true)
                    .textSelection(.enabled)
                    .accessibilityIdentifier("source-transcript")
            } else {
                recordingTranscriptPreview
            }
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .background(StudioTheme.surface, in: RoundedRectangle(cornerRadius: StudioTheme.cornerRadius))
    }

    @ViewBuilder
    private var recordingTranscriptPreview: some View {
        Text(savedText.isEmpty ? emptyTranscriptMessage : savedText)
            .foregroundStyle(savedText.isEmpty ? StudioTheme.secondary : StudioTheme.text)
            .lineLimit(savedText.isEmpty ? nil : dynamicTypeSize.isAccessibilitySize ? 2 : 4)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
            .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { previewHeight = $0 }
            .background(alignment: .topLeading) {
                if !savedText.isEmpty {
                    Text(savedText)
                        .fixedSize(horizontal: false, vertical: true)
                        .onGeometryChange(for: CGFloat.self) { $0.size.height } action: { fullTranscriptHeight = $0 }
                        .hidden()
                }
            }
            .accessibilityIdentifier("transcript-preview")
        if !savedText.isEmpty, fullTranscriptHeight > previewHeight + 1 {
            Button("Показать весь текст") { showFullTranscript = true }
                .frame(minHeight: 44)
                .accessibilityIdentifier("show-full-transcript")
        }
    }

    private var emptyTranscriptMessage: String {
        audioUnavailableMessage == nil ? "Здесь появится расшифровка записи" : "Расшифровки нет"
    }

    private var fullTranscript: some View {
        NavigationStack {
            ScrollView {
                Text(savedText)
                    .textSelection(.enabled)
                    .accessibilityIdentifier("full-transcript")
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .padding(16)
                    .background(StudioTheme.surface, in: RoundedRectangle(cornerRadius: StudioTheme.cornerRadius))
                    .padding(20)
            }
            .background(StudioTheme.background)
            .foregroundStyle(StudioTheme.text)
            .navigationTitle("Расшифровка")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) {
                    Button("Готово") { showFullTranscript = false }
                }
            }
        }
    }

    private var playbackPosition: TimeInterval {
        if isSeeking { return seekPosition }
        return isLoaded ? recordingService.playbackPosition : 0
    }
    private var playbackDuration: TimeInterval {
        let duration = isLoaded ? recordingService.playbackDuration : currentRecording.duration ?? 0
        return duration.isFinite ? max(0, duration) : 0
    }
    private var isPlaying: Bool { isLoaded && recordingService.isAudioPlaying }

    private var playButton: some View {
        Button {
            do { try recordingService.togglePlayback(id: recording.id) }
            catch { errorMessage = error.localizedDescription }
        } label: {
            Image(systemName: isPlaying ? "pause.fill" : "play.fill")
                .font(.system(size: 19)).frame(width: 44, height: 44)
                .foregroundStyle(StudioTheme.background).background(StudioTheme.mint, in: Circle())
        }
        .accessibilityLabel(isPlaying ? "Пауза" : "Прослушать")
        .disabled(isAudioBlocked || !isLoaded)
    }

    private var player: some View {
        VStack(spacing: 12) {
            HStack {
                playButton
                Slider(value: Binding(
                    get: { playbackPosition },
                    set: { position in
                        if isSeeking { seekPosition = position }
                        else if isLoaded { recordingService.seekPlayback(to: position) }
                    }
                ), in: 0...(playbackDuration > 0 ? playbackDuration : 1), onEditingChanged: { editing in
                    if editing { seekPosition = playbackPosition }
                    else if isLoaded { recordingService.seekPlayback(to: seekPosition) }
                    isSeeking = editing
                })
                .disabled(isAudioBlocked || !isLoaded)
                .accessibilityLabel("Позиция аудио")
                .accessibilityValue(timeText(playbackPosition))
                .accessibilityIdentifier("recording-playback-position")
            }
            HStack {
                Text(timeText(playbackPosition))
                Spacer()
                Text(timeText(playbackDuration))
            }.font(.caption.monospacedDigit()).foregroundStyle(StudioTheme.secondary)
        }.padding(16).background(StudioTheme.surface, in: RoundedRectangle(cornerRadius: StudioTheme.cornerRadius))
    }

    private func prepareAudio() {
        do {
            try recordingService.preparePlayback(id: recording.id)
            audioUnavailableMessage = nil
        } catch RecordingStoreError.audioFileMissing where currentRecording.audioDeletedAt != nil {
            audioUnavailableMessage = "Аудиофайл удалён"
        } catch RecordingStoreError.audioFileMissing where currentRecording.state == .failed {
            audioUnavailableMessage = "Аудио не сохранилось"
        } catch {
            audioUnavailableMessage = "Аудио недоступно"
        }
    }

    private func timeText(_ time: TimeInterval) -> String {
        guard let seconds = Int(exactly: time.rounded(.down)), seconds >= 0 else { return "—" }
        return "\(seconds / 60):" + String(format: "%02d", seconds % 60)
    }

    @MainActor
    private func transcribe() async {
        isTranscribing = true
        errorMessage = nil
        defer { isTranscribing = false }
        do {
            _ = try await recordingService.transcribe(recordingID: recording.id)
        } catch { errorMessage = error.localizedDescription }
    }
}
