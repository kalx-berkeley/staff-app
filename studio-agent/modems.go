package main

import (
	"bufio"
	"bytes"
	"io"
	"log/slog"
	"path/filepath"
	"sort"
	"sync"
	"time"

	"go.bug.st/serial"
)

const (
	// The macOS name of a USB modem's serial port
	defaultDevicePattern = "/dev/cu.usbmodem*"
	baudRate             = 115200
	// Turns on caller ID. A modem forgets it after a power cycle or a USB
	// replug, so it's sent every time a port is opened.
	callerIDOn = "AT+VCID=1\r"
	// How often to look for modems that appeared or came back
	scanEvery = 3 * time.Second
)

// ModemStatus is one modem as sent to the DJ pages.
type ModemStatus struct {
	ID     string `json:"id"`
	Device string `json:"device"`
	// The calibrated phone line, or null
	Line      *int `json:"line"`
	Connected bool `json:"connected"`
}

// Status is every modem the agent knows: each one it has seen since it
// started, plus each calibrated one, connected or not.
type Status struct {
	Modems []ModemStatus `json:"modems"`
}

// openPort opens a modem's serial port.
type openPort func(path string) (io.ReadWriteCloser, error)

func openSerialPort(path string) (io.ReadWriteCloser, error) {
	return serial.Open(path, &serial.Mode{BaudRate: baudRate})
}

func listSerialPorts(pattern string) func() []string {
	return func() []string {
		paths, _ := filepath.Glob(pattern)
		return paths
	}
}

type modemState struct {
	id        string
	path      string
	connected bool
	// A goroutine has the port open, or is opening it
	running bool
}

// modemManager keeps every modem's port open, reopening it after a
// disconnect, and passes what the modems say to the call tracker.
type modemManager struct {
	mu       sync.Mutex
	byPath   map[string]*modemState
	cfg      *Config
	tracker  *callTracker
	list     func() []string
	open     openPort
	identify func(path string) string
	onStatus func(Status)
}

func (m *modemManager) run(stop <-chan struct{}) {
	m.scan()
	ticker := time.NewTicker(scanEvery)
	defer ticker.Stop()
	for {
		select {
		case <-stop:
			return
		case <-ticker.C:
			m.scan()
		}
	}
}

func (m *modemManager) scan() {
	for _, path := range m.list() {
		m.mu.Lock()
		st := m.byPath[path]
		if st == nil {
			st = &modemState{path: path}
			m.byPath[path] = st
		}
		if st.running {
			m.mu.Unlock()
			continue
		}
		st.running = true
		m.mu.Unlock()
		go m.serve(st)
	}
}

// serve keeps one port open until it fails, then marks the modem
// disconnected so the next scan tries again.
func (m *modemManager) serve(st *modemState) {
	defer func() {
		m.mu.Lock()
		st.running = false
		m.mu.Unlock()
		m.setConnected(st, false)
	}()
	// Identified on every open: a different modem may be on this path now
	id := m.identify(st.path)
	m.mu.Lock()
	st.id = id
	m.mu.Unlock()

	port, err := m.open(st.path)
	if err != nil {
		slog.Warn("opening modem", "device", st.path, "error", err)
		return
	}
	defer port.Close()
	if _, err := io.WriteString(port, callerIDOn); err != nil {
		slog.Warn("turning on caller ID", "device", st.path, "error", err)
		return
	}
	slog.Info("modem connected", "device", st.path, "id", id)
	m.setConnected(st, true)

	scanner := bufio.NewScanner(port)
	scanner.Split(scanModemLines)
	for scanner.Scan() {
		m.tracker.handle(id, parseModemLine(scanner.Text()), time.Now())
	}
	slog.Warn("modem disconnected", "device", st.path, "error", scanner.Err())
}

func (m *modemManager) setConnected(st *modemState, connected bool) {
	m.mu.Lock()
	changed := st.connected != connected
	st.connected = connected
	m.mu.Unlock()
	if changed {
		m.onStatus(m.status())
	}
}

func (m *modemManager) status() Status {
	m.mu.Lock()
	defer m.mu.Unlock()
	seen := map[string]bool{}
	modems := []ModemStatus{}
	for _, st := range m.byPath {
		if st.id == "" || seen[st.id] {
			continue
		}
		seen[st.id] = true
		modems = append(modems, ModemStatus{
			ID: st.id, Device: st.path, Line: m.cfg.lineOf(st.id), Connected: st.connected,
		})
	}
	// Calibrated modems that haven't appeared count as disconnected
	for id := range m.cfg.Lines {
		if !seen[id] {
			modems = append(modems, ModemStatus{ID: id, Line: m.cfg.lineOf(id)})
		}
	}
	sort.Slice(modems, func(i, j int) bool {
		li, lj := modems[i].Line, modems[j].Line
		if (li == nil) != (lj == nil) {
			return li != nil
		}
		if li != nil && *li != *lj {
			return *li < *lj
		}
		return modems[i].ID < modems[j].ID
	})
	return Status{Modems: modems}
}

// scanModemLines splits modem output on CR, LF or CRLF.
func scanModemLines(data []byte, atEOF bool) (advance int, token []byte, err error) {
	if i := bytes.IndexAny(data, "\r\n"); i >= 0 {
		return i + 1, data[:i], nil
	}
	if atEOF && len(data) > 0 {
		return len(data), data, nil
	}
	return 0, nil, nil
}
