package ops

import (
	"bytes"
	"io"
	"strings"
	"testing"
)

func TestCLI(t *testing.T) {
	var b bytes.Buffer
	if CLI(nil, &b) != nil {
		t.Fatal()
	}
	for _, c := range commands {
		if !strings.Contains(b.String(), c.name) {
			t.Fatal(c.name)
		}
	}
	if CLI([]string{"post"}, io.Discard) == nil || CLI([]string{"guardian"}, io.Discard) == nil {
		t.Fatal("errors suppressed")
	}
	if err := CLI([]string{"doctor"}, io.Discard); err != nil {
		t.Fatal(err)
	}
	if err := CLI([]string{"sentinel", "-url", health(t), "-min-mib", "0"}, io.Discard); err != nil {
		t.Fatal(err)
	}
}
