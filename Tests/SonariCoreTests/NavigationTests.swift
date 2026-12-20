import Foundation
import Testing
@testable import SonariCore

/// ⌃⌘← back, ⌃⌘→ skip, ⌃⌘↑ replay over the speaker's last reply.
@Suite struct NavigationTests {
    /// Session A's reply "a1. a2. a3." heard to the end; the voice is idle.
    static func heard(_ text: String = "a1. a2. a3.\n") -> Harness {
        var h = Harness.booted()
        h.claude(Hook.display("A", text, final: true))
        h.drain()
        h.heard.removeAll()
        return h
    }

    /// Session A's reply queued; the announcement and the first `n` sentences heard.
    static func playing(after n: Int, _ text: String = "a1. a2. a3. a4.\n") -> Harness {
        var h = Harness.booted()
        h.claude(Hook.display("A", text, final: true))
        for _ in 0...n { h.finishCurrent() }
        h.heard.removeAll()
        return h
    }

    @Test func backIdleReadsTheLastSentenceEachTime() {
        var e = Harness.booted()
        #expect(e.press(.back) == "Nothing to repeat.")
        #expect(e.press(.replay) == "Nothing to repeat.")
        var h = Self.heard()
        #expect(h.press(.back) == "a3.")
        #expect(h.state.lastReply == "a3.", "/ctl says the sentence it started")
        h.drain()
        #expect(h.heard == ["a3."])
        #expect(h.press(.back) == "a3.", "a finished rewind leaves nothing behind: idle back is the old repeat")
    }

    /// Playing live: cut the sentence, resume from the one before, then the live queue, each once.
    @Test func backWhileTheReplyPlaysResumesFromThePreviousSentence() {
        var h = Self.playing(after: 2)
        #expect(h.state.inFlight?.text == "a3.")
        #expect(h.press(.back) == "a2.")
        h.drain()
        #expect(h.heard == ["a2.", "a3.", "a4."])
        #expect(h.state.sessions["A"]!.dropped == 0)
    }

    /// Each further press goes one more back; at the first sentence there is nothing before it.
    @Test func furtherPressesGoFurtherBack() {
        var h = Self.playing(after: 2)
        #expect(h.press(.back) == "a2.")
        #expect(h.press(.back) == "a1.")
        #expect(h.press(.back) == "Nothing to repeat.")
        h.drain()
        #expect(h.heard == ["Nothing to repeat.", "a1.", "a2.", "a3.", "a4."])
    }

    @Test func replayReadsTheWholeReplyThenTheLiveQueue() {
        var h = Self.heard()
        #expect(h.press(.replay) == "a1.")
        h.claude(Hook.display("B", "b1.\n", final: true, cwd: "/p/api"))
        h.drain()
        #expect(h.heard == ["a1.", "a2.", "a3.", "Session 2, api.", "b1."])
        var p = Self.playing(after: 2)
        #expect(p.press(.replay) == "a1.")
        p.drain()
        #expect(p.heard == ["a1.", "a2.", "a3.", "a4."], "the cut sentence is read once, by the live queue")
    }

    @Test func skipCutsAndGoesOn() {
        var h = Self.playing(after: 1)
        #expect(h.state.inFlight?.text == "a2.")
        #expect(h.press(.skip) == "a3.")
        #expect(h.state.sessions["A"]!.dropped == 1)
        #expect(h.press(.back) == "a2.", "a skipped sentence was heard in part: back reaches it")
        h.drain()
        #expect(h.heard == ["a2.", "a3.", "a4."])

        var r = Self.heard()
        r.press(.replay)
        #expect(r.press(.skip) == "a2.")
        r.drain()
        #expect(r.heard == ["a2.", "a3."])

        var e = Self.heard()
        #expect(e.press(.skip) == "Nothing playing.")
        var last = Self.playing(after: 3)
        #expect(last.press(.skip) == "End.", "skipping the last sentence still answers")
    }

    /// Skip passes over reply sentences only: an ask line is put back and still announced.
    @Test func skipPutsAnAskLineBack() {
        var h = Self.heard()
        h.claude(Hook.question("A", cwd: "/p/app"))
        #expect(h.state.inFlight?.text.hasPrefix("Question, session 1") == true)
        #expect(h.press(.skip)?.hasPrefix("Question, session 1") == true)
        #expect(h.asks("A") == ["q1"])
    }

    /// A new turn's first heard sentence replaces the reply; a turn with nothing heard keeps it.
    @Test func aNewTurnReplacesTheReply() {
        var h = Self.heard()
        h.claude(Hook.event("UserPromptSubmit", "A"))
        h.drain()
        #expect(h.press(.back) == "a3.")
        h.drain()
        h.claude(Hook.display("A", "b1. b2.\n", message: "m2", final: true, turn: "t2"))
        h.drain()
        h.heard.removeAll()
        #expect(h.press(.replay) == "b1.")
        h.drain()
        #expect(h.heard == ["b1.", "b2."])
    }

    /// Finals: the reply is Stop's final text.
    @Test func finalsReplyIsTheFinalText() {
        var h = Harness(state: State(mode: .finals))
        h.boot()
        h.claude(Hook.event("Stop", "A", ["last_assistant_message": "f1. f2."]))
        h.drain()
        #expect(h.press(.back) == "f2.")
    }

    /// The target is the speaker, also after a reply line said something else.
    @Test func backAfterWhereStillFindsTheReply() {
        var h = Self.heard()
        h.press(.where)
        h.drain()
        #expect(h.press(.back) == "a3.")
    }

    /// A control mid-rewind answers, then the cut sentence is read again.
    @Test func whereMidRewindResumesTheCutSentence() {
        var h = Self.heard()
        h.press(.replay)
        h.finishCurrent()
        #expect(h.press(.where) == "Session 1, app: speaking.")
        h.drain()
        #expect(h.heard == ["a1.", "Session 1, app: speaking.", "a2.", "a3."])
    }

    /// Hush: back and replay read the reply and hush stays; held text stays held.
    @Test func underHushTheReplyIsReadAndHushStays() {
        var h = Self.heard()
        #expect(h.press(.hush) == "Quiet.")
        h.claude(Hook.display("B", "b1.\n", final: true, cwd: "/p/api"))
        h.drain()
        h.heard.removeAll()
        #expect(h.press(.replay) == "a1.")
        h.drain()
        #expect(h.heard == ["a1.", "a2.", "a3."])
        #expect(h.state.hushed && h.state.sessions["B"]!.pending.count == 1)
        #expect(h.press(.back) == "a3.")
        #expect(h.state.hushed)
    }

    /// Mute: back reads what was heard; the held queue stays held and plays once at unmute.
    @Test func underMuteTheHeldQueueStaysHeld() {
        var h = Self.playing(after: 1)
        #expect(h.press(.stop) == "Muted.")
        h.drain()
        #expect(h.press(.back) == "a1.")
        h.drain()
        #expect(h.heard == ["Muted.", "a1."])
        #expect(h.state.muted && h.state.sessions["A"]!.pending.count == 3)
        h.press(.stop)
        h.drain()
        #expect(Array(h.heard.dropFirst(3)) == ["Session 1, app.", "a2.", "a3.", "a4."])
    }

    /// A decision arriving mid-rewind sounds at once and is announced after it, as during live speech.
    @Test func aDecisionDuringARewindWaitsLikeLiveSpeech() {
        var h = Self.heard()
        h.press(.replay)
        let before = h.needsYou
        h.claude(Hook.question("A", cwd: "/p/app"))
        #expect(h.needsYou == before + 1)
        #expect(h.state.inFlight?.text == "a1.", "never cut")
        h.drain()
        #expect(h.heard.prefix(3) == ["a1.", "a2.", "a3."])
        #expect(h.heard.last?.hasPrefix("Question, session 1, app") == true)
    }

    /// Esc in that session ends the rewind; so does a failed re-read.
    @Test func escAndFailureEndTheRewind() {
        var h = Self.heard()
        h.press(.replay)
        h.claude(Hook.event("Interrupt", "A", ["source": "user"]))
        h.drain()
        #expect(h.heard.isEmpty)

        var f = Self.heard()
        f.press(.replay)
        f.send(.speech(.failed, utterance: f.state.inFlight!.id))
        f.drain()
        #expect(f.heard == ["Speech failed."])
    }

    /// SessionEnd mid-rewind: no crash; the session closes once nothing of it plays.
    @Test func sessionEndMidRewind() {
        var h = Self.heard()
        h.press(.replay)
        h.claude(Hook.event("SessionEnd", "A"))
        h.drain()
        #expect(h.heard.first == "a1." && h.heard.last == "Session 1 closed.")
        #expect(h.state.sessions["A"] == nil)
    }

    /// hush, stop, jump and decision end a rewind.
    @Test func controlsThatMoveOrStopTheVoiceEndTheRewind() {
        for v in [Verb.hush, .stop, .jump, .decision] {
            var h = Self.heard()
            h.press(.replay)
            let reply = h.press(v)
            h.drain()
            #expect(!h.heard.contains("a2."), "\(v)")
            #expect(h.heard.first == reply, "\(v)")
        }
    }

    /// Each `say` is its own reply.
    @Test func eachSayIsAReply() {
        var h = Harness.booted()
        h.send(.say("d", "d1. d2."))
        h.send(.say("d", "e1. e2."))
        h.drain()
        h.heard.removeAll()
        #expect(h.press(.replay) == "e1.")
    }

    /// A voice change waits for the voice; skip past the reply's end behind it still answers.
    @Test func skipPastTheEndBehindAStartupLine() {
        var h = Self.heard()
        h.press(.replay)
        h.finishCurrent()
        h.finishCurrent()
        h.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))
        h.press(.skip)
        #expect(h.state.replies.map(\.text) == ["End."] && h.state.lastReply == "End.")
        var l = Self.playing(after: 1)
        l.send(.boot(plan: VoiceResolver.plan(for: nil, voices: []), startTier: nil, speak: true))
        l.press(.skip)
        #expect(l.state.lastReply?.isEmpty == false)
    }

    /// The first sentence of a new reply plays while the stored reply is still the last turn's:
    /// back and replay act on the new reply, never the old one.
    @Test func backAndReplayDuringTheFirstSentenceOfANewReply() {
        func newReply() -> Harness {
            var h = Self.heard("x1. x2.\n")
            h.claude(Hook.event("UserPromptSubmit", "A"))
            h.claude(Hook.display("A", "y1. y2.\n", message: "m2", final: true, turn: "t2"))
            return h
        }
        var r = newReply()
        #expect(r.state.inFlight?.text == "y1.")
        #expect(r.press(.replay) == "y1.")
        r.drain()
        #expect(r.heard == ["y1.", "y2."])

        var b = newReply()
        #expect(b.press(.back) == "Nothing to repeat.")
        b.drain()
        #expect(b.heard == ["Nothing to repeat.", "Session 1, app.", "y1.", "y2."], "the name follows any control's answer")
    }

    /// Skip while a session's name line plays: the first sentence follows, not the name again.
    @Test func skipDuringTheNameLineGoesToTheFirstSentence() {
        var h = Self.heard()
        h.claude(Hook.display("B", "b1. b2.\n", final: true, cwd: "/p/api"))
        while h.state.inFlight == nil, h.fire(\.runsOut) {}
        h.heard.removeAll()
        #expect(h.state.inFlight?.text == "Session 2, api.")
        #expect(h.press(.skip) == "b1.")
        h.drain()
        #expect(h.heard == ["b1.", "b2."])
    }

    /// Re-reads never count as spoken live text.
    @Test func reReadsAreNotCountedAsSpoken() {
        var h = Self.heard()
        h.press(.replay)
        h.drain()
        #expect(h.state.sessions["A"]!.spoken == 3)
    }
}
