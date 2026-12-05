import XCTest

@testable import EveryHeir

/// The worksheet's questions for a lawyer, the web's `lawyer-questions.test.ts` case for case.
final class LawyerQuestionsTests: XCTestCase {
    private let sale =
        "Ask your lawyer: has any owner listed here sold, given away or renounced a share? This worksheet doesn't read deeds."
    private let sign = "Ask your lawyer: who must sign for each owner listed here?"
    private let assumes = "Ask your lawyer: does each line under \"What these shares assume\" hold for this family?"

    func testWithNothingMissingAndNothingAssumedItAsksAboutSalesAndWhoSigns() {
        XCTAssertEqual(Worksheet.lawyerQuestions(missingFor: [], assumes: false), [sale, sign])
    }

    func testNamesEachOwnerWithFactsStillMissingFirst() {
        XCTAssertEqual(
            Worksheet.lawyerQuestions(missingFor: ["J. C. Reed"], assumes: false).first,
            "Ask your lawyer: what record would settle the facts still missing for J. C. Reed?")
        XCTAssertTrue(Worksheet.lawyerQuestions(missingFor: ["A", "B"], assumes: false)[0].contains("missing for A and B?"))
        XCTAssertTrue(
            Worksheet.lawyerQuestions(missingFor: ["A", "B", "C"], assumes: false)[0].contains("missing for A, B and C?"))
    }

    func testAsksWhetherTheAssumptionsHoldWhenTheWorksheetListsThem() {
        XCTAssertEqual(Worksheet.lawyerQuestions(missingFor: [], assumes: true), [assumes, sale, sign])
    }

    func testKeepsToThreeQuestionsDroppingWhoSignsWhenBothConditionsShow() {
        let asked = Worksheet.lawyerQuestions(missingFor: ["J. C. Reed"], assumes: true)
        XCTAssertEqual(asked.count, 3)
        XCTAssertEqual(Array(asked.dropFirst()), [assumes, sale])
    }

    func testEveryQuestionIsAQuestionForALawyerNeverAdvice() throws {
        let advice = try NSRegularExpression(
            pattern: "\\b(should|must not|you must|we recommend|file|sue)\\b", options: [.caseInsensitive])
        for (missing, assumed) in [([String](), false), (["A"], true)] {
            for question in Worksheet.lawyerQuestions(missingFor: missing, assumes: assumed) {
                XCTAssertTrue(question.hasPrefix("Ask your lawyer: "), question)
                XCTAssertTrue(question.contains("?"), question)
                let range = NSRange(question.startIndex..., in: question)
                XCTAssertNil(advice.firstMatch(in: question, range: range), question)
            }
        }
    }
}
