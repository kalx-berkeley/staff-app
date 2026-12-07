// Command studio-agent reads caller ID from the DJ studio's two phone line
// modems and sends each call to the Radio Pass Giveaway's DJ pages over a
// WebSocket on localhost. See docs/pass-giveaway/studio-agent.md.
package main

import (
	"bytes"
	"crypto/tls"
	"crypto/x509"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log/slog"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

const usage = `studio-agent: KALX studio caller ID for the DJ pages

Commands:
  install    --domain-suffix example.edu   set up the CA, keychain trust and LaunchAgent, and start it
  calibrate  [--lines 2]                   find out which modem is which phone line
  run        [--simulate]                  run in the foreground (the LaunchAgent runs this)
  fake-call  --line 1 --number 4155555555  play a call on an agent running with --simulate
  uninstall                                stop the agent and remove its LaunchAgent
  version                                  print the version

Every command takes --data-dir (default: ~/Library/Application Support/KALX Studio Agent).
`

// stringList is a repeatable string flag.
type stringList []string

func (s *stringList) String() string     { return strings.Join(*s, ",") }
func (s *stringList) Set(v string) error { *s = append(*s, v); return nil }

func main() {
	if len(os.Args) < 2 {
		fmt.Fprint(os.Stderr, usage)
		os.Exit(2)
	}
	var err error
	switch cmd, args := os.Args[1], os.Args[2:]; cmd {
	case "run":
		err = cmdRun(args)
	case "install":
		err = cmdInstall(args)
	case "uninstall":
		err = cmdUninstall(args)
	case "calibrate":
		err = cmdCalibrate(args)
	case "fake-call":
		err = cmdFakeCall(args)
	case "version", "--version":
		fmt.Printf("studio-agent %s (protocol %s)\n", Version, ProtocolVersion)
	case "help", "-h", "--help":
		fmt.Print(usage)
	default:
		fmt.Fprintf(os.Stderr, "unknown command %q\n\n%s", cmd, usage)
		os.Exit(2)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "studio-agent:", err)
		os.Exit(1)
	}
}

func dataDirFlag(fs *flag.FlagSet) *string {
	dir, err := defaultDataDir()
	if err != nil {
		dir = ""
	}
	return fs.String("data-dir", dir, "folder for the config, CA and cert")
}

func cmdRun(args []string) error {
	fs := flag.NewFlagSet("run", flag.ExitOnError)
	dataDir := dataDirFlag(fs)
	simulate := fs.Bool("simulate", false, "use two simulated modems instead of real ones (see fake-call)")
	devices := fs.String("devices", defaultDevicePattern, "glob for the modems' serial ports")
	var extraOrigins stringList
	fs.Var(&extraOrigins, "allow-origin", "another origin allowed to connect (repeatable)")
	fs.Parse(args)

	cfg, err := loadConfig(*dataDir)
	if err != nil {
		return err
	}
	origins := append(append([]string{}, cfg.AllowedOrigins...), extraOrigins...)
	if len(origins) == 0 && !*simulate {
		return errors.New("no allowed origins: run `studio-agent install --domain-suffix ...` first")
	}

	ca, created, err := loadOrCreateCA(*dataDir, time.Now())
	if err != nil {
		return fmt.Errorf("loading the CA: %w", err)
	}
	if created {
		slog.Warn("created a new CA, which Safari won't trust until `studio-agent install` adds it to the keychain")
	}
	certs, err := newCertSource(*dataDir, ca, time.Now())
	if err != nil {
		return fmt.Errorf("loading the localhost cert: %w", err)
	}

	h := newHub()
	tracker := newCallTracker(cfg.lineOf, func(c Call) {
		slog.Info("call", "id", c.ID, "line", lineLabel(c.Line), "rings", c.Rings,
			"number_status", c.NumberStatus, "ended", c.EndedAt != nil)
		h.broadcast(callMessage{Type: "call", Call: c})
	})
	modems := &modemManager{
		byPath:   map[string]*modemState{},
		cfg:      cfg,
		tracker:  tracker,
		list:     listSerialPorts(*devices),
		open:     openSerialPort,
		identify: modemID,
		onStatus: func(s Status) { h.broadcast(statusMessage{Type: "status", Status: s}) },
	}
	var sim *simulator
	if *simulate {
		sim = newSimulator()
		sim.configure(cfg, modems)
		slog.Info("simulating two modems; use `studio-agent fake-call` to call them")
	}

	stop := make(chan struct{})
	go modems.run(stop)
	go certs.renewLoop(stop)
	go func() {
		ticker := time.NewTicker(500 * time.Millisecond)
		defer ticker.Stop()
		for now := range ticker.C {
			tracker.tick(now)
		}
	}()

	srv := &agentServer{
		hub:            h,
		allowedOrigins: origins,
		// The Vite dev server and the Staff Guide's capture tool, on any port
		allowLocalOrigins: *simulate,
		simulator:         sim,
		hello: func() any {
			return helloMessage{
				Type:         "hello",
				AgentVersion: Version,
				Protocol:     ProtocolVersion,
				Status:       modems.status(),
				Calls:        tracker.recent(),
			}
		},
	}
	slog.Info("studio agent starting", "version", Version, "origins", origins)
	return srv.listen(cfg.Port, certs)
}

func lineLabel(line *int) string {
	if line == nil {
		return "?"
	}
	return strconv.Itoa(*line)
}

func cmdInstall(args []string) error {
	fs := flag.NewFlagSet("install", flag.ExitOnError)
	dataDir := dataDirFlag(fs)
	domainSuffix := fs.String("domain-suffix", "", "the staff site's domain suffix: allows https://staff.<suffix> and https://staff.stage.<suffix>")
	port := fs.Int("port", 0, "port to listen on (default 8765, or the one already configured)")
	trust := fs.Bool("trust-ca", false, "add the CA to the keychain again, even if it isn't new")
	fs.Parse(args)
	if err := requireMacOS("install"); err != nil {
		return err
	}

	cfg, err := loadConfig(*dataDir)
	if err != nil {
		return err
	}
	if *domainSuffix != "" {
		cfg.AllowedOrigins = stagingAndProductionOrigins(strings.Trim(*domainSuffix, "."))
	}
	if len(cfg.AllowedOrigins) == 0 {
		return errors.New("--domain-suffix is required the first time")
	}
	if *port != 0 {
		cfg.Port = *port
	}
	if err := saveConfig(*dataDir, cfg); err != nil {
		return err
	}

	ca, created, err := loadOrCreateCA(*dataDir, time.Now())
	if err != nil {
		return err
	}
	if created || *trust {
		fmt.Println("Adding the agent's CA to your login keychain. macOS will ask for your password.")
		keychain := filepath.Join(os.Getenv("HOME"), "Library", "Keychains", "login.keychain-db")
		cmd := exec.Command("security", "add-trusted-cert", "-r", "trustRoot", "-k", keychain,
			filepath.Join(*dataDir, caCertFile))
		cmd.Stdout, cmd.Stderr = os.Stdout, os.Stderr
		if err := cmd.Run(); err != nil {
			return fmt.Errorf("trusting the CA: %w", err)
		}
	} else {
		fmt.Println("Keeping the existing CA, already trusted in the keychain.")
	}
	if _, err := loadOrIssueLeaf(*dataDir, ca, time.Now()); err != nil {
		return err
	}

	exe, err := os.Executable()
	if err != nil {
		return err
	}
	if exe, err = filepath.EvalSymlinks(exe); err != nil {
		return err
	}
	stopLaunchAgent()
	plistPath, err := writeLaunchAgent(exe)
	if err != nil {
		return err
	}
	if err := startLaunchAgent(); err != nil {
		return err
	}
	logFile, _ := logPath()
	fmt.Printf(`Installed studio-agent %s and started it (%s).
Its log is %s.

Next:
  1. Open https://localhost:%d/ in Safari. It should say the agent is running, with no certificate warning.
  2. If the modems haven't been calibrated, run: %q calibrate
`, Version, plistPath, logFile, cfg.Port, exe)
	return nil
}

func cmdUninstall(args []string) error {
	fs := flag.NewFlagSet("uninstall", flag.ExitOnError)
	fs.Parse(args)
	if err := requireMacOS("uninstall"); err != nil {
		return err
	}
	stopLaunchAgent()
	path, err := launchAgentPlist()
	if err != nil {
		return err
	}
	if err := os.Remove(path); err != nil && !errors.Is(err, os.ErrNotExist) {
		return err
	}
	fmt.Println("Stopped the agent and removed its LaunchAgent. Its data folder and the CA in the keychain are kept.")
	return nil
}

func cmdCalibrate(args []string) error {
	fs := flag.NewFlagSet("calibrate", flag.ExitOnError)
	dataDir := dataDirFlag(fs)
	devices := fs.String("devices", defaultDevicePattern, "glob for the modems' serial ports")
	lines := fs.Int("lines", 0, "how many phone lines to calibrate (default: 2, or 1 if only one modem is plugged in)")
	fs.Parse(args)
	return calibrate(*dataDir, listSerialPorts(*devices), openSerialPort, *lines, os.Stdout)
}

func cmdFakeCall(args []string) error {
	fs := flag.NewFlagSet("fake-call", flag.ExitOnError)
	dataDir := dataDirFlag(fs)
	line := fs.Int("line", 1, "the phone line (1 or 2)")
	number := fs.String("number", "", `caller ID number, or "P" (private) or "O" (unavailable); leave out for none`)
	name := fs.String("name", "", "caller ID name")
	rings := fs.Int("rings", 3, "how many times it rings")
	fs.Parse(args)

	cfg, err := loadConfig(*dataDir)
	if err != nil {
		return err
	}
	caPEM, err := os.ReadFile(filepath.Join(*dataDir, caCertFile))
	if err != nil {
		return fmt.Errorf("reading the CA (is the agent running with --simulate?): %w", err)
	}
	pool := x509.NewCertPool()
	pool.AppendCertsFromPEM(caPEM)
	client := &http.Client{
		Timeout:   5 * time.Second,
		Transport: &http.Transport{TLSClientConfig: &tls.Config{RootCAs: pool}},
	}
	body, _ := json.Marshal(fakeCallRequest{Line: *line, Number: *number, Name: *name, Rings: *rings})
	resp, err := client.Post(fmt.Sprintf("https://localhost:%d/simulate/call", cfg.Port),
		"application/json", bytes.NewReader(body))
	if err != nil {
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusAccepted {
		var msg bytes.Buffer
		msg.ReadFrom(resp.Body)
		if resp.StatusCode == http.StatusNotFound {
			return errors.New("the agent isn't running with --simulate")
		}
		return fmt.Errorf("%s: %s", resp.Status, strings.TrimSpace(msg.String()))
	}
	return nil
}
