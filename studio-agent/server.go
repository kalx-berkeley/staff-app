package main

import (
	"context"
	"crypto/tls"
	"encoding/json"
	"errors"
	"fmt"
	"log/slog"
	"net"
	"net/http"
	"net/url"
	"slices"
	"strconv"
	"sync"
	"time"

	"github.com/coder/websocket"
)

// The messages the agent sends. Every message is a JSON object with a
// "type"; pages ignore types and fields they don't know.
type helloMessage struct {
	Type         string `json:"type"` // "hello", sent once on connect
	AgentVersion string `json:"agent_version"`
	Protocol     string `json:"protocol"`
	Status       Status `json:"status"`
	// Every call from the last 15 minutes, oldest first
	Calls []Call `json:"calls"`
}

type callMessage struct {
	Type string `json:"type"` // "call": a call started or changed
	Call Call   `json:"call"`
}

type statusMessage struct {
	Type   string `json:"type"` // "status": a modem connected or disconnected
	Status Status `json:"status"`
}

// How many messages may wait for a page before it's disconnected as stuck
const clientQueue = 64

type client struct {
	send chan []byte
}

// hub sends every message to every connected page.
type hub struct {
	mu      sync.Mutex
	clients map[*client]struct{}
}

func newHub() *hub {
	return &hub{clients: map[*client]struct{}{}}
}

func (h *hub) broadcast(msg any) {
	data, err := json.Marshal(msg)
	if err != nil {
		slog.Error("encoding a message", "error", err)
		return
	}
	h.mu.Lock()
	defer h.mu.Unlock()
	for c := range h.clients {
		select {
		case c.send <- data:
		default:
			// A page that stopped reading
			delete(h.clients, c)
			close(c.send)
		}
	}
}

// join registers a page, queueing hello first. It's built while holding the
// hub's lock, so no change made after it can be missed; one made just
// before may arrive twice, which pages handle (they update calls by ID).
func (h *hub) join(hello func() any) (*client, error) {
	h.mu.Lock()
	defer h.mu.Unlock()
	data, err := json.Marshal(hello())
	if err != nil {
		return nil, err
	}
	c := &client{send: make(chan []byte, clientQueue)}
	c.send <- data
	h.clients[c] = struct{}{}
	return c, nil
}

func (h *hub) leave(c *client) {
	h.mu.Lock()
	defer h.mu.Unlock()
	if _, ok := h.clients[c]; ok {
		delete(h.clients, c)
		close(c.send)
	}
}

// agentServer is the HTTPS and WebSocket server on localhost.
type agentServer struct {
	hub            *hub
	allowedOrigins []string
	// In simulate mode: also any http://localhost or http://127.0.0.1 origin
	allowLocalOrigins bool
	hello             func() any
	// Set in simulate mode only
	simulator *simulator
}

func (s *agentServer) handler() http.Handler {
	mux := http.NewServeMux()
	// Opening https://localhost:8765/ in Safari checks the cert is trusted
	mux.HandleFunc("GET /{$}", func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/plain; charset=utf-8")
		fmt.Fprintf(w, "KALX Studio Agent %s is running.\n", Version)
	})
	mux.HandleFunc("GET /events", s.events)
	if s.simulator != nil {
		mux.HandleFunc("POST /simulate/call", s.simulateCall)
	}
	return mux
}

func (s *agentServer) originAllowed(origin string) bool {
	if slices.Contains(s.allowedOrigins, origin) {
		return true
	}
	if !s.allowLocalOrigins {
		return false
	}
	u, err := url.Parse(origin)
	return err == nil && u.Scheme == "http" && (u.Hostname() == "localhost" || u.Hostname() == "127.0.0.1")
}

// events is the WebSocket the DJ pages connect to. Only the staff site's
// origins may connect: any website open on the studio Mac could otherwise
// read callers' numbers.
func (s *agentServer) events(w http.ResponseWriter, r *http.Request) {
	if !s.originAllowed(r.Header.Get("Origin")) {
		http.Error(w, "origin not allowed", http.StatusForbidden)
		return
	}
	// The origin is checked above, against full origins (with scheme)
	conn, err := websocket.Accept(w, r, &websocket.AcceptOptions{InsecureSkipVerify: true})
	if err != nil {
		return
	}
	defer conn.CloseNow()
	c, err := s.hub.join(s.hello)
	if err != nil {
		conn.Close(websocket.StatusInternalError, "")
		return
	}
	defer s.hub.leave(c)
	// Pages never send anything; this handles pings and closing
	ctx := conn.CloseRead(r.Context())
	for {
		select {
		case <-ctx.Done():
			return
		case data, ok := <-c.send:
			if !ok {
				conn.Close(websocket.StatusPolicyViolation, "too slow")
				return
			}
			writeCtx, cancel := context.WithTimeout(ctx, 5*time.Second)
			err := conn.Write(writeCtx, websocket.MessageText, data)
			cancel()
			if err != nil {
				return
			}
		}
	}
}

func (s *agentServer) simulateCall(w http.ResponseWriter, r *http.Request) {
	// Browsers send an Origin; studio-agent fake-call doesn't
	if origin := r.Header.Get("Origin"); origin != "" && !s.originAllowed(origin) {
		http.Error(w, "origin not allowed", http.StatusForbidden)
		return
	}
	var req fakeCallRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}
	if err := s.simulator.call(req); err != nil {
		http.Error(w, err.Error(), http.StatusBadRequest)
		return
	}
	w.WriteHeader(http.StatusAccepted)
}

// listen serves on 127.0.0.1 and ::1 (Safari may resolve localhost to
// either), never on a network interface.
func (s *agentServer) listen(port int, certs *certSource) error {
	tlsConfig := &tls.Config{GetCertificate: certs.getCertificate, MinVersion: tls.VersionTLS12}
	srv := &http.Server{
		Handler:           s.handler(),
		TLSConfig:         tlsConfig,
		ReadHeaderTimeout: 10 * time.Second,
	}
	errs := make(chan error, 2)
	listening := 0
	for _, host := range []string{"127.0.0.1", "::1"} {
		ln, err := net.Listen("tcp", net.JoinHostPort(host, strconv.Itoa(port)))
		if err != nil {
			// A Mac always has 127.0.0.1; ::1 is a bonus
			if host == "127.0.0.1" {
				return err
			}
			slog.Warn("not listening on ::1", "error", err)
			continue
		}
		listening++
		slog.Info("listening", "address", ln.Addr().String())
		go func() { errs <- srv.Serve(tls.NewListener(ln, tlsConfig)) }()
	}
	err := <-errs
	if errors.Is(err, http.ErrServerClosed) {
		return nil
	}
	return err
}
