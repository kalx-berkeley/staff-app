package main

import (
	"bufio"
	"strings"
	"testing"
)

func TestParseModemLine(t *testing.T) {
	cases := []struct {
		line string
		want modemEvent
	}{
		{"RING", modemEvent{kind: modemRing}},
		{" ring ", modemEvent{kind: modemRing}},
		{"NMBR = 4155555555", modemEvent{kind: modemNumber, number: "4155555555", numberStatus: numberKnown}},
		{"NMBR=14155555555", modemEvent{kind: modemNumber, number: "14155555555", numberStatus: numberKnown}},
		{"NMBR = P", modemEvent{kind: modemNumber, numberStatus: numberPrivate}},
		{"NMBR = O", modemEvent{kind: modemNumber, numberStatus: numberUnavailable}},
		{"NMBR = ", modemEvent{kind: modemNumber, numberStatus: numberUnavailable}},
		{"NAME = SMITH JOHN", modemEvent{kind: modemName, name: "SMITH JOHN"}},
		{"NAME = O", modemEvent{kind: modemIgnored}},
		{"DATE = 1207", modemEvent{kind: modemIgnored}},
		{"TIME = 0647", modemEvent{kind: modemIgnored}},
		{"AT+VCID=1", modemEvent{kind: modemIgnored}},
		{"OK", modemEvent{kind: modemIgnored}},
		{"", modemEvent{kind: modemIgnored}},
	}
	for _, c := range cases {
		if got := parseModemLine(c.line); got != c.want {
			t.Errorf("parseModemLine(%q) = %+v, want %+v", c.line, got, c.want)
		}
	}
}

func TestScanModemLines(t *testing.T) {
	scanner := bufio.NewScanner(strings.NewReader("RING\r\n\r\nDATE = 1207\rNMBR = 4155555555\nlast"))
	scanner.Split(scanModemLines)
	var lines []string
	for scanner.Scan() {
		if scanner.Text() != "" {
			lines = append(lines, scanner.Text())
		}
	}
	want := []string{"RING", "DATE = 1207", "NMBR = 4155555555", "last"}
	if strings.Join(lines, "|") != strings.Join(want, "|") {
		t.Errorf("got %q, want %q", lines, want)
	}
}
