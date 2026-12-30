package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestSuspendedCard(t *testing.T) {
	dir := t.TempDir()
	put := func(path, value string) {
		p := filepath.Join(dir, path)
		if err := os.MkdirAll(filepath.Dir(p), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(p, []byte(value+"\n"), 0600); err != nil {
			t.Fatal(err)
		}
	}
	sensor := "class/hwmon/hwmon1/"
	put(sensor+"name", "coretemp")
	put(sensor+"temp1_label", "Package id 0")
	put(sensor+"temp1_input", "76000")
	put(sensor+"temp2_label", "Package id 1")
	put(sensor+"temp2_input", "128000")
	put("devices/platform/msi-ec/cooler_boost", "off")
	card := "bus/pci/devices/mock/"
	put(card+"vendor", "0x10de")
	put(card+"class", "0x030000")
	put(card+"power/runtime_status", "suspended")
	r := linux(dir, func() string { t.Fatal("woke GPU"); return "" })
	if r.CPU == nil || *r.CPU != 76000 || r.GPU != nil || r.Boost == nil || *r.Boost {
		t.Fatal(r)
	}
	put(card+"power/runtime_status", "active")
	r = linux(dir, func() string { return "42\nN/A\n70" })
	if r.GPU == nil || *r.GPU != 70000 {
		t.Fatal(r)
	}
}
func TestMissing(t *testing.T) {
	r := linux(t.TempDir(), func() string { t.Fatal("unexpected probe"); return "" })
	if r.CPU != nil || r.GPU != nil || r.Boost != nil {
		t.Fatal(r)
	}
}
