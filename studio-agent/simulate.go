package main

import (
	"fmt"
	"io"
	"strings"
	"sync"
	"time"
)

// Simulated calls follow a real line's timing: caller ID arrives between the
// first and second rings, and the phone rings every 6 seconds.
const (
	simCallerIDDelay = 1500 * time.Millisecond
	simRingEvery     = 6 * time.Second
	simLines         = 2
)

// fakeCallRequest is the body of POST /simulate/call.
type fakeCallRequest struct {
	Line int `json:"line"`
	// Digits, or "P" (private) or "O" (unavailable); empty for no caller ID
	Number string `json:"number"`
	Name   string `json:"name"`
	// How many times it rings before stopping (default 3)
	Rings int `json:"rings"`
}

// fakeModem is a simulated modem: the agent reads what a call writes into
// it, and what the agent writes (AT+VCID=1) is discarded.
type fakeModem struct {
	r *io.PipeReader
	w *io.PipeWriter
	// Serializes writes from overlapping simulated calls
	mu sync.Mutex
}

func newFakeModem() *fakeModem {
	r, w := io.Pipe()
	return &fakeModem{r: r, w: w}
}

func (f *fakeModem) Read(p []byte) (int, error)  { return f.r.Read(p) }
func (f *fakeModem) Write(p []byte) (int, error) { return len(p), nil }
func (f *fakeModem) Close() error                { return nil }

func (f *fakeModem) say(lines ...string) {
	f.mu.Lock()
	defer f.mu.Unlock()
	for _, line := range lines {
		// Never closed, so this only fails if nothing reads it
		_, _ = io.WriteString(f.w, line+"\r\n")
	}
}

// simulator stands in for two calibrated modems, for development, tests
// and recording the KALX Staff Guide.
type simulator struct {
	modems map[string]*fakeModem
}

func newSimulator() *simulator {
	s := &simulator{modems: map[string]*fakeModem{}}
	for line := 1; line <= simLines; line++ {
		s.modems[simPath(line)] = newFakeModem()
	}
	return s
}

func simPath(line int) string { return fmt.Sprintf("simulated-line-%d", line) }
func simID(line int) string   { return fmt.Sprintf("sim:%d", line) }

// configure points the config and modem manager at the simulated modems.
func (s *simulator) configure(cfg *Config, m *modemManager) {
	for line := 1; line <= simLines; line++ {
		cfg.Lines[simID(line)] = line
	}
	m.list = func() []string {
		paths := make([]string, 0, simLines)
		for line := 1; line <= simLines; line++ {
			paths = append(paths, simPath(line))
		}
		return paths
	}
	m.open = func(path string) (io.ReadWriteCloser, error) {
		if f, ok := s.modems[path]; ok {
			return f, nil
		}
		return nil, fmt.Errorf("no simulated modem %s", path)
	}
	m.identify = func(path string) string {
		var line int
		fmt.Sscanf(path, "simulated-line-%d", &line)
		return simID(line)
	}
}

// call plays a call on a simulated line, in the background.
func (s *simulator) call(req fakeCallRequest) error {
	modem, ok := s.modems[simPath(req.Line)]
	if !ok {
		return fmt.Errorf("line must be 1 to %d", simLines)
	}
	rings := req.Rings
	if rings <= 0 {
		rings = 3
	}
	go func() {
		modem.say("RING")
		if req.Number != "" {
			time.Sleep(simCallerIDDelay)
			now := time.Now()
			block := []string{
				"DATE = " + now.Format("0102"),
				"TIME = " + now.Format("1504"),
				"NMBR = " + strings.TrimSpace(req.Number),
			}
			if req.Name != "" {
				block = append(block, "NAME = "+req.Name)
			}
			modem.say(block...)
		}
		for i := 1; i < rings; i++ {
			time.Sleep(simRingEvery)
			modem.say("RING")
		}
	}()
	return nil
}
