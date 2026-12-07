package main

import (
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"path/filepath"
	"sort"
)

const (
	defaultPort = 8765
	configFile  = "config.json"
	// The folder under the user's config folder (~/Library/Application
	// Support on macOS) that holds the config, the CA and the cert.
	dataDirName = "KALX Studio Agent"
)

// Config is the agent's config.json.
type Config struct {
	Port int `json:"port"`
	// The staff site origins allowed to connect, such as
	// "https://staff.example.edu"
	AllowedOrigins []string `json:"allowed_origins"`
	// The phone line of each modem, by modem ID (see modemID), set by
	// `studio-agent calibrate`
	Lines map[string]int `json:"lines"`
}

func defaultDataDir() (string, error) {
	base, err := os.UserConfigDir()
	if err != nil {
		return "", err
	}
	return filepath.Join(base, dataDirName), nil
}

// loadConfig reads config.json from dir, or returns the defaults when there
// isn't one yet.
func loadConfig(dir string) (*Config, error) {
	cfg := &Config{Port: defaultPort, Lines: map[string]int{}}
	data, err := os.ReadFile(filepath.Join(dir, configFile))
	if errors.Is(err, os.ErrNotExist) {
		return cfg, nil
	}
	if err != nil {
		return nil, err
	}
	if err := json.Unmarshal(data, cfg); err != nil {
		return nil, fmt.Errorf("reading %s: %w", configFile, err)
	}
	if cfg.Port == 0 {
		cfg.Port = defaultPort
	}
	if cfg.Lines == nil {
		cfg.Lines = map[string]int{}
	}
	return cfg, nil
}

func saveConfig(dir string, cfg *Config) error {
	if err := os.MkdirAll(dir, 0o700); err != nil {
		return err
	}
	sort.Strings(cfg.AllowedOrigins)
	data, err := json.MarshalIndent(cfg, "", "  ")
	if err != nil {
		return err
	}
	tmp := filepath.Join(dir, configFile+".tmp")
	if err := os.WriteFile(tmp, append(data, '\n'), 0o600); err != nil {
		return err
	}
	return os.Rename(tmp, filepath.Join(dir, configFile))
}

// lineOf returns a modem's calibrated line, or nil.
func (c *Config) lineOf(modemID string) *int {
	line, ok := c.Lines[modemID]
	if !ok {
		return nil
	}
	return &line
}

// stagingAndProductionOrigins returns the staff site's two origins for a
// domain suffix, as Apache's staff.conf and staff.stage.conf name them.
func stagingAndProductionOrigins(domainSuffix string) []string {
	return []string{
		"https://staff." + domainSuffix,
		"https://staff.stage." + domainSuffix,
	}
}
