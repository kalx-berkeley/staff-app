package main

import (
	"crypto/rand"
	"encoding/hex"
	"sort"
	"sync"
	"time"
)

// What's known about a call's number (Call.NumberStatus).
const (
	// Ringing, and caller ID hasn't arrived yet
	numberPending = "pending"
	numberKnown   = "known"
	numberPrivate = "private"
	// Out of area, or the modem didn't say
	numberUnavailable = "unavailable"
	// The call ended without any caller ID
	numberNone = "none"
)

const (
	// A ringing phone rings about every 6 seconds. With no ring (or caller
	// ID) for this long, the call has stopped ringing: answered or hung up,
	// which the modem can't tell apart.
	callEndAfter = 8 * time.Second
	// How long ended calls are kept and sent to pages that connect.
	recentCallsKept = 15 * time.Minute
)

// Call is one incoming call on one line, as sent to the DJ pages.
type Call struct {
	ID string `json:"id"`
	// The phone line, or null when the modem hasn't been calibrated
	Line      *int       `json:"line"`
	StartedAt time.Time  `json:"started_at"`
	EndedAt   *time.Time `json:"ended_at"`
	Rings     int        `json:"rings"`
	// Digits only, as the modem sent them; empty unless NumberStatus is "known"
	Number       string `json:"number"`
	NumberStatus string `json:"number_status"`
	// The caller ID name, when the phone line sends one
	Name string `json:"name"`

	modemID      string
	lastActivity time.Time
}

// callTracker turns modem events into calls. Each modem has at most one
// call in progress.
type callTracker struct {
	mu sync.Mutex
	// Every call still kept, in progress or ended
	calls []*Call
	// The call in progress on each modem
	active map[string]*Call
	// The calibrated line of a modem, or nil
	lineOf func(modemID string) *int
	// Called, outside the lock, with a copy of every call that changed
	onChange func(Call)
}

func newCallTracker(lineOf func(string) *int, onChange func(Call)) *callTracker {
	return &callTracker{active: map[string]*Call{}, lineOf: lineOf, onChange: onChange}
}

// handle applies one modem event that arrived at now.
func (t *callTracker) handle(modemID string, ev modemEvent, now time.Time) {
	if ev.kind == modemIgnored {
		return
	}
	t.mu.Lock()
	c := t.active[modemID]
	if c == nil {
		c = &Call{
			ID:           newCallID(),
			Line:         t.lineOf(modemID),
			StartedAt:    now,
			NumberStatus: numberPending,
			modemID:      modemID,
		}
		t.active[modemID] = c
		t.calls = append(t.calls, c)
	}
	c.lastActivity = now
	switch ev.kind {
	case modemRing:
		c.Rings++
	case modemNumber:
		c.Number = ev.number
		c.NumberStatus = ev.numberStatus
	case modemName:
		c.Name = ev.name
	}
	changed := *c
	t.mu.Unlock()
	t.onChange(changed)
}

// tick ends calls that have stopped ringing and forgets old ones. Run it
// about every half second.
func (t *callTracker) tick(now time.Time) {
	t.mu.Lock()
	var ended []Call
	for id, c := range t.active {
		if now.Sub(c.lastActivity) < callEndAfter {
			continue
		}
		end := c.lastActivity
		c.EndedAt = &end
		if c.NumberStatus == numberPending {
			c.NumberStatus = numberNone
		}
		delete(t.active, id)
		ended = append(ended, *c)
	}
	kept := t.calls[:0]
	for _, c := range t.calls {
		if c.EndedAt == nil || now.Sub(*c.EndedAt) < recentCallsKept {
			kept = append(kept, c)
		}
	}
	for i := len(kept); i < len(t.calls); i++ {
		t.calls[i] = nil
	}
	t.calls = kept
	t.mu.Unlock()
	sort.Slice(ended, func(i, j int) bool { return ended[i].StartedAt.Before(ended[j].StartedAt) })
	for _, c := range ended {
		t.onChange(c)
	}
}

// recent returns copies of every kept call, oldest first.
func (t *callTracker) recent() []Call {
	t.mu.Lock()
	defer t.mu.Unlock()
	out := make([]Call, 0, len(t.calls))
	for _, c := range t.calls {
		out = append(out, *c)
	}
	return out
}

func newCallID() string {
	b := make([]byte, 8)
	if _, err := rand.Read(b); err != nil {
		panic(err)
	}
	return hex.EncodeToString(b)
}
