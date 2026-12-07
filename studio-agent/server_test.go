package main

import (
	"context"
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"

	"github.com/coder/websocket"
)

const testOrigin = "https://staff.example.edu"

// startSimulatedAgent runs everything but the TLS listener, with simulated
// modems, behind a plain httptest server.
func startSimulatedAgent(t *testing.T) (*httptest.Server, *simulator) {
	t.Helper()
	cfg := &Config{Lines: map[string]int{}}
	h := newHub()
	tracker := newCallTracker(cfg.lineOf, func(c Call) { h.broadcast(callMessage{Type: "call", Call: c}) })
	modems := &modemManager{
		byPath:   map[string]*modemState{},
		cfg:      cfg,
		tracker:  tracker,
		onStatus: func(s Status) { h.broadcast(statusMessage{Type: "status", Status: s}) },
	}
	sim := newSimulator()
	sim.configure(cfg, modems)
	stop := make(chan struct{})
	t.Cleanup(func() { close(stop) })
	go modems.run(stop)
	srv := &agentServer{
		hub:            h,
		allowedOrigins: []string{testOrigin},
		simulator:      sim,
		hello: func() any {
			return helloMessage{Type: "hello", AgentVersion: Version, Protocol: ProtocolVersion,
				Status: modems.status(), Calls: tracker.recent()}
		},
	}
	ts := httptest.NewServer(srv.handler())
	t.Cleanup(ts.Close)
	return ts, sim
}

func dial(t *testing.T, ts *httptest.Server, origin string) (*websocket.Conn, *http.Response, error) {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	header := http.Header{}
	if origin != "" {
		header.Set("Origin", origin)
	}
	return websocket.Dial(ctx, "ws"+strings.TrimPrefix(ts.URL, "http")+"/events",
		&websocket.DialOptions{HTTPHeader: header})
}

func readMessage(t *testing.T, conn *websocket.Conn) map[string]any {
	t.Helper()
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	_, data, err := conn.Read(ctx)
	if err != nil {
		t.Fatal(err)
	}
	var msg map[string]any
	if err := json.Unmarshal(data, &msg); err != nil {
		t.Fatal(err)
	}
	return msg
}

func TestOtherOriginsAreRefused(t *testing.T) {
	ts, _ := startSimulatedAgent(t)
	for _, origin := range []string{"", "https://evil.example.com", "http://staff.example.edu"} {
		_, resp, err := dial(t, ts, origin)
		if err == nil || resp == nil || resp.StatusCode != http.StatusForbidden {
			t.Errorf("origin %q: want 403, got %v", origin, err)
		}
	}
}

func TestLocalOriginsOnlyInSimulateMode(t *testing.T) {
	s := &agentServer{allowedOrigins: []string{testOrigin}}
	if s.originAllowed("http://localhost:3000") {
		t.Error("allowed a local origin outside simulate mode")
	}
	s.allowLocalOrigins = true
	for _, origin := range []string{"http://localhost:3000", "http://127.0.0.1:4321", testOrigin} {
		if !s.originAllowed(origin) {
			t.Errorf("refused %s in simulate mode", origin)
		}
	}
	for _, origin := range []string{"https://localhost.evil.com", "http://192.168.1.5:3000", "null"} {
		if s.originAllowed(origin) {
			t.Errorf("allowed %s in simulate mode", origin)
		}
	}
}

func TestSimulatedCallReachesThePage(t *testing.T) {
	ts, sim := startSimulatedAgent(t)
	conn, _, err := dial(t, ts, testOrigin)
	if err != nil {
		t.Fatal(err)
	}
	defer conn.CloseNow()

	hello := readMessage(t, conn)
	if hello["type"] != "hello" || hello["protocol"] != ProtocolVersion || hello["agent_version"] != Version {
		t.Fatalf("hello: %v", hello)
	}

	if err := sim.call(fakeCallRequest{Line: 2, Number: "4155555555", Name: "SMITH JOHN", Rings: 1}); err != nil {
		t.Fatal(err)
	}
	// Status messages may arrive first, as the simulated modems connect
	var calls []map[string]any
	for len(calls) == 0 || calls[len(calls)-1]["number"] != "4155555555" || calls[len(calls)-1]["name"] != "SMITH JOHN" {
		msg := readMessage(t, conn)
		if msg["type"] == "call" {
			calls = append(calls, msg["call"].(map[string]any))
		}
	}
	first, last := calls[0], calls[len(calls)-1]
	if first["number_status"] != numberPending || first["line"] != float64(2) {
		t.Errorf("first message for the call: %v", first)
	}
	if last["id"] != first["id"] || last["number_status"] != numberKnown {
		t.Errorf("caller ID message: %v", last)
	}

	// A page that connects later gets the call in its hello
	late, _, err := dial(t, ts, testOrigin)
	if err != nil {
		t.Fatal(err)
	}
	defer late.CloseNow()
	recent := readMessage(t, late)["calls"].([]any)
	if len(recent) != 1 || recent[0].(map[string]any)["id"] != first["id"] {
		t.Errorf("hello calls: %v", recent)
	}
}

func TestSimulateEndpointRejectsBadLines(t *testing.T) {
	ts, _ := startSimulatedAgent(t)
	resp, err := http.Post(ts.URL+"/simulate/call", "application/json", strings.NewReader(`{"line": 3}`))
	if err != nil {
		t.Fatal(err)
	}
	resp.Body.Close()
	if resp.StatusCode != http.StatusBadRequest {
		t.Errorf("got %d, want 400", resp.StatusCode)
	}
}
