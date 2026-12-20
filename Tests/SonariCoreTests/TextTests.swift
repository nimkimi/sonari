import Testing
@testable import SonariCore

@Suite struct NormaliserTests {
    @Test(arguments: [
        ("See [the docs](https://x.dev/a) now", "See the docs now"),
        ("Run `swift test` first", "Run swift test first"),
        ("## Next steps", "Next steps"),
        ("This is **bold**, *it*, ***both*** and __under__", "This is bold, it, both and under"),
        ("Keep snake_case_name and file_name.py", "Keep snake_case_name and file_name.py"),
        ("Open https://example.com/a?b=1 to check", "Open link to check"),
        ("- an item", "an item"),
        ("* another", "another"),
        ("2. second step", "2, second step"),
        ("| Name | Value |", "Name, Value"),
        ("  lots   of\tspace  ", "lots of space"),
    ])
    func normalizes(_ input: String, _ expected: String) {
        #expect(Text.normalize(input) == expected)
    }

    @Test func tableSeparatorsAndRules() {
        #expect(Text.isTableSeparator("|---|:---:|"))
        #expect(Text.isTableSeparator("---"))
        #expect(!Text.isTableSeparator("| a | b |"))
    }

    @Test func listItems() {
        #expect(Text.isListItem("- x") && Text.isListItem("12. x") && Text.isListItem("3) x"))
        #expect(!Text.isListItem("-x") && !Text.isListItem("3.5 times") && !Text.isListItem("plain"))
    }
}

@Suite struct AssemblerTests {
    @Test func sentencesSplitAtLineEndsAndSpaces() {
        var a = Assembler()
        #expect(a.feed("One. Two! Three?\nFour", final: false) == ["One.", "Two!", "Three?"])
        #expect(a.hasPartial)
        #expect(a.feed("continues here.\n", final: false) == ["Four continues here."])
        #expect(!a.hasPartial)
    }

    @Test func decimalsAndQuotesStayWhole() {
        var a = Assembler()
        #expect(a.feed("It is 3.5 times faster. He said \"done.\" Then left.\n", final: false)
            == ["It is 3.5 times faster.", "He said \"done.\"", "Then left."])
    }

    @Test func blankLineHeadingListAndTableEndAChunk() {
        var a = Assembler()
        let out = a.feed("""
            Intro without a stop

            # Title
            Body line
            - first item
            continued
            - second item
            | a | b |
            |---|---|
            | 1 | 2 |
            Tail
            """, final: true)
        #expect(out == ["Intro without a stop", "Title", "Body line", "first item continued", "second item",
                        "a, b", "1, 2", "Tail"])
    }

    @Test func fenceBecomesASummary() {
        var a = Assembler()
        #expect(a.feed("Look:\n```swift\nlet a = 1\nlet b = 2\n```\nAfter.\n", final: false)
            == ["Look:", "2-line swift code block", "After."])
        #expect(a.feed("```\nx\n", final: false) == [])
        #expect(a.feed("```\n", final: false) == ["1-line code block"])
    }

    @Test func unterminatedFenceIsSummarisedAtFinal() {
        var a = Assembler()
        #expect(a.feed("```py\nx = 1\n", final: false) == [])
        #expect(a.feed("", final: true) == ["1-line py code block"])
    }

    @Test func finalMayEndMidLineOrBeEmpty() {
        var a = Assembler()
        #expect(a.feed("Almost there", final: false) == [])
        #expect(a.feed("", final: true) == ["Almost there"])
        var b = Assembler()
        #expect(b.feed("Last words without newline", final: true) == ["Last words without newline"])
    }

    /// A flush speaks the partial, and the message stays open.
    @Test func flushKeepsTheMessageOpen() {
        var a = Assembler()
        #expect(a.feed("Thinking about it", final: false) == [])
        #expect(a.flush() == ["Thinking about it"])
        #expect(a.flush() == [])
        #expect(a.feed("and done.\n", final: false) == ["and done."])
    }

    @Test func fragmentsWithoutLettersAreNotSpoken() {
        var a = Assembler()
        #expect(a.feed("-\n\n...\n\nOk.\n", final: true) == ["Ok."])
    }
}
