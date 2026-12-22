import Foundation

enum EventExtractor {
    static func extract(_ transcript: String, recordingID: UUID) -> [DiaryEvent] {
        let text = transcript.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !text.isEmpty else { return [] }
        return [DiaryEvent(
            recordingID: recordingID,
            sourceText: text,
            text: text,
            completion: isPending(text) ? .notCompleted : .completed
        )]
    }

    private static func isPending(_ text: String) -> Bool {
        let leadingNegation = #"^(?:(?:я|мы|сегодня|вчера|дома|утром|вечером)\s+)*не\s+\p{L}+"#
        let negatedVerb = #"\bне\s+(?:\p{L}+(?:л|ла|ли|ло|ет|ит|ют|ат|ят)(?:ся|сь)?|мог|смог|могу|можем)\b"#
        let negatedResult = #"\bне\s+(?:выполнен|отправлен|сделан|закончен|подготовлен|заверш[её]н)[аоы]?\b"#
        let intent = #"\b(?:планирую|собираюсь|нужно|надо|не\s+буду)\b"#
        let futureActions = #"(?:проверю|заеду|позвоню|отправлю|заберу|сделаю|разберу)"#
        let future = "^(?:(?:я|сначала|сегодня|завтра|на выходных)\\s+)*(?:хочу|\(futureActions))\\b"
        let description = text.range(of: #"(?i)\b(?:обсудил(?:а|и)?|проверил(?:а|и)?|уточнил(?:а|и)?)\s*[,]?\s+(?:почему|что|как)\b"#,
                                     options: .regularExpression)
        let recap = text.range(of: #"(?i)\b(?:теперь\s+)?подведу\s+итог(?:и)?\s+дня\b"#, options: .regularExpression)
        let end = [description?.upperBound, recap?.lowerBound].compactMap { $0 }.min() ?? text.endIndex
        let mainClause = text[..<end]
        return mainClause.range(of: "(?i)\(leadingNegation)|\(negatedVerb)|\(negatedResult)|\(intent)|\(future)",
                          options: .regularExpression) != nil
    }
}
