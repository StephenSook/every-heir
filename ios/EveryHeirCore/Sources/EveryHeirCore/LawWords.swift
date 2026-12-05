/// The words a person's text sends to the law search. Relate's full-text parser reads words
/// separated by spaces, any one of which matches. It refuses an empty query, parentheses and an
/// escaped term its analyzer would split, and a one-letter word such as the "s" of "widow's"
/// matches nearly every quote. So, as src/everyheir/search.py and the web page do, the text is cut
/// to its runs of two or more letters or digits, read code point by code point, lowercased and
/// joined by spaces. Nothing is searched when none are left. Lowercasing keeps a person's "AND",
/// "OR" or "NOT" a plain word: the parser reads those uppercase words as operators, and its
/// English analyzer lowercases every word it indexes, so the matches are otherwise the same.
public enum LawWords {
    public static func terms(_ text: String) -> String? {
        var words: [String] = []
        var run = String.UnicodeScalarView()
        func close() {
            if run.count >= 2 { words.append(String(run).lowercased()) }
            run = String.UnicodeScalarView()
        }
        for scalar in text.unicodeScalars {
            switch scalar.properties.generalCategory {
            case .uppercaseLetter, .lowercaseLetter, .titlecaseLetter, .modifierLetter, .otherLetter,
                .decimalNumber, .letterNumber, .otherNumber:
                run.append(scalar)
            default:
                close()
            }
        }
        close()
        return words.isEmpty ? nil : words.joined(separator: " ")
    }
}
