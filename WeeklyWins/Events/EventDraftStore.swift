import Foundation

struct EventDraftStore {
    var defaults: UserDefaults = .standard

    private struct Snapshot: Codable {
        let event: DiaryEvent
        let baseline: DiaryEvent?
    }

    func save(_ event: DiaryEvent, baseline: DiaryEvent? = nil) throws {
        let data = try JSONEncoder().encode(Snapshot(event: event, baseline: baseline))
        defaults.set(data, forKey: key(event.id))
    }

    func load(for event: DiaryEvent) -> DiaryEvent? {
        guard let data = defaults.data(forKey: key(event.id)) else { return nil }
        if let snapshot = try? JSONDecoder().decode(Snapshot.self, from: data) {
            guard snapshot.baseline == nil || snapshot.baseline == event,
                  snapshot.event.id == event.id, snapshot.event.recordingID == event.recordingID else { return nil }
            return snapshot.event
        }
        // Read drafts saved before baseline tracking was introduced.
        guard let draft = try? JSONDecoder().decode(DiaryEvent.self, from: data),
              draft.id == event.id, draft.recordingID == event.recordingID else { return nil }
        return draft
    }

    func remove(id: UUID) { defaults.removeObject(forKey: key(id)) }

    func removeLegacyReviewDraft(recordingID: UUID) {
        defaults.removeObject(forKey: "event-review-draft-\(recordingID.uuidString)")
    }

    private func key(_ id: UUID) -> String { "event-draft-\(id.uuidString)" }
}
