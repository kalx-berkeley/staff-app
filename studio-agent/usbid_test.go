package main

import "testing"

// Shaped like `ioreg -r -c IOUSBHostDevice -l -a`, trimmed to the keys the
// agent reads. The third device shares the second's serial number.
const ioregFixture = `<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<array>
	<dict>
		<key>USB Serial Number</key>
		<string>MODEM-A</string>
		<key>IORegistryEntryChildren</key>
		<array>
			<dict>
				<key>IORegistryEntryChildren</key>
				<array>
					<dict>
						<key>IOCalloutDevice</key>
						<string>/dev/cu.usbmodem14101</string>
					</dict>
				</array>
			</dict>
		</array>
	</dict>
	<dict>
		<key>kUSBSerialNumberString</key>
		<string>SAME</string>
		<key>IORegistryEntryChildren</key>
		<array>
			<dict>
				<key>IOCalloutDevice</key>
				<string>/dev/cu.usbmodem14201</string>
			</dict>
		</array>
	</dict>
	<dict>
		<key>USB Serial Number</key>
		<string>SAME</string>
		<key>IORegistryEntryChildren</key>
		<array>
			<dict>
				<key>IOCalloutDevice</key>
				<string>/dev/cu.usbmodem14301</string>
			</dict>
		</array>
	</dict>
	<dict>
		<key>USB Product Name</key>
		<string>Keyboard</string>
	</dict>
</array>
</plist>`

func TestParseIoregSerials(t *testing.T) {
	got, err := parseIoregSerials([]byte(ioregFixture))
	if err != nil {
		t.Fatal(err)
	}
	if len(got) != 1 || got["/dev/cu.usbmodem14101"] != "MODEM-A" {
		t.Fatalf("got %v, want only /dev/cu.usbmodem14101 => MODEM-A", got)
	}
}
