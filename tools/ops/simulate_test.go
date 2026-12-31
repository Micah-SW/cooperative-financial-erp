package ops

import (
	"io"
	"reflect"
	"testing"
	"time"
)

func TestProject(t *testing.T) {
	p := Plan{Cash: "100", Spend: "100", Week: 2, Overrun: 25, Delay: 1, Buffer: "10"}
	for i := range 13 {
		p.Weeks = append(p.Weeks, Week{time.Date(2026, 1, 1+7*i, 0, 0, 0, 0, time.UTC).Format(time.DateOnly), "20", "10"})
	}
	a, e := project(p, 1000, 1, 817)
	b, _ := project(p, 1000, 8, 817)
	// The maximum surcharge occupies only 1/26 of trials. The fifth percentile is one step above it.
	if e != nil || !reflect.DeepEqual(a, b) || a.Stressed[1] != "-35.00" || a.Baseline[1] != "110.00" || a.P05 != "-34.00" || a.FirstBreach != p.Weeks[1].Start || a.EarliestFeasible != p.Weeks[5].Start || a.BreachPercent <= 0 || a.BreachPercent >= 100 {
		t.Fatal(a, e)
	}
	p.Weeks[1] = p.Weeks[0]
	if _, e := project(p, 100, 1, 0); e == nil {
		t.Fatal("duplicate week")
	}
	if e := Simulate([]string{"-plan", "example.plan"}, io.Discard); e != nil {
		t.Fatal(e)
	}
}
