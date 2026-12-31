package ops

import (
	"bytes"
	"strings"
	"testing"
)

func TestMonitor(t *testing.T) {
	var h history
	for i := range 40 {
		r := Report{}
		r.add("API", i%2 == 1, "")
		h.record(r)
	}
	var b bytes.Buffer
	if err := h.render(&b, false); err != nil || len(h.samples) != 30 || len(h.transitions) != 4 || !strings.Contains(b.String(), "recovered") || strings.Contains(b.String(), "\033") {
		t.Fatal(b.String())
	}
	b.Reset()
	if err := Monitor([]string{"-plain", "-count", "1", "-url", health(t), "-min-mib", "0"}, &b); err != nil || !strings.Contains(b.String(), "1/1 clear") {
		t.Fatal(err, b.String())
	}
}
