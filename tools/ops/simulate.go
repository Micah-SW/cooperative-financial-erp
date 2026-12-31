package ops

import (
	"encoding/json"
	"errors"
	"flag"
	"io"
	"math/rand/v2"
	"os"
	"slices"
	"sync"
	"time"
)

type Week struct{ Start, Inflow, Outflow string }
type Plan struct {
	Cash, Spend, Buffer  string
	Week, Delay, Overrun int
	Weeks                []Week
}
type Projection struct {
	Runs                          int
	Seed                          uint64
	BreachPercent                 float64
	P05, Median                   string
	FirstBreach, EarliestFeasible string
	Baseline, Stressed            []string
}

func project(p Plan, n, workers int, seed uint64) (Projection, error) {
	bad := errors.New("require 13 consecutive weeks, ETB strings, week 1–13, delay 0–13, overrun 0–100, runs 100–1000000, workers 1–64")
	var out Projection
	if len(p.Weeks) != 13 || p.Week < 1 || p.Week > 13 || p.Delay < 0 || p.Delay > 13 || p.Overrun < 0 || p.Overrun > 100 || n < 100 || n > 1000000 || workers < 1 || workers > 64 {
		return out, bad
	}
	opening, a := cents(p.Cash)
	cost, b := cents(p.Spend)
	floor, c := cents(p.Buffer)
	if a != nil || b != nil || c != nil {
		return out, bad
	}
	var in, expenses [13]int64
	var previous time.Time
	for i, w := range p.Weeks {
		start, e := time.Parse(time.DateOnly, w.Start)
		in[i], a = cents(w.Inflow)
		expenses[i], b = cents(w.Outflow)
		if a != nil || b != nil || e != nil || i > 0 && start.Sub(previous) != 7*24*time.Hour {
			return out, bad
		}
		previous = start
	}
	run := func(lag, extra, due int, path *[]string) int64 {
		balance := opening - floor
		low := int64(1 << 62)
		for i, x := range expenses {
			balance -= x
			if i >= lag {
				balance += in[i-lag]
			}
			if i+1 == due {
				balance -= (cost*int64(100+extra) + 50) / 100
			}
			low = min(low, balance)
			if path != nil {
				*path = append(*path, etb(balance))
			}
		}
		return low
	}
	run(0, 0, 0, &out.Baseline)
	run(p.Delay, p.Overrun, p.Week, &out.Stressed)
	for i, w := range p.Weeks {
		if out.FirstBreach == "" && out.Stressed[i][0] == '-' {
			out.FirstBreach = w.Start
		}
		if out.EarliestFeasible == "" && run(p.Delay, p.Overrun, i+1, nil) >= 0 {
			out.EarliestFeasible = w.Start
		}
	}
	lows := make([]int64, n)
	var wg sync.WaitGroup
	for j := range workers {
		wg.Go(func() {
			for i := j; i < n; i += workers {
				rng := rand.New(rand.NewPCG(seed, uint64(i)))
				q := rng.IntN(10000)
				lows[i] = run(q*(p.Delay+1)/10000, q*(p.Overrun+1)/10000, p.Week, nil)
			}
		})
	}
	wg.Wait()
	slices.Sort(lows)
	breaches, _ := slices.BinarySearch(lows, int64(0))
	out.Runs = n
	out.Seed = seed
	out.BreachPercent = 100 * float64(breaches) / float64(n)
	out.P05 = etb(lows[(n-1)/20])
	out.Median = etb(lows[(n-1)/2])
	return out, nil
}
func Simulate(args []string, w io.Writer) error {
	f := flag.NewFlagSet("simulate", flag.ContinueOnError)
	file := f.String("plan", "", "13-week plan JSON")
	n := f.Int("runs", 10000, "number of trials")
	workers := f.Int("workers", 4, "parallel workers")
	seed := f.Uint64("seed", 817, "reproducible trial seed")
	if err := parse(f, args); err != nil {
		return err
	}
	input, err := os.Open(*file)
	if err != nil {
		return err
	}
	defer input.Close()
	var p Plan
	dec := json.NewDecoder(input)
	dec.DisallowUnknownFields()
	if dec.Decode(&p) != nil || dec.Decode(new(any)) != io.EOF {
		return errors.New("invalid plan JSON")
	}
	out, err := project(p, *n, *workers, *seed)
	if err != nil {
		return err
	}
	return emit(w, out)
}
