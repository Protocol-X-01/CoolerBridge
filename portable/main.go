// Copyright 2026 Protocol-X. See LICENSE.
// Read-only diagnostics. Only the separately installed service may write hardware.
package main

import (
	"context"
	"encoding/json"
	"flag"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strconv"
	"strings"
	"time"
)

type Report struct {
	OS      string `json:"os"`
	CPU     *int   `json:"cpu_mC"`
	GPU     *int   `json:"gpu_mC"`
	Thermal string `json:"thermal_state,omitempty"`
	Boost   *bool  `json:"msi_boost,omitempty"`
}

func read(p string) string {
	b, err := os.ReadFile(p)
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(b))
}
func maxTemp(current **int, s string) {
	n, err := strconv.Atoi(s)
	if err == nil && n > 0 && n < 128000 && (*current == nil || **current < n) {
		*current = &n
	}
}
func command(path string, args ...string) string {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	b, err := exec.CommandContext(ctx, path, args...).Output()
	if err != nil {
		return ""
	}
	return strings.TrimSpace(string(b))
}
func linux(root string, nvidia func() string) Report {
	result := Report{OS: "linux"}
	glob := func(path string) []string { files, _ := filepath.Glob(filepath.Join(root, path)); return files }
	for _, file := range glob("class/thermal/thermal_zone*/type") {
		switch read(file) {
		case "x86_pkg_temp", "cpu-thermal", "cpu_thermal":
			maxTemp(&result.CPU, read(filepath.Join(filepath.Dir(file), "temp")))
		}
	}
	for _, file := range glob("class/hwmon/hwmon*/temp*_input") {
		base := filepath.Dir(file)
		if read(filepath.Join(base, "device/power/runtime_status")) == "suspended" {
			continue
		}
		name := read(filepath.Join(base, "name"))
		label := read(strings.TrimSuffix(file, "_input") + "_label")
		switch {
		case name == "coretemp" && strings.HasPrefix(label, "Package id "), name == "k10temp" && (label == "Tctl" || label == "Tdie"):
			maxTemp(&result.CPU, read(file))
		case name == "amdgpu" && label == "edge", name == "nouveau" && filepath.Base(file) == "temp1_input":
			maxTemp(&result.GPU, read(file))
		}
	}
	active, blocked := false, false
	for _, file := range glob("bus/pci/devices/*/vendor") {
		if read(file) != "0x10de" {
			continue
		}
		dir := filepath.Dir(file)
		if !strings.HasPrefix(read(filepath.Join(dir, "class")), "0x03") {
			continue
		}
		if read(filepath.Join(dir, "power/runtime_status")) == "active" {
			active = true
		} else {
			blocked = true
		}
	}
	if active && !blocked {
		for _, line := range strings.Split(nvidia(), "\n") {
			n, e := strconv.Atoi(strings.TrimSpace(line))
			if e == nil && n > 0 && n < 128 {
				maxTemp(&result.GPU, strconv.Itoa(n*1000))
			}
		}
	}
	state := read(filepath.Join(root, "devices/platform/msi-ec/cooler_boost"))
	if state == "on" || state == "off" {
		on := state == "on"
		result.Boost = &on
	}
	return result
}
func sample() Report {
	if runtime.GOOS == "darwin" {
		s := command("/usr/bin/osascript", "-l", "JavaScript", "-e", "ObjC.import('Foundation'); Number($.NSProcessInfo.processInfo.thermalState)")
		state := map[string]string{"0": "nominal", "1": "fair", "2": "serious", "3": "critical"}[s]
		if state == "" {
			state = "unavailable"
		}
		return Report{OS: "darwin", Thermal: state}
	}
	return linux("/sys", func() string {
		return command("/usr/bin/nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits")
	})
}
func show(t *int) string {
	if t == nil {
		return "unavailable"
	}
	return fmt.Sprintf("%.1f°C", float64(*t)/1000)
}
func main() {
	check := flag.Bool("check", false, "print a JSON sensor snapshot")
	watch := flag.Duration("watch", 0, "repeat at this interval, for example 5s")
	var mode string
	if runtime.GOOS == "linux" && runtime.GOARCH == "amd64" {
		flag.StringVar(&mode, "mode", "", "installed CoolerBridge service: on, off, auto or status")
	}
	flag.Parse()
	if mode != "" {
		if flag.NFlag() != 1 || flag.NArg() != 0 || (mode != "on" && mode != "off" && mode != "auto" && mode != "status") {
			flag.Usage()
			os.Exit(2)
		}
		cmd := exec.Command("/usr/bin/pkexec", "/usr/local/bin/coolerbridge", "--mode", mode)
		cmd.Stdin, cmd.Stdout, cmd.Stderr = os.Stdin, os.Stdout, os.Stderr
		if err := cmd.Run(); err != nil {
			fmt.Fprintln(os.Stderr, "Mode unconfirmed. Check authorisation and CoolerBridge 1.1 service.", err)
			os.Exit(1)
		}
		return
	}
	if flag.NArg() != 0 || (*watch != 0 && *watch < time.Second) {
		flag.Usage()
		os.Exit(2)
	}
	for {
		s := sample()
		if *check {
			if err := json.NewEncoder(os.Stdout).Encode(s); err != nil {
				os.Exit(1)
			}
		} else if s.OS == "darwin" {
			fmt.Println("CoolerBridge  •  thermal state", s.Thermal)
		} else {
			fmt.Printf("CoolerBridge  •  CPU %s  •  GPU %s", show(s.CPU), show(s.GPU))
			if s.Boost != nil {
				fmt.Printf("  •  MSI boost %t", *s.Boost)
			}
			fmt.Println()
		}
		if *watch == 0 {
			break
		}
		time.Sleep(*watch)
	}
}
