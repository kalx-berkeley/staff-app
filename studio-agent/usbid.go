package main

import (
	"log/slog"
	"os/exec"
	"runtime"

	"howett.net/plist"
)

// modemID names a modem for calibration: its USB serial number when it has
// a unique one, since that stays the same whichever USB port it's plugged
// into, or else its device path, which on macOS depends on the port.
func modemID(path string) string {
	if serial, ok := usbSerialNumbers()[path]; ok {
		return "usb:" + serial
	}
	return "path:" + path
}

// usbSerialNumbers maps each USB serial port (/dev/cu.*) on macOS to its USB
// device's serial number, read from the IORegistry with ioreg.
func usbSerialNumbers() map[string]string {
	if runtime.GOOS != "darwin" {
		return nil
	}
	out, err := exec.Command("ioreg", "-r", "-c", "IOUSBHostDevice", "-l", "-a").Output()
	if err != nil {
		slog.Warn("reading USB devices with ioreg", "error", err)
		return nil
	}
	serials, err := parseIoregSerials(out)
	if err != nil {
		slog.Warn("reading ioreg's output", "error", err)
	}
	return serials
}

// parseIoregSerials reads `ioreg -r -c IOUSBHostDevice -l -a`: a plist array
// with one dict per USB device, whose IORegistryEntryChildren contain, some
// levels down, the serial port's IOCalloutDevice. Serial numbers shared by
// two devices are left out, so those modems fall back to their paths.
func parseIoregSerials(data []byte) (map[string]string, error) {
	var devices []map[string]any
	if _, err := plist.Unmarshal(data, &devices); err != nil {
		return nil, err
	}
	serials := map[string]string{}
	count := map[string]int{}
	for _, dev := range devices {
		serial := stringValue(dev, "USB Serial Number")
		if serial == "" {
			serial = stringValue(dev, "kUSBSerialNumberString")
		}
		if serial == "" {
			continue
		}
		count[serial]++
		for _, path := range calloutDevices(dev) {
			serials[path] = serial
		}
	}
	for path, serial := range serials {
		if count[serial] > 1 {
			delete(serials, path)
		}
	}
	return serials, nil
}

func calloutDevices(entry map[string]any) []string {
	var paths []string
	if p := stringValue(entry, "IOCalloutDevice"); p != "" {
		paths = append(paths, p)
	}
	children, _ := entry["IORegistryEntryChildren"].([]any)
	for _, child := range children {
		if m, ok := child.(map[string]any); ok {
			paths = append(paths, calloutDevices(m)...)
		}
	}
	return paths
}

func stringValue(m map[string]any, key string) string {
	s, _ := m[key].(string)
	return s
}
