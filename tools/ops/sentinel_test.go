package ops

import (
	"bytes"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func health(t *testing.T) string {
	s := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/api/v1/health" {
			http.Error(w, "bad path", 404)
			return
		}
		io.WriteString(w, `{"status":"healthy","database":{"status":"connected"},"migration":{"status":"up_to_date"}}`)
	}))
	t.Cleanup(s.Close)
	return s.URL
}
func TestProbe(t *testing.T) {
	d := t.TempDir()
	p := filepath.Join(d, "coop_erp_backup_1.sql.gz.enc")
	args := []string{"-url", health(t), "-daily", d, "-vault", d, "-json", "-min-mib", "0"}
	if Sentinel(args, io.Discard) == nil {
		t.Fatal("empty")
	}
	if err := os.WriteFile(p, []byte("fixture"), 0600); err != nil {
		t.Fatal(err)
	}
	var b bytes.Buffer
	if err := Sentinel(args, &b); err != nil {
		t.Fatal(err, b.String())
	}
	for _, delta := range []time.Duration{-30 * time.Hour, time.Hour} {
		ts := time.Now().Add(delta)
		if err := os.Chtimes(p, ts, ts); err != nil {
			t.Fatal(err)
		}
		if Sentinel(args, io.Discard) == nil {
			t.Fatal(delta)
		}
	}
	if Sentinel([]string{"-url", args[1] + "/bad"}, io.Discard) == nil {
		t.Fatal("bad endpoint")
	}
}
