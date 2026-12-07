package main

import (
	"errors"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"text/template"
)

// The LaunchAgent's label. It runs while a user is logged in, as that user.
const launchLabel = "edu.berkeley.kalx.studio-agent"

func launchAgentPlist() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, "Library", "LaunchAgents", launchLabel+".plist"), nil
}

func logPath() (string, error) {
	home, err := os.UserHomeDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(home, "Library", "Logs", "KALX Studio Agent.log"), nil
}

var plistTemplate = template.Must(template.New("plist").Parse(`<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>{{.Label}}</string>
	<key>ProgramArguments</key>
	<array>
		<string>{{.Executable}}</string>
		<string>run</string>
	</array>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<true/>
	<key>StandardOutPath</key>
	<string>{{.Log}}</string>
	<key>StandardErrorPath</key>
	<string>{{.Log}}</string>
</dict>
</plist>
`))

func writeLaunchAgent(executable string) (string, error) {
	path, err := launchAgentPlist()
	if err != nil {
		return "", err
	}
	logFile, err := logPath()
	if err != nil {
		return "", err
	}
	if err := os.MkdirAll(filepath.Dir(path), 0o755); err != nil {
		return "", err
	}
	f, err := os.Create(path)
	if err != nil {
		return "", err
	}
	defer f.Close()
	err = plistTemplate.Execute(f, map[string]string{
		"Label": launchLabel, "Executable": executable, "Log": logFile,
	})
	return path, err
}

func launchDomain() string {
	return "gui/" + strconv.Itoa(os.Getuid())
}

// stopLaunchAgent stops the agent, if it's running, so another command can
// open the modems. It says whether it was running.
func stopLaunchAgent() bool {
	if runtime.GOOS != "darwin" {
		return false
	}
	return exec.Command("launchctl", "bootout", launchDomain()+"/"+launchLabel).Run() == nil
}

// startLaunchAgent starts the installed agent.
func startLaunchAgent() error {
	path, err := launchAgentPlist()
	if err != nil {
		return err
	}
	if _, err := os.Stat(path); err != nil {
		return fmt.Errorf("the agent isn't installed (%s): %w", path, err)
	}
	out, err := exec.Command("launchctl", "bootstrap", launchDomain(), path).CombinedOutput()
	if err != nil {
		return fmt.Errorf("launchctl bootstrap: %w: %s", err, out)
	}
	return nil
}

func requireMacOS(command string) error {
	if runtime.GOOS != "darwin" {
		return errors.New(command + " only works on macOS")
	}
	return nil
}
