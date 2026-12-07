package main

import (
	"bufio"
	"errors"
	"fmt"
	"io"
	"time"
)

// calibrate asks for a call on each line in turn and records which modem
// rang. The running agent holds the modems, so it's stopped first and
// started again afterwards.
func calibrate(dataDir string, list func() []string, open openPort, lines int, out io.Writer) error {
	cfg, err := loadConfig(dataDir)
	if err != nil {
		return err
	}
	wasRunning := stopLaunchAgent()
	if wasRunning {
		fmt.Fprintln(out, "Stopped the running agent while calibrating.")
		defer func() {
			if err := startLaunchAgent(); err != nil {
				fmt.Fprintln(out, "Couldn't start the agent again:", err)
			} else {
				fmt.Fprintln(out, "Started the agent again.")
			}
		}()
	}

	paths := list()
	if len(paths) == 0 {
		return errors.New("no modems found: check they're plugged in")
	}
	if lines <= 0 {
		lines = min(2, len(paths))
	}
	if lines > len(paths) {
		return fmt.Errorf("asked for %d lines, but only %d modems are plugged in", lines, len(paths))
	}

	type ring struct{ id, path string }
	rings := make(chan ring, 16)
	for _, path := range paths {
		id := modemID(path)
		port, err := open(path)
		if err != nil {
			return fmt.Errorf("opening %s: %w", path, err)
		}
		defer port.Close()
		if _, err := io.WriteString(port, callerIDOn); err != nil {
			return fmt.Errorf("turning on caller ID on %s: %w", path, err)
		}
		go func() {
			scanner := bufio.NewScanner(port)
			scanner.Split(scanModemLines)
			for scanner.Scan() {
				if parseModemLine(scanner.Text()).kind == modemRing {
					rings <- ring{id: id, path: path}
				}
			}
		}()
	}

	assigned := map[string]int{}
	for line := 1; line <= lines; line++ {
		fmt.Fprintf(out, "Call line %d now and let it ring (Ctrl-C to stop)...\n", line)
		for {
			r := <-rings
			if _, done := assigned[r.id]; done {
				continue
			}
			assigned[r.id] = line
			fmt.Fprintf(out, "Line %d is %s (%s). You can hang up.\n", line, r.path, r.id)
			break
		}
		// Let the last rings of this call arrive before the next one
		time.Sleep(2 * time.Second)
	}
	cfg.Lines = assigned
	if err := saveConfig(dataDir, cfg); err != nil {
		return err
	}
	fmt.Fprintln(out, "Saved.")
	return nil
}
