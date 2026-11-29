import SwiftUI

struct RecordingView: View {
    var searchFocused: FocusState<Bool>.Binding
    @ObservedObject private var recorder = RecordingService.shared
    @State private var query = ""
    @State private var error: String?

    private var recordingsByDay: [Date: [Recording]] {
        let calendar = ReportQuery.calendar
        let matching = recorder.recordings.filter { RecordingSearch.matches($0, query: query) }
        return Dictionary(grouping: matching) { calendar.startOfDay(for: $0.recordedAt) }
    }

    var body: some View {
        let groups = recordingsByDay
        VStack(alignment: .leading, spacing: 18) {
            HStack {
                Text("Записи").font(.largeTitle.bold())
                Spacer()
                SettingsButton()
            }
            HStack(spacing: 10) {
                Image(systemName: "magnifyingglass").font(.system(size: 17)).foregroundStyle(StudioTheme.secondary)
                TextField("Текст или дата", text: $query)
                    .accessibilityIdentifier("recording-search")
                    .focused(searchFocused)
                    .submitLabel(.search)
                    .onSubmit { searchFocused.wrappedValue = false }
                if !query.isEmpty {
                    Button { query = "" } label: {
                        Image(systemName: "xmark.circle.fill")
                            .font(.system(size: 17))
                            .frame(width: 44, height: 44)
                            .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Очистить поиск")
                }
            }
            .frame(minHeight: 48)
            .padding(.leading, 14)
            .padding(.trailing, query.isEmpty ? 14 : 0)
            .background(StudioTheme.surface, in: RoundedRectangle(cornerRadius: StudioTheme.cornerRadius))
            if groups.isEmpty {
                ContentUnavailableView(
                    query.isEmpty ? "Пока нет записей" : "Ничего не найдено",
                    systemImage: query.isEmpty ? "waveform" : "magnifyingglass",
                    description: Text(query.isEmpty ? "Сделайте запись на вкладке «Сегодня»." : "Попробуйте другое слово или дату.")
                )
                .frame(maxWidth: .infinity, maxHeight: .infinity)
            } else {
                List {
                    ForEach(groups.keys.sorted(by: >), id: \.self) { day in
                        Section {
                            Text(day.formatted(.dateTime.day().month(.wide).year().locale(Locale(identifier: "ru_RU"))))
                                .font(.subheadline.weight(.semibold)).foregroundStyle(StudioTheme.secondary)
                                .accessibilityAddTraits(.isHeader)
                                .padding(.top, 8)
                                .listRowInsets(EdgeInsets(top: 0, leading: 0, bottom: 0, trailing: 0))
                                .listRowBackground(Color.clear)
                                .listRowSeparator(.hidden)
                            ForEach(groups[day] ?? []) { recording in
                                recordingRow(recording)
                            }
                        }
                        .listSectionSeparator(.hidden)
                    }
                }
                .listStyle(.plain)
                .listRowSpacing(12)
                .scrollContentBackground(.hidden)
                .scrollDismissesKeyboard(.interactively)
            }
        }
        .padding(20).background(StudioTheme.background).foregroundStyle(StudioTheme.text)
        .onAppear { recorder.refreshRecordings() }
        .alert("Не удалось выполнить действие", isPresented: Binding(
            get: { error != nil }, set: { if !$0 { error = nil } }
        )) {
            Button("Готово") { error = nil }
        } message: { Text(error ?? "") }
    }

    private func recordingRow(_ recording: Recording) -> some View {
        let isPlaying = recorder.playingRecordingID == recording.id && recorder.isAudioPlaying
        let row = RecordingRow(recording: recording, isPlaying: isPlaying)
        return Button {
            searchFocused.wrappedValue = false
            do { try recorder.togglePlayback(id: recording.id) }
            catch { self.error = error.localizedDescription }
        } label: {
            row.frame(maxWidth: .infinity, minHeight: 44, alignment: .leading)
                .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .disabled(recorder.isRecording || recorder.isStarting || recording.audioDeletedAt != nil)
        .accessibilityLabel(row.accessibilitySummary)
        .accessibilityValue(isPlaying ? "Идёт воспроизведение" : "Воспроизведение остановлено")
        .accessibilityHint(isPlaying ? "Приостановить воспроизведение" : "Прослушать запись")
        .accessibilityIdentifier("recording-row")
        .listRowInsets(EdgeInsets(top: 0, leading: 0, bottom: 0, trailing: 0))
        .listRowBackground(Color.clear)
        .listRowSeparator(.hidden)
        .swipeActions(edge: .trailing, allowsFullSwipe: false) {
            Button(role: .destructive) {
                searchFocused.wrappedValue = false
                do { try recorder.deleteRecording(id: recording.id) }
                catch { self.error = error.localizedDescription }
            } label: {
                Label("Удалить", systemImage: "trash")
            }
            .tint(StudioTheme.coral)
            .accessibilityIdentifier("recording-swipe-delete")
        }
    }
}

private struct RecordingRow: View {
    let recording: Recording
    let isPlaying: Bool

    var accessibilitySummary: String {
        var parts = [title, durationText, statusText]
        if let transcript = recording.transcript {
            let preview = transcript.prefix(110).trimmingCharacters(in: .whitespacesAndNewlines)
            if !preview.isEmpty { parts.append(preview + (transcript.count > 110 ? "…" : "")) }
        }
        return parts.joined(separator: ", ")
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(alignment: .top, spacing: 12) {
                Image(systemName: isPlaying ? "pause.fill" : "play.fill")
                    .font(.system(size: 17, weight: .semibold))
                    .frame(width: 44, height: 44)
                    .foregroundStyle(StudioTheme.background)
                    .background(StudioTheme.mint, in: Circle())
                    .opacity(recording.audioDeletedAt == nil ? 1 : 0.4)
                    .accessibilityHidden(true)
                VStack(alignment: .leading, spacing: 6) {
                    Text(title)
                        .font(.headline)
                        .accessibilityIdentifier("recording-title-\(recording.id.uuidString)")
                    Text("Аудио · \(durationText)").font(.caption).foregroundStyle(StudioTheme.secondary)
                    if let text = recording.transcript, !text.isEmpty {
                        Text(text).lineLimit(2).font(.subheadline).foregroundStyle(StudioTheme.secondary)
                    }
                }
                Spacer(minLength: 0)
            }
            .padding(16)
            .padding(.bottom, 2)

            Text(statusText)
                .font(.caption)
                .foregroundStyle(recording.errorMessage == nil ? StudioTheme.secondary : StudioTheme.coral)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.horizontal, 16)
                .padding(.vertical, 4)
                .frame(maxWidth: .infinity, alignment: .leading)
                .background(
                    StudioTheme.neutralCategorySurface,
                    in: StudioTheme.bottomStripeShape
                )
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .contentShape(Rectangle())
        .background(StudioTheme.surface, in: RoundedRectangle(cornerRadius: StudioTheme.cornerRadius))
        .clipShape(RoundedRectangle(cornerRadius: StudioTheme.cornerRadius))
    }

    private var title: String {
        "Запись в \(recording.recordedAt.formatted(.dateTime.hour().minute()))"
    }

    private var durationText: String {
        guard let duration = recording.duration, duration.isFinite else { return "длительность не определена" }
        let seconds = max(0, Int(duration.rounded()))
        return String(format: "%d:%02d", seconds / 60, seconds % 60)
    }

    private var statusText: String {
        if recording.audioDeletedAt != nil { return "Аудио удалено" }
        let processingStatus: String
        if recording.state != .saved {
            processingStatus = recording.state.displayName
        } else {
            switch recording.processingState {
            case .pending: processingStatus = recording.automaticTranscriptionPending == true ? "Ожидает расшифровки" : "Готова к расшифровке"
            case .processing: processingStatus = "Расшифровывается"
            case .completed: processingStatus = "Расшифрована · \(eventCountText)"
            case .failed: processingStatus = "Не удалось расшифровать"
            }
        }
        return processingStatus
    }

    private var eventCountText: String {
        let count = recording.events?.count ?? 0
        let lastTwoDigits = count % 100
        let lastDigit = count % 10
        let noun: String
        if (11...14).contains(lastTwoDigits) {
            noun = "событий"
        } else {
            switch lastDigit {
            case 1: noun = "событие"
            case 2...4: noun = "события"
            default: noun = "событий"
            }
        }
        return "\(count) \(noun)"
    }
}
