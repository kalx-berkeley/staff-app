package main

import (
	"strings"
)

// modemEventKind is what one line from a modem means.
type modemEventKind int

const (
	modemIgnored modemEventKind = iota
	// The phone line rang once.
	modemRing
	// The caller ID number arrived (NMBR).
	modemNumber
	// The caller ID name arrived (NAME). Not every line sends one.
	modemName
)

// modemEvent is one parsed line from a modem.
type modemEvent struct {
	kind modemEventKind
	// For modemNumber: the number, or "" when private or unavailable
	number string
	// For modemNumber: one of numberKnown, numberPrivate, numberUnavailable
	numberStatus string
	// For modemName: the caller ID name
	name string
}

// parseModemLine reads one line of modem output. With caller ID on
// (AT+VCID=1), a modem sends "RING" for each ring and, after the first ring,
// a block like:
//
//	DATE = 1207
//	TIME = 0647
//	NMBR = 4155555555
//	NAME = SMITH JOHN
//
// NMBR is "P" for a private number and "O" for one that's out of area or
// unavailable. Some modems leave out the spaces around "=". Everything else
// (DATE, TIME, command echoes, "OK") is ignored: the agent uses its own clock.
func parseModemLine(line string) modemEvent {
	line = strings.TrimSpace(line)
	if line == "" {
		return modemEvent{kind: modemIgnored}
	}
	if strings.EqualFold(line, "RING") {
		return modemEvent{kind: modemRing}
	}
	key, value, found := strings.Cut(line, "=")
	if !found {
		return modemEvent{kind: modemIgnored}
	}
	key = strings.ToUpper(strings.TrimSpace(key))
	value = strings.TrimSpace(value)
	switch key {
	case "NMBR":
		return numberEvent(value)
	case "NAME":
		if value == "" || value == "P" || value == "O" {
			return modemEvent{kind: modemIgnored}
		}
		return modemEvent{kind: modemName, name: value}
	}
	return modemEvent{kind: modemIgnored}
}

func numberEvent(value string) modemEvent {
	switch strings.ToUpper(value) {
	case "P", "PRIVATE":
		return modemEvent{kind: modemNumber, numberStatus: numberPrivate}
	case "", "O", "OUT-OF-AREA", "UNAVAILABLE":
		return modemEvent{kind: modemNumber, numberStatus: numberUnavailable}
	}
	digits := strings.Map(func(r rune) rune {
		if r >= '0' && r <= '9' {
			return r
		}
		return -1
	}, value)
	if digits == "" {
		return modemEvent{kind: modemNumber, numberStatus: numberUnavailable}
	}
	return modemEvent{kind: modemNumber, number: digits, numberStatus: numberKnown}
}
