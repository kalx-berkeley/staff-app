package main

import (
	"testing"
	"time"
)

type changeLog struct{ calls []Call }

func (l *changeLog) add(c Call) { l.calls = append(l.calls, c) }
func (l *changeLog) last() Call { return l.calls[len(l.calls)-1] }

func newTestTracker() (*callTracker, *changeLog) {
	log := &changeLog{}
	cfg := &Config{Lines: map[string]int{"usb:A": 1, "usb:B": 2}}
	return newCallTracker(cfg.lineOf, log.add), log
}

var t0 = time.Date(2026, 12, 7, 6, 47, 0, 0, time.UTC)

func TestCallLifecycle(t *testing.T) {
	tr, log := newTestTracker()
	tr.handle("usb:A", modemEvent{kind: modemRing}, t0)
	first := log.last()
	if first.Line == nil || *first.Line != 1 || first.NumberStatus != numberPending || first.Rings != 1 {
		t.Fatalf("first ring: %+v", first)
	}

	tr.handle("usb:A", modemEvent{kind: modemNumber, number: "4155555555", numberStatus: numberKnown}, t0.Add(1500*time.Millisecond))
	tr.handle("usb:A", modemEvent{kind: modemName, name: "SMITH JOHN"}, t0.Add(1600*time.Millisecond))
	tr.handle("usb:A", modemEvent{kind: modemRing}, t0.Add(6*time.Second))
	c := log.last()
	if c.ID != first.ID || c.Number != "4155555555" || c.Name != "SMITH JOHN" || c.Rings != 2 || c.EndedAt != nil {
		t.Fatalf("after caller ID: %+v", c)
	}

	// Still ringing 7 seconds after the last ring
	tr.tick(t0.Add(13 * time.Second))
	if log.last().EndedAt != nil {
		t.Fatal("ended too soon")
	}
	tr.tick(t0.Add(14 * time.Second))
	ended := log.last()
	if ended.EndedAt == nil || !ended.EndedAt.Equal(t0.Add(6*time.Second)) {
		t.Fatalf("not ended at the last ring: %+v", ended)
	}

	// A new ring is a new call
	tr.handle("usb:A", modemEvent{kind: modemRing}, t0.Add(20*time.Second))
	if log.last().ID == first.ID {
		t.Fatal("reused the ended call")
	}
	if got := len(tr.recent()); got != 2 {
		t.Fatalf("recent() has %d calls, want 2", got)
	}
}

func TestCallsOnBothLinesAndUncalibrated(t *testing.T) {
	tr, log := newTestTracker()
	tr.handle("usb:A", modemEvent{kind: modemRing}, t0)
	tr.handle("usb:B", modemEvent{kind: modemRing}, t0.Add(time.Second))
	tr.handle("path:/dev/cu.usbmodem3", modemEvent{kind: modemRing}, t0.Add(2*time.Second))
	if len(log.calls) != 3 || log.calls[0].ID == log.calls[1].ID {
		t.Fatalf("want three separate calls: %+v", log.calls)
	}
	if *log.calls[1].Line != 2 || log.calls[2].Line != nil {
		t.Fatalf("wrong lines: %+v", log.calls)
	}
}

func TestEndedWithoutCallerID(t *testing.T) {
	tr, log := newTestTracker()
	tr.handle("usb:A", modemEvent{kind: modemRing}, t0)
	tr.tick(t0.Add(9 * time.Second))
	if got := log.last().NumberStatus; got != numberNone {
		t.Fatalf("number status %q, want %q", got, numberNone)
	}
}

func TestCallerIDWithoutRingStartsACall(t *testing.T) {
	tr, log := newTestTracker()
	tr.handle("usb:B", modemEvent{kind: modemNumber, numberStatus: numberPrivate}, t0)
	if c := log.last(); c.Rings != 0 || c.NumberStatus != numberPrivate {
		t.Fatalf("got %+v", c)
	}
}

func TestOldCallsAreForgotten(t *testing.T) {
	tr, _ := newTestTracker()
	tr.handle("usb:A", modemEvent{kind: modemRing}, t0)
	tr.tick(t0.Add(10 * time.Second))
	tr.tick(t0.Add(recentCallsKept - time.Second))
	if len(tr.recent()) != 1 {
		t.Fatal("forgot a call too soon")
	}
	tr.tick(t0.Add(recentCallsKept + 10*time.Second))
	if len(tr.recent()) != 0 {
		t.Fatal("kept a call more than 15 minutes after it ended")
	}
}

func TestIgnoredLinesDontStartCalls(t *testing.T) {
	tr, log := newTestTracker()
	tr.handle("usb:A", modemEvent{kind: modemIgnored}, t0)
	if len(log.calls) != 0 || len(tr.recent()) != 0 {
		t.Fatal("an ignored line started a call")
	}
}
