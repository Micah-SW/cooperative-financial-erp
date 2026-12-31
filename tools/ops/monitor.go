package ops

import (
	"bufio"
	"context"
	"errors"
	"flag"
	"fmt"
	"io"
	"os"
	"os/signal"
	"strings"
	"time"
)

type history struct {
	samples     []Report
	transitions []string
}

func (h *history) record(r Report) {
	if n := len(h.samples); n > 0 {
		last := h.samples[n-1]
		for i, x := range r.Checks {
			if i < len(last.Checks) && x.OK != last.Checks[i].OK {
				state := "alert"
				if x.OK {
					state = "recovered"
				}
				h.transitions = append(h.transitions, r.At.Format("15:04:05")+"  "+x.Name+" "+state)
			}
		}
	}
	if len(h.transitions) > 4 {
		h.transitions = h.transitions[len(h.transitions)-4:]
	}
	h.samples = append(h.samples, r)
	if len(h.samples) > 30 {
		h.samples = h.samples[len(h.samples)-30:]
	}
}
func (h history) render(w io.Writer, ansi bool) error {
	r := h.samples[len(h.samples)-1]
	var b strings.Builder
	if ansi {
		b.WriteString("\033[2J\033[H\033[1;38;5;215m")
	}
	fmt.Fprintf(&b, "COOPERATIVE ERP   /   OPERATIONS      %s UTC\n", r.At.Format("2006-01-02 15:04:05"))
	if ansi {
		b.WriteString("\033[0m")
	}
	fmt.Fprintf(&b, "%d checks   %d alerts   %d ms response\n\n", len(r.Checks), r.Failures, r.LatencyMS)
	for _, c := range r.Checks {
		state, color := "OK", "78"
		if !c.OK {
			state, color = "ALERT", "203"
		}
		if ansi {
			fmt.Fprintf(&b, "\033[38;5;%sm", color)
		}
		fmt.Fprintf(&b, "  %-7s %-12s  %s\n", state, c.Name, c.Detail)
		if ansi {
			b.WriteString("\033[0m")
		}
	}
	var peak int64
	good := 0
	for _, s := range h.samples {
		peak = max(peak, s.LatencyMS)
		if s.Failures == 0 {
			good++
		}
	}
	fmt.Fprintf(&b, "\n  Latency   ")
	for _, s := range h.samples {
		if s.Failures != 0 {
			b.WriteString("!")
		} else {
			b.WriteByte(".:-=+*#@"[s.LatencyMS*7/max(1, peak)])
		}
	}
	fmt.Fprintf(&b, "   peak %d ms   %d/%d clear\n", peak, good, len(h.samples))
	for _, event := range h.transitions {
		fmt.Fprintln(&b, "  "+event)
	}
	if ansi {
		b.WriteString("\n  Enter refresh   c clear history   q quit   (confirm with Enter)\n")
	}
	_, err := io.WriteString(w, b.String())
	return err
}
func Monitor(args []string, w io.Writer) error {
	f := flag.NewFlagSet("monitor", flag.ContinueOnError)
	c := options(f)
	interval := f.Duration("interval", 10*time.Second, "time between probes (at least 2s)")
	count := f.Int("count", 0, "samples, zero for continuous")
	plain := f.Bool("plain", false, "append reports without controls or terminal escapes")
	if e := parse(f, args); e != nil {
		return e
	}
	if *interval < 2*time.Second || *count < 0 {
		return errors.New("invalid interval or count")
	}
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt)
	defer stop()
	commands := make(chan string)
	if !*plain && *count != 1 {
		go func() {
			s := bufio.NewScanner(os.Stdin)
			for s.Scan() {
				select {
				case commands <- strings.TrimSpace(s.Text()):
				case <-ctx.Done():
					return
				}
			}
		}()
	}
	var h history
	for i := 1; ; i++ {
		r, e := c.Probe(ctx)
		if ctx.Err() != nil {
			return nil
		}
		if e != nil {
			return e
		}
		h.record(r)
		if e = h.render(w, !*plain); e != nil {
			return e
		}
		if i == *count {
			if r.Failures > 0 {
				return errors.New("active alerts")
			}
			return nil
		}
		select {
		case <-ctx.Done():
			return nil
		case cmd := <-commands:
			if cmd == "q" {
				return nil
			}
			if cmd == "c" {
				h = history{}
			}
		case <-time.After(*interval):
		}
	}
}
