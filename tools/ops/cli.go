package ops

import (
	"errors"
	"fmt"
	"io"
	"os/exec"
	"runtime"
	"runtime/debug"
)

type entry struct {
	name, description string
	run               Command
}

var commands = []entry{
	{"sentinel", "Probe ERP health, disk, vault and backups", Sentinel},
	{"guardian", "Check encrypted archives or run a synthetic recovery", Guardian},
	{"inspector", "Check a read-only ERP journal and audit snapshot", Inspector},
	{"simulate", "Stress-test a 13-week cash plan", Simulate},
	{"monitor", "Watch live probe history and state changes", Monitor},
	{"gateway", "Queue encrypted branch reviews and retry delivery", Gateway},
	{"doctor", "Report local tools and build revision", doctor},
}

func doctor(args []string, w io.Writer) error {
	if len(args) > 0 {
		return errors.New("doctor takes no arguments")
	}
	revision := "unversioned"
	if b, ok := debug.ReadBuildInfo(); ok {
		for _, v := range b.Settings {
			if v.Key == "vcs.revision" {
				revision = v.Value
			}
		}
	}
	found := map[string]bool{}
	for _, name := range []string{"docker", "pwsh", "psql", "go"} {
		_, e := exec.LookPath(name)
		found[name] = e == nil
	}
	return emit(w, map[string]any{"platform": runtime.GOOS + "/" + runtime.GOARCH, "go": runtime.Version(), "revision": revision, "on_path": found})
}
func CLI(args []string, w io.Writer) error {
	if len(args) == 0 || args[0] == "help" || args[0] == "-h" || args[0] == "--help" {
		fmt.Fprintln(w, "COOPERATIVE ERP   /   OPERATIONS\nUsage: erp <command> [options]   ·   erp <command> -h")
		for _, c := range commands {
			fmt.Fprintf(w, "  %-12s %s\n", c.name, c.description)
		}
		return nil
	}
	for _, c := range commands {
		if args[0] == c.name {
			return c.run(args[1:], w)
		}
	}
	return errors.New("unknown command. Run erp help")
}
