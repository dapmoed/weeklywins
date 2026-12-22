import XCTest
@testable import WeeklyWins

final class EventExtractionTests: XCTestCase {
    func testTranscriptProducesOneEventWithFullTextAndSource() {
        let texts = [
            "Подготовил отчёт. Купил продукты; помыл посуду.",
            "Работал над проектом два часа, потом купил продукты и помыл посуду.",
            "Не отправил отчёт, но подготовил инструкцию",
            "вчера после работы я зашёл в магазин у дома и купил хлеб яйца и корм для кота молоко забыл поэтому сегодня утром вернулся за ним",
            #"Сегодня запишем событие рабочего и домашнего дня утром проверил календарь открыл рабочую почту и посмотрел сообщение команды ответил на короткие вопрос коллеги настройки сервиса на этот ответ ушло примерно 5 минут потом посмотрел список незавершенных задачей выбрал то которое мешало остальным участникам команды продолжать работу прошла встреча по микро service вайфая авторизации"#,
            "Прошла встреча по микросервису вай Фай  аторизация. Решили что нужно ответить в инфосеке. Часовая встреча",
            "Сегодня собрал прибор и проверил показания",
            "Я вчера починил авторизацию я сегодня поменял пароль сегодня проверил доступ"
        ]
        for text in texts {
            let id = UUID()
            let events = EventExtractor.extract(text, recordingID: id)
            XCTAssertEqual(events.count, 1, text)
            let event = events[0]
            XCTAssertEqual(event.recordingID, id, text)
            XCTAssertEqual(event.text, text, text)
            XCTAssertEqual(event.sourceText, text, text)
        }
    }

    func testTranscriptIsTrimmedAndEmptyTranscriptProducesNoEvents() {
        XCTAssertEqual(EventExtractor.extract("  Купил хлеб.\n", recordingID: UUID()).map(\.text), ["Купил хлеб."])
        XCTAssertTrue(EventExtractor.extract("", recordingID: UUID()).isEmpty)
        XCTAssertTrue(EventExtractor.extract(" \n\t ", recordingID: UUID()).isEmpty)
    }

    func testSingleEventKeepsPendingStatus() {
        for text in ["Не помыл посуду", "Встреча не состоялась", "Работа не завершилась",
                     "Задача не выполнена", "Письмо не отправлено"] {
            let events = EventExtractor.extract(text, recordingID: UUID())
            XCTAssertEqual(events.count, 1, text)
            XCTAssertEqual(events.first?.completion, .notCompleted, text)
        }
        for text in ["Починил сервис по вай фай авторизации была проблема с паролем",
                     "Проверил как прошла встреча", "Проверил почему сервис не работал",
                     "Прошла встреча"] {
            let events = EventExtractor.extract(text, recordingID: UUID())
            XCTAssertEqual(events.count, 1, text)
            XCTAssertEqual(events.first?.completion, .completed, text)
        }
    }

    @MainActor
    func testCompletedTranscriptionPersistsOneEventForWholeRecording() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let store = RecordingStore(directory: directory)

        let recording = try store.beginRecording()
        try Data([1, 2, 3]).write(to: store.fileURL(for: recording))
        try store.finalizeRecording(id: recording.id, duration: 60)
        let text = "Сегодня запишу несколько рабочих и домашних дел прошла встреча по микро сервису вайфая авторизации обсудили проблему с доступом и решили что нужно ответить в информационную безопасность встреча длилась 01:00 после встречи починил сервис по вайфая авторизации была проблема с паролем теперь подключение проходит успешно затем поменяла пароль в сервисе SNS паблишер проверил что сообщения отправляются на обед сходил в магазин купил хлеб молоко и яблоки дома помыл посуду на это ушло 15 минут"
        try store.updateTranscription(recordingID: recording.id, transcript: text,
                                      processingState: .completed, errorMessage: nil)

        let restored = RecordingStore(directory: directory)
        let stored = try XCTUnwrap(restored.recordings.first)
        XCTAssertEqual(stored.transcript, text)
        let events = try XCTUnwrap(stored.events)
        XCTAssertEqual(events.count, 1)
        XCTAssertEqual(events.first?.text, text)
        XCTAssertEqual(events.first?.sourceText, text)
        XCTAssertEqual(events.first?.recordingID, recording.id)
        let entries = ReportQuery.events(in: restored.recordings, period: .day, date: recording.recordedAt)
        XCTAssertEqual(entries.count, 1)
        XCTAssertEqual(entries.first?.event.text, text)
    }

    @MainActor
    func testLegacySplitEventsAreMergedOnLoad() throws {
        func loadStore(transcript: String?, events: [DiaryEvent], manuallyEdited: Bool,
                       sources: [UUID: EventCategorySource]? = nil) throws -> RecordingStore {
            let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            addTeardownBlock { try? FileManager.default.removeItem(at: directory) }
            try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
            let id = events[0].recordingID
            var recording = Recording(id: id, recordedAt: .now, fileName: "recording-\(id.uuidString).m4a",
                                      state: .saved, processingState: .completed)
            recording.transcript = transcript
            recording.events = events
            recording.eventsManuallyEdited = manuallyEdited
            recording.eventCategorySources = sources
            let data = try JSONEncoder().encode([recording])
            try data.write(to: directory.appendingPathComponent("recordings.json"))
            return RecordingStore(directory: directory)
        }

        let id = UUID()
        let first = DiaryEvent(recordingID: id, sourceText: "Купил хлеб", text: "Купил хлеб", category: .home)
        let second = DiaryEvent(recordingID: id, sourceText: "Помыл посуду", text: "Помыл посуду", category: .home)
        let transcript = "Купил хлеб. Помыл посуду."
        let mergedStore = try loadStore(
            transcript: transcript,
            events: [first, second],
            manuallyEdited: true,
            sources: [first.id: .manual, second.id: .manual]
        )
        let merged = try XCTUnwrap(mergedStore.recordings.first?.events)
        XCTAssertEqual(merged.count, 1)
        XCTAssertEqual(merged.first?.id, first.id)
        XCTAssertEqual(merged.first?.text, transcript)
        XCTAssertEqual(merged.first?.sourceText, transcript)
        XCTAssertEqual(merged.first?.category, .home)
        XCTAssertEqual(merged.first?.recordingID, id)
        XCTAssertEqual(mergedStore.recordings.first?.eventCategorySources, [first.id: .manual])

        let mixedID = UUID()
        let mixedFirst = DiaryEvent(recordingID: mixedID, sourceText: "Подготовил отчёт", text: "Подготовил отчёт", category: .work)
        let mixedSecond = DiaryEvent(recordingID: mixedID, sourceText: "Купил продукты", text: "Купил продукты", category: .home)
        let mixedStore = try loadStore(
            transcript: "Подготовил отчёт. Купил продукты.",
            events: [mixedFirst, mixedSecond],
            manuallyEdited: true
        )
        let mixed = try XCTUnwrap(mixedStore.recordings.first?.events)
        XCTAssertEqual(mixed.count, 1)
        XCTAssertEqual(mixed.first?.category, .unclassified)
        XCTAssertEqual(mixed.first?.text, "Подготовил отчёт. Купил продукты.")
        XCTAssertEqual(mixedStore.recordings.first?.eventCategorySources, [mixedFirst.id: .automatic])

        let fallbackID = UUID()
        let fallbackFirst = DiaryEvent(recordingID: fallbackID, sourceText: "Купил хлеб", text: "Купил хлеб")
        let fallbackSecond = DiaryEvent(recordingID: fallbackID, sourceText: "Помыл посуду", text: "Помыл посуду")
        let fallbackStore = try loadStore(
            transcript: nil,
            events: [fallbackFirst, fallbackSecond],
            manuallyEdited: false
        )
        let fallback = try XCTUnwrap(fallbackStore.recordings.first?.events)
        XCTAssertEqual(fallback.count, 1)
        XCTAssertEqual(fallback.first?.text, "Купил хлеб Помыл посуду")
        XCTAssertEqual(fallback.first?.sourceText, "Купил хлеб Помыл посуду")
    }

    @MainActor
    func testCompletedTranscriptionLearnsFromManualCategoryOnSingleEvent() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let store = RecordingStore(directory: directory)

        func addTranscript(_ text: String, to store: RecordingStore) throws -> Recording {
            let recording = try store.beginRecording()
            try store.updateTranscription(recordingID: recording.id, transcript: text,
                                          processingState: .completed, errorMessage: nil)
            return try XCTUnwrap(store.recordings.first { $0.id == recording.id })
        }
        func label(_ recording: Recording, as category: EventCategory, in store: RecordingStore) throws {
            var events = try XCTUnwrap(store.recordings.first { $0.id == recording.id }?.events)
            XCTAssertEqual(events.count, 1)
            events[0].category = category
            try store.saveEvents(recordingID: recording.id, events: events)
        }

        let work1 = try addTranscript("Обсудил созвон команды релиза продукта", to: store)
        try label(work1, as: .work, in: store)
        let sparse = try addTranscript("Подготовил созвон команды релиза", to: store)
        XCTAssertEqual(sparse.events?.map(\.category), [.unclassified])

        let work2 = try addTranscript("Провел созвон команды релиза", to: store)
        try label(work2, as: .work, in: store)
        let home1 = try addTranscript("Купил хлеб молоко продукты", to: store)
        try label(home1, as: .home, in: store)
        let home2 = try addTranscript("Заказал хлеб молоко продукты", to: store)
        try label(home2, as: .home, in: store)

        let new = try addTranscript("Подготовил созвон команды релиза", to: store)
        XCTAssertEqual(new.events?.map(\.category), [.work])
        try label(new, as: .hobby, in: store)
        let reloaded = RecordingStore(directory: directory)
        try reloaded.updateTranscription(recordingID: new.id, transcript: "Повторная расшифровка",
                                         processingState: .completed, errorMessage: nil)
        XCTAssertEqual(reloaded.recordings.first { $0.id == new.id }?.events?.map(\.category), [.hobby])

        let reloadedRecording = try XCTUnwrap(reloaded.recordings.first { $0.id == new.id })
        let reloadedEvents = try XCTUnwrap(reloadedRecording.events)
        XCTAssertEqual(reloadedEvents.count, 1)
        XCTAssertEqual(reloadedEvents.map { reloadedRecording.eventCategorySources?[$0.id] }, [.manual])
        try label(work2, as: .hobby, in: reloaded)
        let revised = try addTranscript("Подготовил созвон команды релиза", to: reloaded)
        XCTAssertEqual(revised.events?.map(\.category), [.hobby])
    }

    func testCategoryClassifierUsesLegacyLabelsButAbstainsWhenTheyDisagree() {
        func recording(_ text: String, category: EventCategory, confirmed: Bool? = nil) -> Recording {
            let id = UUID()
            var recording = Recording(id: id, recordedAt: .now, fileName: "", state: .saved)
            recording.eventsManuallyEdited = true
            let event = DiaryEvent(recordingID: id, sourceText: text, text: text, category: category)
            recording.events = [event]
            if let confirmed { recording.eventCategorySources = [event.id: confirmed ? .manual : .automatic] }
            return recording
        }
        let work = [
            recording("Обсудил созвон команды релиза", category: .work),
            recording("Провел созвон команды релиза", category: .work)
        ]
        let input = "Подготовил созвон команды релиза"
        XCTAssertEqual(EventCategoryClassifier(recordings: work).category(for: input), .work)
        let competing = [
            recording("Обсудил созвон команды релиза", category: .hobby),
            recording("Провел созвон команды релиза", category: .hobby)
        ]
        XCTAssertEqual(EventCategoryClassifier(recordings: work + competing).category(for: input), .unclassified)
        let automatic = recording("Провел созвон команды релиза", category: .work, confirmed: false)
        XCTAssertEqual(EventCategoryClassifier(recordings: [work[0], automatic]).category(for: input), .unclassified)
    }

    func testCategoryClassifierAcceptsOneStrongMatchButRejectsWeakOrConflictingEvidence() {
        func example(_ text: String, category: EventCategory) -> Recording {
            let id = UUID()
            var recording = Recording(id: id, recordedAt: .now, fileName: "", state: .saved)
            let event = DiaryEvent(recordingID: id, sourceText: text, text: text, category: category)
            recording.events = [event]
            recording.eventCategorySources = [event.id: .manual]
            return recording
        }

        let sample = "Настроил доступ личного кабинета клиента"
        let related = "Проверил доступ личного кабинета клиента после установки обновления"
        let work = example(sample, category: .work)
        let classifier = EventCategoryClassifier(recordings: [work])
        XCTAssertEqual(classifier.category(for: related), .work)
        XCTAssertEqual(classifier.category(for: "Проверил доступ к фотографиям"), .unclassified)
        XCTAssertEqual(classifier.category(for: "Доступ клиента настроил кабинет личного помощника"), .unclassified)

        let conflicting = example(sample, category: .hobby)
        XCTAssertEqual(EventCategoryClassifier(recordings: [work, conflicting]).category(for: related), .unclassified)
    }

    @MainActor
    func testStaleReviewCannotOverwriteNewerEventChanges() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let store = RecordingStore(directory: directory)
        let recording = try store.beginRecording()
        let original = DiaryEvent(recordingID: recording.id, sourceText: "Текст", text: "Дело")
        try store.saveEvents(recordingID: recording.id, events: [original])
        let individualDrafts = EventDraftStore()
        defer { individualDrafts.remove(id: original.id) }
        try individualDrafts.save(original)
        var updated = original
        updated.category = .home
        try store.saveEvents(recordingID: recording.id, events: [updated])
        XCTAssertNil(individualDrafts.load(for: updated))
        XCTAssertThrowsError(try store.saveEvents(recordingID: recording.id, events: [], expectedEvents: [original]))
        XCTAssertEqual(store.recordings.first?.events, [updated])
        try store.saveEvents(recordingID: recording.id, events: [], expectedEvents: [updated])
        XCTAssertEqual(store.recordings.first?.events, [])
    }

    func testIndividualDraftOnlyRestoresAgainstItsOriginalBaseline() throws {
        let suite = "event-baseline-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let original = DiaryEvent(recordingID: UUID(), sourceText: "Текст", text: "Исходное дело")
        var edited = original
        edited.text = "Черновик"
        let store = EventDraftStore(defaults: defaults)
        try store.save(edited, baseline: original)
        XCTAssertEqual(store.load(for: original), edited)
        var newer = original
        newer.category = .home
        XCTAssertNil(store.load(for: newer))
    }

    func testEventDraftSurvivesReopeningAndCanBeDiscarded() throws {
        let suite = "event-drafts-\(UUID().uuidString)"
        let defaults = try XCTUnwrap(UserDefaults(suiteName: suite))
        defer { defaults.removePersistentDomain(forName: suite) }
        let original = DiaryEvent(recordingID: UUID(), sourceText: "Купил хлеб", text: "Купил хлеб")
        var edited = original
        edited.text = "Купил хлеб и молоко"
        try EventDraftStore(defaults: defaults).save(edited)
        let restoredStore = EventDraftStore(defaults: defaults)
        XCTAssertEqual(restoredStore.load(for: original)?.text, edited.text)
        restoredStore.remove(id: original.id)
        XCTAssertNil(restoredStore.load(for: original))
    }

    @MainActor
    func testAllSavePathsRejectEmptyEventTitle() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let store = RecordingStore(directory: directory)
        let recording = try store.beginRecording()
        let event = DiaryEvent(recordingID: recording.id, sourceText: "Текст", text: "  \n  ")
        XCTAssertThrowsError(try store.saveEvents(recordingID: recording.id, events: [event]))
        XCTAssertNil(store.recordings.first?.events)
    }

    @MainActor
    func testCorrectingTranscriptRefreshesUntouchedSuggestionAndPreservesEdits() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let store = RecordingStore(directory: directory)
        let record = try store.beginRecording()
        try store.updateTranscription(recordingID: record.id, transcript: "Купил хлеб", processingState: .completed, errorMessage: nil)
        try store.updateTranscription(recordingID: record.id, transcript: "Купил молоко", processingState: .completed, errorMessage: nil)
        XCTAssertEqual(store.recordings.first?.events?.count, 1)
        XCTAssertEqual(store.recordings.first?.events?.first?.text, "Купил молоко")
        var events = try XCTUnwrap(store.recordings.first?.events)
        events[0].category = .home
        try store.saveEvents(recordingID: record.id, events: events)
        try store.updateTranscription(recordingID: record.id, transcript: "Купил продукты", processingState: .completed, errorMessage: nil)
        XCTAssertEqual(store.recordings.first?.events?.first?.text, "Купил молоко")
        XCTAssertEqual(store.recordings.first?.events?.first?.category, .home)
    }

    @MainActor
    func testEventEditsPersistAcrossRelaunch() throws {
        let directory = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: directory) }
        let store = RecordingStore(directory: directory)
        let recording = try store.beginRecording()
        var events = EventExtractor.extract("Подготовил отчёт. Купил продукты.", recordingID: recording.id)
        XCTAssertEqual(events.count, 1)
        events[0].category = .work
        events[0].text = "Подготовил годовой отчёт"
        try store.saveEvents(recordingID: recording.id, events: events)
        let restored = RecordingStore(directory: directory)
        XCTAssertEqual(restored.recordings.first?.events?.count, 1)
        XCTAssertEqual(restored.recordings.first?.events?.first?.category, .work)
        XCTAssertEqual(restored.recordings.first?.events?.first?.text, "Подготовил годовой отчёт")
    }
}
